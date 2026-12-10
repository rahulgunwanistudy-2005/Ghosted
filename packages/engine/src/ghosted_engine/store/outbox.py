"""Outbox for external side effects. A row moves pending -> sending -> sent.

A crash while 'sending' leaves the row as 'sending'; recovery marks it 'uncertain' and never
repeats it. That trades a possible missing knock (reported, not hidden) for zero duplicates.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ghosted_engine.store.models import Outbox


async def stage(
    session: AsyncSession, key: str, kind: str, shop_id: uuid.UUID | None, payload: dict[str, Any]
) -> None:
    await session.execute(
        insert(Outbox)
        .values(key=key, kind=kind, shop_id=shop_id, payload=payload)
        .on_conflict_do_nothing(index_elements=["key"])
    )


async def mark_sending(session: AsyncSession, key: str, now: datetime) -> bool:
    """Atomically take the row from pending to sending. False if someone already did."""
    res = await session.execute(
        update(Outbox)
        .where(Outbox.key == key, Outbox.status == "pending")
        .values(status="sending", attempts=Outbox.attempts + 1, sending_at=now)
        .returning(Outbox.id)
    )
    return res.scalar_one_or_none() is not None


async def mark_sent(session: AsyncSession, key: str, result: dict[str, Any], now: datetime) -> None:
    await session.execute(
        update(Outbox).where(Outbox.key == key).values(status="sent", result=result, sent_at=now)
    )


async def mark_failed(session: AsyncSession, key: str, error: str, *, retryable: bool) -> None:
    await session.execute(
        update(Outbox)
        .where(Outbox.key == key)
        .values(status="pending" if retryable else "failed", last_error=error[:2000])
    )


async def status_of(session: AsyncSession, key: str) -> str | None:
    return (
        await session.execute(select(Outbox.status).where(Outbox.key == key))
    ).scalar_one_or_none()


async def recover_in_flight(session: AsyncSession, now: datetime, lease: timedelta) -> int:
    """Rows stuck in 'sending' past the lease belonged to a worker that died mid-call."""
    res = await session.execute(
        update(Outbox)
        .where(Outbox.status == "sending", Outbox.sending_at < now - lease)
        .values(status="uncertain")
        .returning(Outbox.id)
    )
    return len(res.all())
