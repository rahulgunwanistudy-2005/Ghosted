"""Public check: passive, no sign-in, one fresh check per domain per 24 hours."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, HTTPException
from ghosted_engine.clock import utcnow
from ghosted_engine.domain import PublicCheckResult
from ghosted_engine.errors import ExternalCallError
from ghosted_engine.publiccheck import PublicChecker
from ghosted_engine.store.models import PublicCheckRow
from ghosted_engine.web.fetch import normalise_domain
from pydantic import BaseModel
from sqlalchemy import select

from ghosted_api.deps import EngineDep, SessionDep, SettingsDep
from ghosted_api.schemas import PublicCheckIn

router = APIRouter(prefix="/api/public-check", tags=["public"])


class PublicCheckOut(BaseModel):
    id: uuid.UUID
    cached: bool
    next_fresh_check_at: str
    result: dict[str, Any]


@router.post("")
async def run_check(
    body: PublicCheckIn, session: SessionDep, engine: EngineDep, settings: SettingsDep
) -> PublicCheckOut:
    try:
        domain = normalise_domain(body.domain)
    except ValueError as exc:
        raise HTTPException(422, "That does not look like a domain.") from exc
    window = timedelta(hours=settings.public_check_cooldown_hours)
    async with session.begin():
        recent = (
            await session.execute(
                select(PublicCheckRow)
                .where(
                    PublicCheckRow.domain == domain, PublicCheckRow.created_at > utcnow() - window
                )
                .order_by(PublicCheckRow.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
    if recent is not None:
        return PublicCheckOut(
            id=recent.id,
            cached=True,
            next_fresh_check_at=(recent.created_at + window).isoformat(),
            result=recent.result,
        )
    try:
        result = await PublicChecker(fetcher=engine.fetcher).run(domain)
    except ExternalCallError as exc:
        raise HTTPException(502, f"The check could not finish: {exc}") from exc
    async with session.begin():
        row = PublicCheckRow(domain=domain, result=result.model_dump(mode="json"))
        session.add(row)
        await session.flush()
    return PublicCheckOut(
        id=row.id,
        cached=False,
        next_fresh_check_at=(utcnow() + window).isoformat(),
        result=row.result,
    )


@router.get("/{check_id}")
async def get_check(check_id: uuid.UUID, session: SessionDep) -> PublicCheckResult:
    row = (
        await session.execute(select(PublicCheckRow).where(PublicCheckRow.id == check_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "No such check.")
    return PublicCheckResult.model_validate(row.result)
