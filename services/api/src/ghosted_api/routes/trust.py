"""Trust page data: which models ran, on which free plan, how often. Computed from llm_calls."""

from __future__ import annotations

from fastapi import APIRouter
from ghosted_engine.llm.providers import build_chain
from ghosted_engine.store.models import AuditLog, LLMCall
from sqlalchemy import case, func, select

from ghosted_api.deps import SessionDep, SettingsDep, UserDep
from ghosted_api.schemas import ProviderUsage, TrustOut

router = APIRouter(prefix="/api", tags=["trust"])


@router.get("/trust")
async def trust(session: SessionDep, settings: SettingsDep) -> TrustOut:
    chain = [
        {
            "name": p.name,
            "model": p.model,
            "plan": p.plan,
            "open_weight": p.open_weight,
            "trains_on_inputs": p.trains_on_inputs,
            "configured": p.configured,
            "private_content_allowed": not p.trains_on_inputs,
        }
        for p in build_chain(settings)
    ]
    rows = (
        await session.execute(
            select(
                LLMCall.provider,
                LLMCall.model,
                func.count(),
                func.sum(case((LLMCall.cache_hit, 1), else_=0)),
                func.sum(case((LLMCall.ok, 0), else_=1)),
                func.coalesce(func.sum(LLMCall.prompt_tokens), 0),
                func.coalesce(func.sum(LLMCall.completion_tokens), 0),
            ).group_by(LLMCall.provider, LLMCall.model)
        )
    ).all()
    by_task = dict(
        (await session.execute(select(LLMCall.task, func.count()).group_by(LLMCall.task))).all()
    )
    since = (await session.execute(select(func.min(LLMCall.created_at)))).scalar_one_or_none()
    free = [p.name for p in build_chain(settings)]
    paid = (
        await session.execute(select(func.count()).where(LLMCall.provider.not_in(free)))
    ).scalar_one()
    return TrustOut(
        chain=chain,
        usage=[
            ProviderUsage(
                provider=r[0],
                model=r[1],
                calls=int(r[2]),
                cache_hits=int(r[3] or 0),
                failures=int(r[4] or 0),
                prompt_tokens=int(r[5]),
                completion_tokens=int(r[6]),
            )
            for r in rows
        ],
        usage_by_task={str(k): int(v) for k, v in by_task.items()},
        paid_calls=int(paid),
        since=since,
    )


@router.get("/audit")
async def audit_log(
    session: SessionDep, user: UserDep, limit: int = 100
) -> list[dict[str, object]]:
    rows = (
        await session.execute(
            select(AuditLog)
            .where(AuditLog.org_id == user.org_id)
            .order_by(AuditLog.created_at.desc())
            .limit(min(limit, 500))
        )
    ).scalars()
    return [
        {
            "at": a.created_at.isoformat(),
            "actor": a.actor,
            "action": a.action,
            "subject": f"{a.subject_type}:{a.subject_id}",
            "reason": a.reason,
            "data": a.data,
        }
        for a in rows
    ]
