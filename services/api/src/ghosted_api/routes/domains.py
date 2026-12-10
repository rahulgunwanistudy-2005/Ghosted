"""Owner verification (checkpoint 1), the team notice, cohort consent, and real shops."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException
from ghosted_engine.clock import utcnow
from ghosted_engine.errors import GuardrailViolation
from ghosted_engine.guards.policy import require_cooldown
from ghosted_engine.ownership import WELL_KNOWN_PATH, check_ownership, new_token
from ghosted_engine.shop.events import audit, emit
from ghosted_engine.store import queue
from ghosted_engine.store.models import CohortConsent, DomainRecord, Shop, TeamNoticeAck
from ghosted_engine.web.fetch import normalise_domain
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ghosted_api.deps import RunnerDep, SessionDep, SettingsDep, UserDep
from ghosted_api.schemas import (
    DomainIn,
    DomainOut,
    DomainSettingsIn,
    RealShopIn,
    ShopCreated,
    TeamNoticeIn,
)

router = APIRouter(prefix="/api", tags=["domains"])
TEAM_NOTICE_VERSION = "2026-12"


async def _out(session: AsyncSession, d: DomainRecord) -> DomainOut:
    acked = (
        await session.execute(select(TeamNoticeAck.id).where(TeamNoticeAck.domain_id == d.id))
    ).first() is not None
    consent = (
        await session.execute(
            select(CohortConsent.id).where(
                CohortConsent.domain_id == d.id, CohortConsent.revoked_at.is_(None)
            )
        )
    ).first() is not None
    last_shop = (
        await session.execute(
            select(func.max(Shop.created_at)).where(
                Shop.domain_id == d.id, Shop.mode == "real", Shop.state != "failed"
            )
        )
    ).scalar_one_or_none()
    return DomainOut(
        id=d.id,
        domain=d.domain,
        status=d.status,
        method=d.method,
        verification_token=d.verification_token,
        txt_record=f"ghosted-verify={d.verification_token}",
        well_known_url=f"https://{d.domain}{WELL_KNOWN_PATH}",
        verified_at=d.verified_at,
        last_checked_at=d.last_checked_at,
        team_notice_acked=acked,
        cohort_consent=consent,
        close_out_note=d.close_out_note,
        last_shop_at=last_shop,
    )


async def _domain(session: AsyncSession, domain_id: uuid.UUID, org_id: uuid.UUID) -> DomainRecord:
    d = (
        await session.execute(
            select(DomainRecord)
            .where(DomainRecord.id == domain_id, DomainRecord.org_id == org_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if d is None:
        raise HTTPException(404, "No such domain.")
    return d


@router.get("/domains")
async def list_domains(session: SessionDep, user: UserDep) -> list[DomainOut]:
    rows = (
        (await session.execute(select(DomainRecord).where(DomainRecord.org_id == user.org_id)))
        .scalars()
        .all()
    )
    return [await _out(session, d) for d in rows]


@router.post("/domains")
async def add_domain(body: DomainIn, session: SessionDep, user: UserDep) -> DomainOut:
    try:
        name = normalise_domain(body.domain)
    except ValueError as exc:
        raise HTTPException(422, "That does not look like a domain.") from exc
    async with session.begin():
        existing = (
            await session.execute(
                select(DomainRecord).where(
                    DomainRecord.org_id == user.org_id, DomainRecord.domain == name
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            existing = DomainRecord(org_id=user.org_id, domain=name, verification_token=new_token())
            session.add(existing)
            await session.flush()
            audit(
                session,
                actor=user.email,
                action="domain.add",
                subject_type="domain",
                subject_id=str(existing.id),
                org_id=user.org_id,
                domain=name,
            )
    return await _out(session, existing)


@router.post("/domains/{domain_id}/verify")
async def verify_domain(domain_id: uuid.UUID, session: SessionDep, user: UserDep) -> DomainOut:
    async with session.begin():
        d = await _domain(session, domain_id, user.org_id)
        domain, token = d.domain, d.verification_token
    method = await check_ownership(domain, token)
    async with session.begin():
        d = await _domain(session, domain_id, user.org_id)
        d.last_checked_at = utcnow()
        if method:
            d.status, d.method, d.verified_at = "verified", method, utcnow()
        elif d.status == "verified":
            d.status = "lapsed"
        audit(
            session,
            actor=user.email,
            action="domain.verify",
            subject_type="domain",
            subject_id=str(d.id),
            org_id=user.org_id,
            result=method or "not_found",
        )
    if not method:
        raise HTTPException(
            409,
            "No proof found yet. DNS changes can take a few minutes; check the TXT record "
            "or the file and try again.",
        )
    return await _out(session, d)


@router.post("/domains/{domain_id}/team-notice")
async def team_notice(
    domain_id: uuid.UUID, body: TeamNoticeIn, session: SessionDep, user: UserDep
) -> DomainOut:
    if not body.confirmed:
        raise HTTPException(422, "Confirm your team has been told before continuing.")
    async with session.begin():
        d = await _domain(session, domain_id, user.org_id)
        session.add(TeamNoticeAck(domain_id=d.id, user_id=user.id, notice_version=body.version))
        audit(
            session,
            actor=user.email,
            action="team_notice.ack",
            subject_type="domain",
            subject_id=str(d.id),
            org_id=user.org_id,
            version=body.version,
        )
    return await _out(session, d)


@router.post("/domains/{domain_id}/cohort-consent")
async def cohort_consent(
    domain_id: uuid.UUID, session: SessionDep, user: UserDep, revoke: bool = False
) -> DomainOut:
    async with session.begin():
        d = await _domain(session, domain_id, user.org_id)
        if revoke:
            rows = (
                await session.execute(
                    select(CohortConsent).where(
                        CohortConsent.domain_id == d.id, CohortConsent.revoked_at.is_(None)
                    )
                )
            ).scalars()
            for r in rows:
                r.revoked_at = utcnow()
        else:
            session.add(CohortConsent(domain_id=d.id, consented_by=user.email))
        audit(
            session,
            actor=user.email,
            action="cohort.revoke" if revoke else "cohort.consent",
            subject_type="domain",
            subject_id=str(d.id),
            org_id=user.org_id,
        )
    return await _out(session, d)


@router.patch("/domains/{domain_id}")
async def domain_settings(
    domain_id: uuid.UUID, body: DomainSettingsIn, session: SessionDep, user: UserDep
) -> DomainOut:
    async with session.begin():
        d = await _domain(session, domain_id, user.org_id)
        if body.close_out_note is not None:
            d.close_out_note = body.close_out_note
        if body.funnel_facts is not None:
            d.funnel_facts = body.funnel_facts.model_dump(mode="json")
        audit(
            session,
            actor=user.email,
            action="domain.settings",
            subject_type="domain",
            subject_id=str(d.id),
            org_id=user.org_id,
            **body.model_dump(mode="json", exclude_none=True),
        )
    return await _out(session, d)


@router.post("/real/shops")
async def create_real_shop(
    body: RealShopIn, session: SessionDep, user: UserDep, settings: SettingsDep, runner: RunnerDep
) -> ShopCreated:
    async with session.begin():
        d = await _domain(session, body.domain_id, user.org_id)
        if d.status != "verified":
            raise HTTPException(409, "Verify you own this domain first.")
        acked = (
            await session.execute(select(TeamNoticeAck.id).where(TeamNoticeAck.domain_id == d.id))
        ).first()
        if acked is None:
            raise HTTPException(409, "Confirm your team has been told about test shops first.")
        last = (
            await session.execute(
                select(func.max(Shop.created_at)).where(
                    Shop.domain_id == d.id, Shop.mode == "real", Shop.state != "failed"
                )
            )
        ).scalar_one_or_none()
        try:
            require_cooldown(last, utcnow(), settings.real_shop_cooldown_days)
        except GuardrailViolation as exc:
            raise HTTPException(429, exc.detail) from exc
        previous = (
            await session.execute(
                select(Shop.id)
                .where(Shop.domain_id == d.id, Shop.mode == "real", Shop.report.is_not(None))
                .order_by(Shop.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        shop = Shop(
            org_id=user.org_id,
            domain_id=d.id,
            domain=d.domain,
            mode="real",
            funnel_facts=d.funnel_facts,
            previous_shop_id=previous,
            created_by=user.email,
            prepare_status={"stage": "queued"},
        )
        session.add(shop)
        await session.flush()
        emit(session, shop.id, "shop.created", utcnow(), mode="real")
        audit(
            session,
            actor=user.email,
            action="shop.create",
            subject_type="shop",
            subject_id=str(shop.id),
            shop_id=shop.id,
            org_id=user.org_id,
            mode="real",
        )
        await queue.enqueue(
            session, "shop.prepare", f"prepare:{shop.id}", {"shop_id": str(shop.id)}, utcnow()
        )
    if runner:
        runner.poke()
    return ShopCreated(id=shop.id)
