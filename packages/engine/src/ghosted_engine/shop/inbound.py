"""Inbound mail ingestion: parse, correlate by plus-address token, classify, record, emit."""

from __future__ import annotations

import base64
import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ghosted_engine.clock import utcnow
from ghosted_engine.domain import DoorState, Placement, ReplyKind
from ghosted_engine.inbox.classify import ReplyContext, classify
from ghosted_engine.inbox.parse import extract_links, parse_message
from ghosted_engine.inbox.sanitize import sanitise_html
from ghosted_engine.shop.context import Engine
from ghosted_engine.shop.events import emit
from ghosted_engine.store import queue
from ghosted_engine.store.models import DoorRun, Knock, MessageRow, RawMime, Shop

log = structlog.get_logger(__name__)

DATE_SKEW = timedelta(minutes=10)
TRUSTED_PLACEMENT_TRANSPORTS = frozenset({"lab", "imap-seed"})
BOOKING_HINTS = (
    "calendly.com",
    "meetings.hubspot.com",
    "chilipiper.com",
    "savvycal.com",
    "cal.com/",
    "/book",
)
VERIFY_HINTS = ("verify", "confirm", "activate", "validation")


@dataclass(frozen=True)
class IngestResult:
    status: str
    message_id: str | None = None
    shop_id: str | None = None
    door: str | None = None
    kind: str | None = None


def _fernet(key: str) -> Fernet | None:
    """Accepts a Fernet key, or any other secret, which is stretched into one."""
    if not key:
        return None
    try:
        return Fernet(key.encode())
    except ValueError:
        return Fernet(mime_key_from_secret(key).encode())


def classify_links(links: list[str]) -> dict[str, list[str]]:
    return {
        "booking": [u for u in links if any(h in u.lower() for h in BOOKING_HINTS)],
        "verification": [u for u in links if any(h in u.lower() for h in VERIFY_HINTS)],
        "all": links[:30],
    }


def reply_time(
    sent_sim: datetime, arrival_sim: datetime, header_date: datetime | None
) -> tuple[datetime, str]:
    """When the company replied: the sender's Date header if it is plausible (not after
    arrival, not long before the knock), else the arrival time. Our own ingestion latency
    must not count against the founder's team."""
    if header_date is None or header_date.tzinfo is None:
        return arrival_sim, "arrival"
    if header_date > arrival_sim or header_date < sent_sim - DATE_SKEW:
        return arrival_sim, "arrival"
    return max(header_date, sent_sim), "date_header"


async def ingest(
    engine: Engine,
    raw: bytes,
    transport: str,
    placement_hint: str | None,
    arrived_real: datetime | None = None,
) -> IngestResult:
    arrived_real = arrived_real or utcnow()
    s = engine.settings
    msg = parse_message(raw, s.persona_localpart, s.persona_domain)
    if msg.correlation_token is None:
        log.info("inbound.uncorrelated", from_addr=msg.from_addr)
        return IngestResult(status="uncorrelated")

    placement = Placement.UNKNOWN
    if transport in TRUSTED_PLACEMENT_TRANSPORTS and placement_hint in ("inbox", "spam"):
        placement = Placement(placement_hint)

    async with engine.sm() as session, session.begin():
        knock = (
            await session.execute(
                select(Knock).where(Knock.correlation_token == msg.correlation_token)
            )
        ).scalar_one_or_none()
        if knock is None:
            return IngestResult(status="unknown_token")
        shop = (await session.execute(select(Shop).where(Shop.id == knock.shop_id))).scalar_one()
        run = (
            await session.execute(
                select(DoorRun).where(DoorRun.id == knock.door_run_id).with_for_update()
            )
        ).scalar_one()
        clock = engine.clock_for(shop)
        now_sim, timing_source = reply_time(
            knock.sent_at_sim, clock.from_real(arrived_real), msg.date
        )
        seconds = (now_sim - knock.sent_at_sim).total_seconds()
        prior = (
            await session.execute(
                select(MessageRow.id).where(
                    MessageRow.door_run_id == run.id, MessageRow.direction == "in"
                )
            )
        ).all()

        classification = await classify(
            msg,
            ReplyContext(seconds_since_knock=seconds, is_first_reply=not prior),
            engine.gateway,
            shop_id=str(shop.id),
            run_kind=engine.run_kind(shop),
        )
        links = classify_links(extract_links(msg.text, msg.html))
        stmt = (
            insert(MessageRow)
            .values(
                shop_id=shop.id,
                door_run_id=run.id,
                knock_id=knock.id,
                direction="in",
                transport=transport,
                message_id=msg.message_id[:998],
                in_reply_to=msg.in_reply_to,
                from_addr=msg.from_addr,
                from_name=msg.from_name,
                to_addr=", ".join(msg.to_addrs),
                subject=msg.subject[:2000],
                headers=msg.headers,
                body_text=msg.text,
                body_html_safe=sanitise_html(msg.html) if msg.html else None,
                kind=classification.kind.value,
                classification=classification.model_dump(mode="json"),
                placement=placement.value,
                auth={
                    "spf": msg.auth_spf.value,
                    "dkim": msg.auth_dkim.value,
                    "dmarc": msg.auth_dmarc.value,
                },
                links=links,
                correlation_token=msg.correlation_token,
                received_at_sim=now_sim,
                received_at_real=arrived_real,
            )
            .on_conflict_do_nothing(index_elements=["shop_id", "message_id"])
            .returning(MessageRow.id)
        )
        row_id = (await session.execute(stmt)).scalar_one_or_none()
        if row_id is None:
            return IngestResult(status="duplicate", shop_id=str(shop.id), door=run.door)

        cipher = _fernet(s.mime_encryption_key.get_secret_value())
        if cipher is not None:
            session.add(
                RawMime(
                    message_id=row_id,
                    ciphertext=cipher.encrypt(raw),
                    expires_at=utcnow() + timedelta(days=s.raw_mime_retention_days),
                )
            )

        kind = classification.kind
        if run.first_reply_at_sim is None and kind is not ReplyKind.BOUNCE:
            run.first_reply_at_sim = now_sim
            run.first_reply_kind = kind.value
        if kind is ReplyKind.HUMAN and run.first_human_reply_at_sim is None:
            run.first_human_reply_at_sim = now_sim
        facts = dict(run.facts or {})
        if kind is ReplyKind.BOUNCE:
            facts["bounced"] = True
        if (
            run.state in (DoorState.WATCHING.value, DoorState.KNOCKING.value)
            and kind is not ReplyKind.BOUNCE
        ):
            run.state = DoorState.ANSWERED.value
        run.facts = facts

        emit(
            session,
            shop.id,
            "reply",
            now_sim,
            door=run.door,
            reply_kind=kind.value,
            subject=msg.subject[:200],
            from_addr=msg.from_addr,
            minutes_after_knock=round(seconds / 60, 1),
            placement=placement.value,
            message_id=str(row_id),
            timing=timing_source,
        )
        if classification.method == "model_failed":
            await queue.enqueue(
                session,
                "message.reclassify",
                f"reclassify:{row_id}",
                {"message_id": str(row_id)},
                utcnow() + timedelta(seconds=30),
                max_attempts=8,
            )
        if links["booking"] or links["verification"]:
            await queue.enqueue(
                session,
                "message.check_links",
                f"links:{row_id}",
                {"message_id": str(row_id)},
                utcnow(),
            )
        log.info("inbound.recorded", shop=str(shop.id), door=run.door, kind=kind.value)
        return IngestResult(
            status="recorded",
            message_id=str(row_id),
            shop_id=str(shop.id),
            door=run.door,
            kind=kind.value,
        )


def mime_key_from_secret(secret: str) -> str:
    """Derive a Fernet key from a secret, for deployments that set only GHOSTED_SECRET_KEY."""
    return base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()).decode()


async def recompute_run_replies(session: AsyncSession, run: DoorRun) -> None:
    """Re-derive a door's first reply and first human reply from its messages, after a
    reply was reclassified by the model or by the founder."""
    rows = (
        (
            await session.execute(
                select(MessageRow)
                .where(MessageRow.door_run_id == run.id, MessageRow.direction == "in")
                .order_by(MessageRow.received_at_sim)
            )
        )
        .scalars()
        .all()
    )
    first = next((m for m in rows if m.kind != ReplyKind.BOUNCE.value), None)
    human = next((m for m in rows if m.kind == ReplyKind.HUMAN.value), None)
    run.first_reply_at_sim = first.received_at_sim if first else None
    run.first_reply_kind = first.kind if first else None
    run.first_human_reply_at_sim = human.received_at_sim if human else None


class ClassificationPending(Exception):
    """The model is still unavailable; the job retries with backoff."""


async def reclassify(engine: Engine, message_id: uuid.UUID) -> None:
    async with engine.sm() as session, session.begin():
        row = (
            await session.execute(
                select(MessageRow).where(MessageRow.id == message_id).with_for_update()
            )
        ).scalar_one()
        if row.kind != ReplyKind.UNKNOWN.value or row.door_run_id is None:
            return
        cipher = _fernet(engine.settings.mime_encryption_key.get_secret_value())
        raw = (
            await session.execute(select(RawMime.ciphertext).where(RawMime.message_id == row.id))
        ).scalar_one_or_none()
        if cipher is None or raw is None:
            return
        msg = parse_message(
            cipher.decrypt(raw), engine.settings.persona_localpart, engine.settings.persona_domain
        )
        knock = (
            await session.execute(select(Knock).where(Knock.id == row.knock_id))
        ).scalar_one_or_none()
        run = (
            await session.execute(
                select(DoorRun).where(DoorRun.id == row.door_run_id).with_for_update()
            )
        ).scalar_one()
        seconds = (row.received_at_sim - knock.sent_at_sim).total_seconds() if knock else 3600.0
        earlier = (
            await session.execute(
                select(MessageRow.id).where(
                    MessageRow.door_run_id == run.id,
                    MessageRow.direction == "in",
                    MessageRow.received_at_sim < row.received_at_sim,
                )
            )
        ).first()
        result = await classify(
            msg,
            ReplyContext(seconds_since_knock=seconds, is_first_reply=earlier is None),
            engine.gateway,
            shop_id=str(row.shop_id),
            run_kind="lab" if row.transport == "lab" else "real",
        )
        if result.method == "model_failed":
            raise ClassificationPending(str(row.id))
        row.kind = result.kind.value
        row.classification = result.model_dump(mode="json")
        await recompute_run_replies(session, run)
        shop = (await session.execute(select(Shop).where(Shop.id == run.shop_id))).scalar_one()
        emit(
            session,
            shop.id,
            "reply.reclassified",
            engine.clock_for(shop).now(),
            door=run.door,
            reply_kind=row.kind,
            by="model",
        )
        if shop.report is not None:
            await queue.enqueue(
                session,
                "shop.report",
                f"report:{shop.id}:reclassify:{row.id}",
                {"shop_id": str(shop.id)},
                utcnow(),
            )
