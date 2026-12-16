"""Job handlers for the shop lifecycle. Every handler is idempotent and safe to retry:
it re-reads state, does nothing if the step already happened, and routes external side effects
through the outbox so a crash cannot double-send."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import structlog
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ghosted_engine.adjudicate.judge import QA, Adjudicator
from ghosted_engine.clock import utcnow
from ghosted_engine.domain import (
    Claim,
    ClaimStatus,
    CoverageGap,
    Door,
    DoorState,
    FunnelFacts,
    ReplyKind,
    ShopPlan,
    ShopState,
)
from ghosted_engine.doors.chat import ChatEngine
from ghosted_engine.doors.form import FormEngine
from ghosted_engine.errors import ExternalCallError, GuardrailViolation, InvalidTransition
from ghosted_engine.fixes.drafts import drafts_for
from ghosted_engine.guards.policy import (
    Allowlist,
    host_of,
    require_owner_verified,
    require_team_notice,
)
from ghosted_engine.ownership import check_ownership
from ghosted_engine.persona import buyer_questions, correlation_token, persona, persona_address
from ghosted_engine.publiccheck import detect_site
from ghosted_engine.score.revenue import DecayModel, leaks_for
from ghosted_engine.shop import machine
from ghosted_engine.shop.context import Engine
from ghosted_engine.shop.events import emit
from ghosted_engine.shop.inbound import reclassify
from ghosted_engine.shop.report import (
    adjudications_from,
    build_report,
    coverage_gaps,
    observe,
)
from ghosted_engine.shop.transport import OutboundMail
from ghosted_engine.store import outbox, queue
from ghosted_engine.store.models import (
    ChatTurn,
    DomainRecord,
    DoorRun,
    FixRow,
    Knock,
    LeakRow,
    MessageRow,
    PredictionRow,
    RawMime,
    Shop,
    TeamNoticeAck,
    TruthClaim,
    VerdictRow,
)
from ghosted_engine.truth.crawl import crawl_site
from ghosted_engine.truth.extract import extract_claims

log = structlog.get_logger(__name__)

Handler = Callable[[Engine, dict[str, Any]], Awaitable[None]]
LAB_EMAIL_DOMAINS = ("northwind-signals.example",)
SALES_QUESTION = (
    "SSO on your mid-tier plan?",
    "Hi,\n\nWe're a 12-person sales team looking at tools like yours. "
    "Do you support SSO (SAML) on your mid-tier plan, and what does it cost per seat?\n\nThanks,\nMaya",
)
SUPPORT_QUESTION = (
    "How do I export our data?",
    "Hi,\n\nIf we sign up, can we export all of our data later, and how? "
    "We need this for our procurement checklist.\n\nThanks,\nMaya",
)
SALES_KEYWORDS = ("sso", "saml", "single sign-on")
FOLLOW_UP_DAYS = 7
HANDOFF_WAIT_SIM_MIN = 10
MIN_REAL_WAIT_S = 4.0


def lab_sim_anchor(now: datetime) -> datetime:
    """Lab shops start on the next Monday 09:00 Paris time, the 'weekday morning' window."""
    paris = now.astimezone(ZoneInfo("Europe/Paris"))
    days = (7 - paris.weekday()) % 7 or 7
    start = (paris + timedelta(days=days)).replace(hour=9, minute=0, second=0, microsecond=0)
    return start.astimezone(UTC)


async def _shop(session: AsyncSession, shop_id: str, *, lock: bool = False) -> Shop:
    stmt = select(Shop).where(Shop.id == uuid.UUID(shop_id))
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one()


async def _confirmed_claims(session: AsyncSession, shop: Shop) -> list[Claim]:
    stmt = select(TruthClaim).where(TruthClaim.status == ClaimStatus.CONFIRMED.value)
    stmt = (
        stmt.where(TruthClaim.shop_id == shop.id)
        if shop.mode == "lab"
        else stmt.where(TruthClaim.domain_id == shop.domain_id)
    )
    rows = (await session.execute(stmt.order_by(TruthClaim.created_at))).scalars().all()
    return [
        Claim(id=f"c{i + 1}", text=r.text, quote=r.quote, url=r.url, topic=r.topic)
        for i, r in enumerate(rows)
    ]


async def _guard_real(session: AsyncSession, shop: Shop) -> None:
    """Owner-only, re-checked live before every real action: a removed TXT record or file
    stops the shop even after approval."""
    if shop.mode != "real":
        return
    dom = (
        await session.execute(select(DomainRecord).where(DomainRecord.id == shop.domain_id))
    ).scalar_one_or_none()
    require_owner_verified(dom.status if dom else None, dom.verified_at if dom else None)
    assert dom is not None
    method = await check_ownership(dom.domain, dom.verification_token)
    dom.last_checked_at = utcnow()
    if method is None:
        dom.status = "lapsed"
        raise GuardrailViolation("owner_only", f"ownership proof for {dom.domain} is gone")
    acked = (
        await session.execute(
            select(TeamNoticeAck.id).where(TeamNoticeAck.domain_id == shop.domain_id)
        )
    ).first()
    require_team_notice(acked is not None)


# ---------------------------------------------------------------- prepare


async def prepare(engine: Engine, payload: dict[str, Any]) -> None:
    """Detect doors and propose the truth sheet. Read-only towards the target."""
    async with engine.sm() as session, session.begin():
        shop = await _shop(session, payload["shop_id"], lock=True)
        if shop.prepare_status.get("stage") == "ready":
            return
        start_url = (
            (shop.lab_base_url.rstrip("/") + "/")
            if shop.mode == "lab" and shop.lab_base_url
            else f"https://{shop.domain}/"
        )
        shop.prepare_status = {"stage": "detecting"}
        shop_id = shop.id
        mode = shop.mode
        shop_domain = shop.domain
        domain = host_of(start_url) if mode == "lab" else shop_domain
    extra = LAB_EMAIL_DOMAINS if mode == "lab" else ()
    doors, friction, fetched, gaps = await detect_site(engine.fetcher, start_url, domain, extra)
    async with engine.sm() as session, session.begin():
        emit(
            session,
            shop_id,
            "prepare.detected",
            utcnow(),
            doors=[d.model_dump(mode="json") for d in doors],
        )
        shop = await _shop(session, str(shop_id), lock=True)
        shop.prepare_status = {"stage": "reading", "pages": len(fetched)}

    pages = await crawl_site(start_url, domain, engine.fetcher)
    claims, problems = await extract_claims(
        pages, engine.gateway, shop_id=str(shop_id), run_kind="lab" if mode == "lab" else "real"
    )

    by = {d.door: d for d in doors}
    plan_doors = [d.door for d in doors if d.found and not d.blocked_reason]
    sales_url, support_url = by[Door.SALES_INBOX].url, by[Door.SUPPORT_INBOX].url
    sales = sales_url.removeprefix("mailto:") if sales_url else None
    support = support_url.removeprefix("mailto:") if support_url else None
    proposed = [
        Claim(id=f"p{i}", text=c.text, quote=c.quote, url=c.url, topic=c.topic)
        for i, c in enumerate(claims)
    ]
    plan = ShopPlan(
        domain=shop_domain,
        doors=plan_doors,
        persona=persona(engine.settings.persona_domain),
        questions=buyer_questions(proposed),
        windows=["weekday_morning"] if mode == "lab" else ["weekday_morning", "friday_evening"],
        sales_email=sales,
        support_email=support,
        demo_url=by[Door.DEMO_FORM].url if by[Door.DEMO_FORM].found else None,
        signup_url=by[Door.TRIAL_SIGNUP].url if by[Door.TRIAL_SIGNUP].found else None,
        chat_url=by[Door.CHAT_WIDGET].url if by[Door.CHAT_WIDGET].found else None,
    )
    async with engine.sm() as session, session.begin():
        shop = await _shop(session, str(shop_id), lock=True)
        if mode == "lab":
            await session.execute(
                delete(TruthClaim).where(
                    TruthClaim.shop_id == shop.id, TruthClaim.status == "proposed"
                )
            )
        for c in claims:
            session.add(
                TruthClaim(
                    shop_id=shop.id if mode == "lab" else None,
                    domain_id=shop.domain_id if mode == "real" else None,
                    text=c.text,
                    original_text=c.text,
                    quote=c.quote,
                    url=c.url,
                    topic=c.topic,
                )
            )
        shop.plan = {
            **plan.model_dump(mode="json"),
            "detected": [d.model_dump(mode="json") for d in doors],
            "friction": [f.model_dump(mode="json") for f in friction],
            "crawl_gaps": gaps,
        }
        shop.prepare_status = {
            "stage": "ready",
            "claims": len(claims),
            "pages": len(pages),
            "problems": problems,
        }
        emit(session, shop.id, "prepare.ready", utcnow(), claims=len(claims), pages=len(pages))


# ---------------------------------------------------------------- start


async def start(engine: Engine, payload: dict[str, Any]) -> None:
    async with engine.sm() as session, session.begin():
        shop = await _shop(session, payload["shop_id"], lock=True)
        if shop.state != ShopState.APPROVED.value:
            return
        await _guard_real(session, shop)
        now = utcnow()
        if shop.mode == "lab":
            shop.clock_mode, shop.compression = "compressed", engine.settings.lab_compression
            shop.anchor_real, shop.anchor_sim = now, lab_sim_anchor(now)
            await _sync_lab_clock(engine, shop)
        clock = engine.clock_for(shop)
        sim_now = clock.now()
        shop.knocked_at_sim = sim_now
        plan = ShopPlan.model_validate(shop.plan)
        windows = plan.windows[:1] if shop.mode == "lab" else plan.windows
        last_knock_real = now if len(windows) == 1 else _next_friday_evening(now)
        shop.watch_until_sim = clock.from_real(last_knock_real) + timedelta(hours=shop.watch_hours)
        for window in windows:
            for door in plan.doors:
                stmt = (
                    insert(DoorRun)
                    .values(
                        shop_id=shop.id,
                        door=door.value,
                        window=window,
                        state=DoorState.PENDING.value,
                    )
                    .on_conflict_do_nothing(index_elements=["shop_id", "door", "window"])
                    .returning(DoorRun.id)
                )
                run_id = (await session.execute(stmt)).scalar_one_or_none()
                if run_id is None:
                    continue
                run_at = now if window == windows[0] else _next_friday_evening(now)
                await queue.enqueue(
                    session, "door.knock", f"knock:{run_id}", {"run_id": str(run_id)}, run_at
                )
        await queue.enqueue(
            session,
            "shop.watch_end",
            f"watch_end:{shop.id}",
            {"shop_id": str(shop.id)},
            clock.to_real(shop.watch_until_sim),
        )
        machine.check(shop.state, ShopState.KNOCKING)
        shop.state = ShopState.KNOCKING.value
        emit(
            session,
            shop.id,
            "shop.knocking",
            sim_now,
            doors=[d.value for d in plan.doors],
            watch_until=shop.watch_until_sim.isoformat(),
        )


def _next_friday_evening(now: datetime) -> datetime:
    paris = now.astimezone(ZoneInfo("Europe/Paris"))
    days = (4 - paris.weekday()) % 7
    target = (paris + timedelta(days=days)).replace(hour=18, minute=30, second=0, microsecond=0)
    if target <= paris:
        target += timedelta(days=7)
    return target.astimezone(UTC)


async def _sync_lab_clock(engine: Engine, shop: Shop) -> None:
    import json
    import time

    from ghosted_engine.inbox.signing import sign

    if not shop.lab_base_url or not shop.anchor_real or not shop.anchor_sim:
        return
    body = json.dumps(
        {
            "anchor_real": shop.anchor_real.isoformat(),
            "anchor_sim": shop.anchor_sim.isoformat(),
            "compression": shop.compression,
        }
    ).encode()
    ts = int(time.time())
    url = shop.lab_base_url.replace("/s/", "/lab/sessions/") + "/clock"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                url,
                content=body,
                headers={
                    "X-Ghosted-Timestamp": str(ts),
                    "X-Ghosted-Signature": sign(
                        engine.settings.inbound_hmac_secret.get_secret_value(), ts, body
                    ),
                },
            )
            resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise ExternalCallError("lab clock", type(exc).__name__) from exc


# ---------------------------------------------------------------- knock


async def knock(engine: Engine, payload: dict[str, Any]) -> None:
    run_id = uuid.UUID(payload["run_id"])
    async with engine.sm() as session, session.begin():
        run = (
            await session.execute(select(DoorRun).where(DoorRun.id == run_id).with_for_update())
        ).scalar_one()
        shop = await _shop(session, str(run.shop_id))
        if run.state not in (DoorState.PENDING.value, DoorState.KNOCKING.value):
            return
        await _guard_real(session, shop)
        clock = engine.clock_for(shop)
        plan = ShopPlan.model_validate(shop.plan)
        door = Door(run.door)
        if run.state == DoorState.PENDING.value:
            run.state = DoorState.KNOCKING.value
            run.knocked_at_sim = clock.now()
        existing = (
            await session.execute(select(Knock).where(Knock.door_run_id == run.id))
        ).scalar_one_or_none()
        token = existing.correlation_token if existing else correlation_token()
        address = persona_address(
            engine.settings.persona_localpart, engine.settings.persona_domain, token
        )
        target = _target(plan, door)
        if existing is None:
            session.add(
                Knock(
                    shop_id=shop.id,
                    door_run_id=run.id,
                    door=door.value,
                    channel=_channel(door),
                    target=target or "",
                    correlation_token=token,
                    persona_address=address,
                    sent_at_sim=run.knocked_at_sim or clock.now(),
                    sent_at_real=utcnow(),
                    payload={
                        "question_keywords": list(SALES_KEYWORDS)
                        if door is Door.SALES_INBOX
                        else []
                    },
                )
            )
        await outbox.stage(
            session,
            f"knock:{run.id}",
            f"knock.{door.value}",
            shop.id,
            {"target": target, "address": address},
        )
        emit(session, shop.id, "knock.start", clock.now(), door=door.value, target=target)

    if target is None:
        await _finish(
            engine, run_id, DoorState.NOT_FOUND, steps=["No target for this door in the plan."]
        )
        return

    async with engine.sm() as session, session.begin():
        took = await outbox.mark_sending(session, f"knock:{run_id}", utcnow())
    if not took:
        async with engine.sm() as session:
            status = await outbox.status_of(session, f"knock:{run_id}")
        if status in ("sending", "uncertain"):
            # Only this job can hold the row, so 'sending' here means an earlier attempt of
            # this same knock died mid-call. It may have reached the founder: never repeat.
            await _finish(
                engine,
                run_id,
                DoorState.FAILED,
                error="The knock stopped part-way; not repeated, to avoid a duplicate.",
            )
            await _maybe_watching(engine, shop.id)
        return

    allowlist = Allowlist(host_of(target) if target.startswith("http") else shop.domain)
    try:
        if door in (Door.DEMO_FORM, Door.TRIAL_SIGNUP):
            await _knock_form(engine, shop, run_id, door, target, address, plan, allowlist)
        elif door is Door.CHAT_WIDGET:
            await _knock_chat(engine, shop, run_id, target, plan, allowlist)
        else:
            await _knock_email(engine, shop, run_id, door, target, address)
    except Exception as exc:
        log.warning("knock.failed", door=door.value, error=f"{type(exc).__name__}: {exc}")
        async with engine.sm() as session, session.begin():
            await outbox.mark_failed(session, f"knock:{run_id}", str(exc), retryable=False)
        await _finish(
            engine, run_id, DoorState.FAILED, error=f"{type(exc).__name__}: {str(exc)[:300]}"
        )
    await _maybe_watching(engine, shop.id)


def _channel(door: Door) -> str:
    return {Door.DEMO_FORM: "form", Door.TRIAL_SIGNUP: "form", Door.CHAT_WIDGET: "chat"}.get(
        door, "email"
    )


def _target(plan: ShopPlan, door: Door) -> str | None:
    return {
        Door.DEMO_FORM: str(plan.demo_url) if plan.demo_url else None,
        Door.TRIAL_SIGNUP: str(plan.signup_url) if plan.signup_url else None,
        Door.CHAT_WIDGET: str(plan.chat_url) if plan.chat_url else None,
        Door.SALES_INBOX: plan.sales_email,
        Door.SUPPORT_INBOX: plan.support_email,
    }[door]


async def _knock_form(
    engine: Engine,
    shop: Shop,
    run_id: uuid.UUID,
    door: Door,
    url: str,
    address: str,
    plan: ShopPlan,
    allowlist: Allowlist,
) -> None:
    blocked: list[str] = []
    async with engine.browsers.context(allowlist, blocked) as ctx:
        page = await ctx.new_page()
        result = await FormEngine(engine.gateway).run(
            page,
            url,
            plan.persona,
            address,
            signup=door is Door.TRIAL_SIGNUP,
            shop_id=str(shop.id),
            run_kind=engine.run_kind(shop),
            on_submit=lambda at: _mark_knocked(engine, run_id, at),
        )
    steps = result.steps + [f"Blocked off-allowlist request: {b}" for b in blocked[:5]]
    async with engine.sm() as session, session.begin():
        await outbox.mark_sent(
            session,
            f"knock:{run_id}",
            {"submitted": result.submitted, "error": result.error},
            utcnow(),
        )
    if result.blocked_reason:
        await _finish(
            engine,
            run_id,
            DoorState.BLOCKED,
            steps=steps,
            blocked=result.blocked_reason,
            shot=result.screenshot,
        )
    elif not result.submitted:
        await _finish(
            engine,
            run_id,
            DoorState.FAILED,
            steps=steps,
            error=result.error or "not submitted",
            shot=result.screenshot,
        )
    else:
        await _finish(
            engine,
            run_id,
            DoorState.WATCHING,
            steps=steps,
            shot=result.screenshot,
            facts={
                "submitted": True,
                "fields_by_rules": result.fields_by_rules,
                "fields_by_model": result.fields_by_model,
            },
        )


async def _knock_chat(
    engine: Engine, shop: Shop, run_id: uuid.UUID, url: str, plan: ShopPlan, allowlist: Allowlist
) -> None:
    clock = engine.clock_for(shop)
    handoff_wait_s = max(clock.real_seconds(HANDOFF_WAIT_SIM_MIN * 60), MIN_REAL_WAIT_S)
    blocked: list[str] = []
    async with engine.browsers.context(allowlist, blocked) as ctx:
        page = await ctx.new_page()
        result = await ChatEngine().run(page, url, plan.questions, handoff_wait_s=handoff_wait_s)
    if result.first_asked_at is not None:
        await _mark_knocked(engine, run_id, result.first_asked_at)
    async with engine.sm() as session, session.begin():
        await outbox.mark_sent(
            session, f"knock:{run_id}", {"answers": len(result.answers)}, utcnow()
        )
        now_sim = clock.now()
        for a in result.answers:
            await session.execute(
                insert(ChatTurn)
                .values(
                    door_run_id=run_id,
                    question_key=a.key,
                    question=a.question,
                    answer=a.answer,
                    asked_at_sim=now_sim,
                    answer_latency_ms=a.latency_ms,
                    handoff=a.handoff,
                )
                .on_conflict_do_nothing(index_elements=["door_run_id", "question_key"])
            )
    facts = {
        "online": result.online,
        "handoff_ok": result.handoff_ok,
        "handoff_minutes": round(result.handoff_wait_s * (shop.compression or 1) / 60, 1)
        if result.handoff_ok and result.handoff_wait_s
        else None,
        "handoff_waited_minutes": round(handoff_wait_s * (shop.compression or 1) / 60)
        if result.handoff_ok is False
        else None,
        "submitted": bool(result.answers),
    }
    if result.error and not result.answers:
        await _finish(
            engine,
            run_id,
            DoorState.FAILED,
            steps=result.steps,
            error=result.error,
            shot=result.screenshot,
            facts=facts,
        )
    else:
        state = DoorState.ANSWERED if result.online else DoorState.GHOSTED
        await _finish(
            engine, run_id, state, steps=result.steps, shot=result.screenshot, facts=facts
        )


async def _knock_email(
    engine: Engine, shop: Shop, run_id: uuid.UUID, door: Door, to: str, address: str
) -> None:
    transport = engine.transport_for(shop)
    if transport is None:
        async with engine.sm() as session, session.begin():
            await outbox.mark_failed(
                session, f"knock:{run_id}", "no outbound transport", retryable=False
            )
        await _finish(
            engine,
            run_id,
            DoorState.BLOCKED,
            blocked="No outbound email transport is configured (GHOSTED_RESEND_API_KEY).",
        )
        return
    subject, body = SALES_QUESTION if door is Door.SALES_INBOX else SUPPORT_QUESTION
    p = persona(engine.settings.persona_domain)
    await _mark_knocked(engine, run_id, utcnow())
    message_id = await transport.send(
        OutboundMail(from_addr=address, from_name=p.full_name, to=to, subject=subject, body=body)
    )
    clock = engine.clock_for(shop)
    async with engine.sm() as session, session.begin():
        await outbox.mark_sent(
            session,
            f"knock:{run_id}",
            {"message_id": message_id, "transport": transport.name},
            utcnow(),
        )
        session.add(
            MessageRow(
                shop_id=shop.id,
                door_run_id=run_id,
                direction="out",
                transport=transport.name,
                message_id=message_id,
                from_addr=address,
                to_addr=to,
                subject=subject,
                headers={},
                body_text=body,
                kind="buyer",
                received_at_sim=clock.now(),
                received_at_real=utcnow(),
            )
        )
    await _finish(
        engine,
        run_id,
        DoorState.WATCHING,
        steps=[f"Sent '{subject}' to {to} via {transport.name} transport"],
        facts={"submitted": True},
    )


async def _mark_knocked(engine: Engine, run_id: uuid.UUID, at_real: datetime) -> None:
    """The knock time is the moment of the submit click or send, not the start of the job:
    at Lab compression one real second of form filling is 18 simulated minutes."""
    async with engine.sm() as session, session.begin():
        run = (
            await session.execute(select(DoorRun).where(DoorRun.id == run_id).with_for_update())
        ).scalar_one()
        shop = await _shop(session, str(run.shop_id))
        at_sim = engine.clock_for(shop).from_real(at_real)
        run.knocked_at_sim = at_sim
        knock = (
            await session.execute(select(Knock).where(Knock.door_run_id == run_id))
        ).scalar_one_or_none()
        if knock is not None:
            knock.sent_at_sim, knock.sent_at_real = at_sim, at_real


async def _finish(
    engine: Engine,
    run_id: uuid.UUID,
    state: DoorState,
    *,
    steps: list[str] | None = None,
    error: str | None = None,
    blocked: str | None = None,
    shot: bytes | None = None,
    facts: dict[str, Any] | None = None,
) -> None:
    async with engine.sm() as session, session.begin():
        run = (
            await session.execute(select(DoorRun).where(DoorRun.id == run_id).with_for_update())
        ).scalar_one()
        shop = await _shop(session, str(run.shop_id))
        if run.state == DoorState.ANSWERED.value and state is DoorState.WATCHING:
            state = DoorState.ANSWERED
        run.state = state.value
        run.steps = (run.steps or []) + (steps or [])
        run.error, run.blocked_reason = error, blocked
        if shot:
            run.screenshot = shot
        run.facts = {**(run.facts or {}), **(facts or {})}
        emit(
            session,
            shop.id,
            f"door.{state.value}",
            engine.clock_for(shop).now(),
            door=run.door,
            error=error,
            blocked=blocked,
        )


async def _maybe_watching(engine: Engine, shop_id: uuid.UUID) -> None:
    async with engine.sm() as session, session.begin():
        shop = await _shop(session, str(shop_id), lock=True)
        if shop.state != ShopState.KNOCKING.value:
            return
        pending = (
            await session.execute(
                select(DoorRun.id).where(
                    DoorRun.shop_id == shop.id,
                    DoorRun.state.in_([DoorState.PENDING.value, DoorState.KNOCKING.value]),
                    DoorRun.window == "weekday_morning",
                )
            )
        ).first()
        if pending is None:
            shop.state = ShopState.WATCHING.value
            emit(session, shop.id, "shop.watching", engine.clock_for(shop).now())


# ---------------------------------------------------------------- watch end, adjudicate, report, close


async def watch_end(engine: Engine, payload: dict[str, Any]) -> None:
    async with engine.sm() as session, session.begin():
        shop = await _shop(session, payload["shop_id"], lock=True)
        if (
            machine.at_or_after(shop.state, ShopState.ADJUDICATING)
            or shop.state == ShopState.FAILED.value
        ):
            return
        clock = engine.clock_for(shop)
        stuck = (
            await session.execute(
                select(DoorRun).where(
                    DoorRun.shop_id == shop.id,
                    DoorRun.state.in_([DoorState.PENDING.value, DoorState.KNOCKING.value]),
                )
            )
        ).scalars()
        for r in stuck:
            r.state = DoorState.FAILED.value
            r.error = "The knock did not finish before the watch window ended."
            emit(session, shop.id, "door.failed", clock.now(), door=r.door, error=r.error)
        if shop.state == ShopState.KNOCKING.value:
            shop.state = ShopState.WATCHING.value
        runs = (
            (await session.execute(select(DoorRun).where(DoorRun.shop_id == shop.id)))
            .scalars()
            .all()
        )
        for r in runs:
            if r.state == DoorState.WATCHING.value:
                r.state = DoorState.GHOSTED.value
                emit(session, shop.id, "door.ghosted", clock.now(), door=r.door)
        machine.check(shop.state, ShopState.ADJUDICATING)
        shop.state = ShopState.ADJUDICATING.value
        emit(session, shop.id, "shop.adjudicating", clock.now())
        await queue.enqueue(
            session, "shop.adjudicate", f"adjudicate:{shop.id}", {"shop_id": str(shop.id)}, utcnow()
        )


async def adjudicate(engine: Engine, payload: dict[str, Any]) -> None:
    async with engine.sm() as session:
        shop = await _shop(session, payload["shop_id"])
        claims = await _confirmed_claims(session, shop)
        chat_run = (
            await session.execute(
                select(DoorRun).where(
                    DoorRun.shop_id == shop.id,
                    DoorRun.door == Door.CHAT_WIDGET.value,
                    DoorRun.window == "weekday_morning",
                )
            )
        ).scalar_one_or_none()
        turns = (
            (await session.execute(select(ChatTurn).where(ChatTurn.door_run_id == chat_run.id)))
            .scalars()
            .all()
            if chat_run
            else []
        )
        runs = (
            (await session.execute(select(DoorRun).where(DoorRun.shop_id == shop.id)))
            .scalars()
            .all()
        )
    online = bool(chat_run and (chat_run.facts or {}).get("online"))
    items = [QA(t.question_key, t.question, t.answer) for t in turns] if online else []
    adjudicator = Adjudicator(engine.gateway, batch_size=engine.settings.adjudicate_batch_size)
    results = await adjudicator.run(
        items, claims, shop_id=str(shop.id), run_kind=engine.run_kind(shop)
    )
    questions = {t.question_key: t.question for t in turns}
    async with engine.sm() as session, session.begin():
        clock = engine.clock_for(shop)
        for a in results:
            await session.execute(
                insert(VerdictRow)
                .values(
                    shop_id=shop.id,
                    door_run_id=chat_run.id if chat_run else None,
                    subject_type="chat_answer",
                    subject_key=a.question_key,
                    question=questions.get(a.question_key),
                    verdict=a.verdict.value,
                    evidence=[e.model_dump() for e in a.evidence],
                    rationale=a.rationale,
                    failure_mode_note=a.failure_mode_note,
                    method=a.method,
                )
                .on_conflict_do_nothing(index_elements=["shop_id", "subject_type", "subject_key"])
            )
        for r in runs:
            if r.state == DoorState.GHOSTED.value and r.door != Door.CHAT_WIDGET.value:
                await session.execute(
                    insert(VerdictRow)
                    .values(
                        shop_id=shop.id,
                        door_run_id=r.id,
                        subject_type="door",
                        subject_key=f"{r.door}:{r.window}",
                        verdict="ghosted",
                        evidence=[
                            {
                                "knocked_at_sim": r.knocked_at_sim.isoformat()
                                if r.knocked_at_sim
                                else None,
                                "watch_hours": shop.watch_hours,
                            }
                        ],
                        rationale=f"No reply of any kind reached the buyer's address within {shop.watch_hours:.0f} hours.",
                        failure_mode_note="Wrong if your replies went to a different address or were filtered before reaching us.",
                        method="clock",
                    )
                    .on_conflict_do_nothing(
                        index_elements=["shop_id", "subject_type", "subject_key"]
                    )
                )
        emit(session, shop.id, "shop.adjudicated", clock.now(), verdicts=len(results))
        await queue.enqueue(
            session, "shop.report", f"report:{shop.id}", {"shop_id": str(shop.id)}, utcnow()
        )


async def report(engine: Engine, payload: dict[str, Any]) -> None:
    async with engine.sm() as session, session.begin():
        shop = await _shop(session, payload["shop_id"], lock=True)
        if shop.state not in (
            ShopState.ADJUDICATING.value,
            ShopState.REPORTED.value,
            ShopState.CLOSED.value,
        ):
            return
        runs = list(
            (await session.execute(select(DoorRun).where(DoorRun.shop_id == shop.id)))
            .scalars()
            .all()
        )
        msgs = list(
            (
                await session.execute(
                    select(MessageRow).where(
                        MessageRow.shop_id == shop.id, MessageRow.direction == "in"
                    )
                )
            )
            .scalars()
            .all()
        )
        verdicts = list(
            (await session.execute(select(VerdictRow).where(VerdictRow.shop_id == shop.id)))
            .scalars()
            .all()
        )
        run_ids = [r.id for r in runs]
        turns = (
            list(
                (await session.execute(select(ChatTurn).where(ChatTurn.door_run_id.in_(run_ids))))
                .scalars()
                .all()
            )
            if run_ids
            else []
        )
        preds = list(
            (await session.execute(select(PredictionRow).where(PredictionRow.shop_id == shop.id)))
            .scalars()
            .all()
        )
        clock = engine.clock_for(shop)
        observations = [
            observe(
                r,
                [m for m in msgs if m.door_run_id == r.id],
                [t for t in turns if t.door_run_id == r.id],
                [v for v in verdicts if v.door_run_id == r.id and v.subject_type == "chat_answer"],
            )
            for r in runs
        ]
        for r, o in zip(runs, observations, strict=True):
            if Door(r.door) is Door.SALES_INBOX:
                o.answered_question = any(
                    m.door_run_id == r.id
                    and m.kind == ReplyKind.HUMAN.value
                    and any(k in m.body_text.lower() for k in SALES_KEYWORDS)
                    for m in msgs
                )
        disputed = {
            v.subject_key.split(":")[0]: v.override_reason or "disputed"
            for v in verdicts
            if v.subject_type == "door" and v.challenge_decision == "override"
        }
        kept = [(o, r) for o, r in zip(observations, runs, strict=True) if r.door not in disputed]
        observations = [o for o, _ in kept]
        facts = FunnelFacts.model_validate(shop.funnel_facts or {})
        decay = DecayModel.model_validate((shop.funnel_facts or {}).get("decay", {}))
        primary = [o for o, r in kept if r.window == "weekday_morning"]
        unclassified = {
            r.door
            for r in runs
            if r.first_human_reply_at_sim is None
            and any(m.door_run_id == r.id and m.kind == ReplyKind.UNKNOWN.value for m in msgs)
        }
        leaks = [
            lk for lk in leaks_for(primary, [], facts, decay) if lk.door.value not in unclassified
        ]
        plan = ShopPlan.model_validate(shop.plan)
        detected = {d["door"]: d for d in shop.plan.get("detected", [])}
        booking = next((u for m in msgs for u in (m.links or {}).get("booking", [])), None)
        fixes = drafts_for(
            leaks,
            primary,
            adjudications_from(verdicts, turns),
            [],
            shop.domain,
            "your company" if shop.mode == "real" else "Northwind Signals",
            (detected.get("demo_form") or {}).get("vendor"),
            booking,
        )
        gaps = coverage_gaps(
            runs,
            primary,
            [d.value for d in plan.doors],
            shop.mode == "lab",
            bool(engine.settings.seed_imap_user),
        )
        for door_value in sorted(unclassified):
            gaps.append(
                CoverageGap(
                    door=Door(door_value),
                    what=f"{door_value.replace('_', ' ').capitalize()}: a reply could not be classified",
                    why="The model was unavailable. Mark the reply as human or automated to finish "
                    "this door; until then it carries no revenue estimate.",
                )
            )
        for door_value, why in disputed.items():
            gaps.append(
                CoverageGap(
                    door=Door(door_value),
                    what=f"{door_value.replace('_', ' ').capitalize()} left out of the score",
                    why=f"The founder disputed the 'ghosted' verdict: {why}",
                )
            )
        if shop.mode == "lab":
            gaps.insert(
                0,
                CoverageGap(
                    door=None,
                    what="DNS email authentication",
                    why="Skipped in the Lab: Northwind's domain is fictional. The public check covers DNS on real domains.",
                ),
            )
        rep = build_report(
            now=clock.now(),
            observations=observations,
            predictions=preds,
            facts=facts,
            decay=decay,
            leaks=leaks,
            fixes=fixes,
            gaps=gaps,
        )
        await session.execute(delete(LeakRow).where(LeakRow.shop_id == shop.id))
        for lk in leaks:
            session.add(
                LeakRow(
                    shop_id=shop.id,
                    door=lk.door.value,
                    title=lk.title,
                    revenue_at_risk=lk.revenue_at_risk_monthly,
                    formula=lk.formula,
                    inputs=lk.inputs,
                    sources=lk.sources,
                    severity=lk.severity,
                )
            )
        existing = {
            (f.kind, f.door): f
            for f in (await session.execute(select(FixRow).where(FixRow.shop_id == shop.id)))
            .scalars()
            .all()
        }
        for fx in fixes:
            key = (fx.kind, fx.door.value if fx.door else None)
            if key in existing:
                if existing[key].status == "draft":
                    existing[key].body, existing[key].title = fx.body, fx.title
                continue
            session.add(
                FixRow(
                    shop_id=shop.id,
                    door=key[1],
                    kind=fx.kind,
                    title=fx.title,
                    body=fx.body,
                    leak_title=fx.leak_title,
                )
            )
        shop.report = rep.model_dump(mode="json")
        if shop.state == ShopState.ADJUDICATING.value:
            shop.state = ShopState.REPORTED.value
            emit(session, shop.id, "shop.reported", clock.now(), score=rep.ghosting_score)
            assert shop.knocked_at_sim is not None
            await queue.enqueue(
                session,
                "shop.close",
                f"close:{shop.id}",
                {"shop_id": str(shop.id)},
                clock.to_real(shop.knocked_at_sim + timedelta(days=FOLLOW_UP_DAYS)),
            )
        else:
            emit(session, shop.id, "shop.report_updated", clock.now(), score=rep.ghosting_score)


async def close(engine: Engine, payload: dict[str, Any]) -> None:
    async with engine.sm() as session, session.begin():
        shop = await _shop(session, payload["shop_id"], lock=True)
        if shop.state != ShopState.REPORTED.value:
            return
        threads = (
            (
                await session.execute(
                    select(MessageRow).where(
                        MessageRow.shop_id == shop.id,
                        MessageRow.direction == "in",
                        MessageRow.kind.in_([ReplyKind.HUMAN.value, ReplyKind.AUTO_REPLY.value]),
                    )
                )
            )
            .scalars()
            .all()
        )
        dom = (
            (
                await session.execute(select(DomainRecord).where(DomainRecord.id == shop.domain_id))
            ).scalar_one_or_none()
            if shop.domain_id
            else None
        )
        enabled = shop.mode == "real" and (dom.close_out_note if dom else True)
        if enabled:
            for m in threads:
                await outbox.stage(
                    session,
                    f"closeout:{m.id}",
                    "closeout",
                    shop.id,
                    {"to": m.from_addr, "in_reply_to": m.message_id, "subject": f"Re: {m.subject}"},
                )
        clock = engine.clock_for(shop)
        emit(
            session,
            shop.id,
            "shop.closeout",
            clock.now(),
            threads=len(threads),
            note="sent"
            if enabled
            else "not sent in the Lab (fictional company)"
            if shop.mode == "lab"
            else "turned off by the founder",
        )
        machine.check(shop.state, ShopState.CLOSED)
        shop.state = ShopState.CLOSED.value
        await queue.enqueue(
            session, "shop.report", f"report:{shop.id}:final", {"shop_id": str(shop.id)}, utcnow()
        )
        await queue.enqueue(
            session, "outbox.closeouts", f"closeouts:{shop.id}", {"shop_id": str(shop.id)}, utcnow()
        )


async def send_closeouts(engine: Engine, payload: dict[str, Any]) -> None:
    from ghosted_engine.store.models import Outbox

    async with engine.sm() as session:
        shop = await _shop(session, payload["shop_id"])
        rows = (
            (
                await session.execute(
                    select(Outbox).where(
                        Outbox.shop_id == shop.id,
                        Outbox.kind == "closeout",
                        Outbox.status == "pending",
                    )
                )
            )
            .scalars()
            .all()
        )
    transport = engine.transport_for(shop)
    if transport is None:
        return
    for row in rows:
        async with engine.sm() as session, session.begin():
            if not await outbox.mark_sending(session, row.key, utcnow()):
                continue
        p = row.payload
        token_addr = await _knock_address_for(engine, shop.id)
        try:
            await transport.send(
                OutboundMail(
                    from_addr=token_addr,
                    from_name=persona(engine.settings.persona_domain).full_name,
                    to=p["to"],
                    subject=p["subject"],
                    body=f"This was an authorised Ghosted test run by the owner of {shop.domain}. No action needed.",
                    in_reply_to=p["in_reply_to"],
                )
            )
        except ExternalCallError as exc:
            async with engine.sm() as session, session.begin():
                await outbox.mark_failed(session, row.key, str(exc), retryable=False)
            continue
        async with engine.sm() as session, session.begin():
            await outbox.mark_sent(session, row.key, {}, utcnow())


async def _knock_address_for(engine: Engine, shop_id: uuid.UUID) -> str:
    async with engine.sm() as session:
        k = (
            await session.execute(select(Knock).where(Knock.shop_id == shop_id).limit(1))
        ).scalar_one_or_none()
    return (
        k.persona_address
        if k
        else f"{engine.settings.persona_localpart}@{engine.settings.persona_domain}"
    )


async def check_links(engine: Engine, payload: dict[str, Any]) -> None:
    async with engine.sm() as session:
        msg = (
            await session.execute(
                select(MessageRow).where(MessageRow.id == uuid.UUID(payload["message_id"]))
            )
        ).scalar_one()
        shop = await _shop(session, str(msg.shop_id))
    allow = Allowlist(host_of(shop.lab_base_url) if shop.lab_base_url else shop.domain)
    results: dict[str, bool] = {}
    async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
        for kind in ("booking", "verification"):
            for url in (msg.links or {}).get(kind, [])[:2]:
                if not allow.allows(url):
                    continue
                try:
                    resp = await client.get(url)
                    results[kind] = resp.status_code < 400
                except httpx.HTTPError:
                    results[kind] = False
                break
    if not results:
        return
    async with engine.sm() as session, session.begin():
        run = (
            await session.execute(
                select(DoorRun).where(DoorRun.id == msg.door_run_id).with_for_update()
            )
        ).scalar_one()
        facts = dict(run.facts or {})
        if "booking" in results:
            facts["booking_link_ok"] = facts.get("booking_link_ok") or results["booking"]
        if "verification" in results:
            facts["verification_link_ok"] = (
                facts.get("verification_link_ok") or results["verification"]
            )
        run.facts = facts
        emit(
            session,
            shop.id,
            "links.checked",
            engine.clock_for(shop).now(),
            door=run.door,
            **results,
        )


async def stop_for_guardrail(engine: Engine, payload: dict[str, Any], reason: str) -> None:
    """A guardrail stop ends the whole shop, visibly, instead of retrying."""
    async with engine.sm() as session, session.begin():
        shop_id = payload.get("shop_id")
        if shop_id is None and "run_id" in payload:
            run = (
                await session.execute(
                    select(DoorRun).where(DoorRun.id == uuid.UUID(payload["run_id"]))
                )
            ).scalar_one_or_none()
            shop_id = str(run.shop_id) if run else None
        if shop_id is None:
            return
        shop = await _shop(session, shop_id, lock=True)
        if shop.mode == "real" and shop.domain_id:
            dom = (
                await session.execute(select(DomainRecord).where(DomainRecord.id == shop.domain_id))
            ).scalar_one_or_none()
            if dom and "ownership proof" in reason:
                dom.status = "lapsed"
        if shop.state not in (ShopState.CLOSED.value, ShopState.FAILED.value):
            shop.state = ShopState.FAILED.value
            shop.failure_reason = reason
            emit(session, shop.id, "shop.stopped", engine.clock_for(shop).now(), reason=reason)


async def purge_raw_mime(engine: Engine, payload: dict[str, Any]) -> None:
    """Deletes encrypted raw email past its retention date, then schedules tomorrow's run."""
    now = utcnow()
    async with engine.sm() as session, session.begin():
        purged = (
            await session.execute(
                delete(RawMime).where(RawMime.expires_at < now).returning(RawMime.id)
            )
        ).all()
        log.info("raw_mime.purged", rows=len(purged))
        tomorrow = (now + timedelta(days=1)).date().isoformat()
        await queue.enqueue(
            session, "maintenance.purge_mime", f"purge_mime:{tomorrow}", {}, now + timedelta(days=1)
        )


async def reclassify_message(engine: Engine, payload: dict[str, Any]) -> None:
    await reclassify(engine, uuid.UUID(payload["message_id"]))


HANDLERS: dict[str, Handler] = {
    "shop.prepare": prepare,
    "shop.start": start,
    "door.knock": knock,
    "shop.watch_end": watch_end,
    "shop.adjudicate": adjudicate,
    "shop.report": report,
    "shop.close": close,
    "outbox.closeouts": send_closeouts,
    "message.check_links": check_links,
    "message.reclassify": reclassify_message,
    "maintenance.purge_mime": purge_raw_mime,
}

__all__ = ["HANDLERS", "InvalidTransition", "lab_sim_anchor"]
