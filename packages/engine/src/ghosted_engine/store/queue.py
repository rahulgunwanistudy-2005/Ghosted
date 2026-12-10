"""Durable Postgres job queue using SELECT ... FOR UPDATE SKIP LOCKED (ADR 0002).

Jobs are keyed for idempotency: enqueueing the same key twice is a no-op. A job whose
worker died is reclaimed after its lease expires.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ghosted_engine.store.models import Job

LEASE = timedelta(minutes=5)


@dataclass(frozen=True)
class ClaimedJob:
    id: int
    kind: str
    key: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int


async def enqueue(
    session: AsyncSession,
    kind: str,
    key: str,
    payload: dict[str, Any],
    run_at: datetime,
    max_attempts: int = 5,
) -> bool:
    """Returns True if a new job was created, False if the key already existed."""
    stmt = (
        insert(Job)
        .values(kind=kind, key=key, payload=payload, run_at=run_at, max_attempts=max_attempts)
        .on_conflict_do_nothing(index_elements=["key"])
        .returning(Job.id)
    )
    return (await session.execute(stmt)).scalar_one_or_none() is not None


async def claim(
    session: AsyncSession, worker_id: str, now: datetime, limit: int = 4
) -> list[ClaimedJob]:
    due = (
        select(Job.id)
        .where(
            or_(
                and_(Job.status == "queued", Job.run_at <= now),
                and_(Job.status == "running", Job.locked_at < now - LEASE),
            )
        )
        .order_by(Job.run_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    stmt = (
        update(Job)
        .where(Job.id.in_(due.scalar_subquery()))
        .values(status="running", locked_by=worker_id, locked_at=now, attempts=Job.attempts + 1)
        .returning(Job.id, Job.kind, Job.key, Job.payload, Job.attempts, Job.max_attempts)
    )
    rows = (await session.execute(stmt)).all()
    return [
        ClaimedJob(r.id, r.kind, r.key, dict(r.payload), r.attempts, r.max_attempts) for r in rows
    ]


async def complete(session: AsyncSession, job_id: int, now: datetime) -> None:
    await session.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(status="done", finished_at=now, locked_by=None, last_error=None)
    )


async def fail(session: AsyncSession, job: ClaimedJob, error: str, now: datetime) -> str:
    """Retry with exponential backoff, or mark dead once attempts are spent."""
    if job.attempts >= job.max_attempts:
        status, run_at = "dead", now
    else:
        status, run_at = "queued", now + timedelta(seconds=min(300, 2**job.attempts))
    await session.execute(
        update(Job)
        .where(Job.id == job.id)
        .values(status=status, run_at=run_at, last_error=error[:2000], locked_by=None)
    )
    return status


async def next_due(session: AsyncSession) -> datetime | None:
    return (
        await session.execute(
            select(Job.run_at).where(Job.status == "queued").order_by(Job.run_at).limit(1)
        )
    ).scalar_one_or_none()
