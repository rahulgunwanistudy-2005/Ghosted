from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from ghosted_engine.store import outbox, queue
from ghosted_engine.store.models import Job, Outbox
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

pytestmark = pytest.mark.db
NOW = datetime(2026, 12, 14, 9, tzinfo=UTC)


@pytest.fixture
async def clean(sm: async_sessionmaker[AsyncSession]) -> async_sessionmaker[AsyncSession]:
    async with sm() as s, s.begin():
        await s.execute(delete(Job))
        await s.execute(delete(Outbox))
    return sm


async def test_enqueue_is_idempotent_by_key(clean: async_sessionmaker[AsyncSession]) -> None:
    async with clean() as s, s.begin():
        assert await queue.enqueue(s, "k", "same", {}, NOW)
        assert not await queue.enqueue(s, "k", "same", {"x": 1}, NOW)


async def test_two_workers_never_claim_the_same_job(
    clean: async_sessionmaker[AsyncSession],
) -> None:
    async with clean() as s, s.begin():
        for i in range(3):
            await queue.enqueue(s, "k", f"j{i}", {}, NOW)
    async with clean() as a, a.begin():
        first = await queue.claim(a, "w1", NOW, limit=2)
        async with clean() as b, b.begin():
            second = await queue.claim(b, "w2", NOW, limit=5)
    assert len(first) == 2
    assert len(second) == 1
    assert {j.key for j in first}.isdisjoint({j.key for j in second})


async def test_future_jobs_wait_and_expired_leases_are_reclaimed(
    clean: async_sessionmaker[AsyncSession],
) -> None:
    async with clean() as s, s.begin():
        await queue.enqueue(s, "k", "later", {}, NOW + timedelta(hours=1))
        await queue.enqueue(s, "k", "now", {}, NOW)
    async with clean() as s, s.begin():
        [job] = await queue.claim(s, "w1", NOW)
    assert job.key == "now"
    async with clean() as s, s.begin():
        assert await queue.claim(s, "w2", NOW + timedelta(minutes=1)) == []
    async with clean() as s, s.begin():
        [again] = await queue.claim(s, "w2", NOW + queue.LEASE + timedelta(seconds=1))
    assert again.key == "now"
    assert again.attempts == 2


async def test_failures_back_off_then_die(clean: async_sessionmaker[AsyncSession]) -> None:
    async with clean() as s, s.begin():
        await queue.enqueue(s, "k", "flaky", {}, NOW, max_attempts=2)
    async with clean() as s, s.begin():
        [job] = await queue.claim(s, "w", NOW)
        assert await queue.fail(s, job, "boom", NOW) == "queued"
    async with clean() as s, s.begin():
        [job] = await queue.claim(s, "w", NOW + timedelta(seconds=5))
        assert await queue.fail(s, job, "boom", NOW) == "dead"
        row = (await s.execute(select(Job).where(Job.key == "flaky"))).scalar_one()
    assert row.status == "dead"
    assert row.last_error == "boom"


async def test_outbox_sends_once_and_crashed_sends_become_uncertain(
    clean: async_sessionmaker[AsyncSession],
) -> None:
    key = f"knock:{uuid.uuid4()}"
    async with clean() as s, s.begin():
        await outbox.stage(s, key, "knock.demo_form", None, {})
        await outbox.stage(s, key, "knock.demo_form", None, {"dup": True})
        assert await outbox.mark_sending(s, key, NOW)
        assert not await outbox.mark_sending(s, key, NOW)
    async with clean() as s, s.begin():
        assert (
            await outbox.recover_in_flight(s, NOW + timedelta(minutes=1), timedelta(minutes=10))
            == 0
        )
        assert (
            await outbox.recover_in_flight(s, NOW + timedelta(minutes=11), timedelta(minutes=10))
            == 1
        )
        assert await outbox.status_of(s, key) == "uncertain"
        assert not await outbox.mark_sending(s, key, NOW)


async def test_raw_mime_past_retention_is_purged(clean: async_sessionmaker[AsyncSession]) -> None:
    from ghosted_engine.shop.context import Engine
    from ghosted_engine.shop.jobs import purge_raw_mime
    from ghosted_engine.store.models import MessageRow, RawMime, Shop

    async with clean() as s, s.begin():
        shop = Shop(domain="purge.example", mode="lab")
        s.add(shop)
        await s.flush()
        msgs = []
        for i in range(2):
            m = MessageRow(
                shop_id=shop.id,
                direction="in",
                transport="lab",
                message_id=f"<p{i}@x.example>",
                from_addr="a@x.example",
                to_addr="b@y.example",
                subject=f"s{i}",
                body_text="",
                kind="human",
                received_at_sim=NOW,
                received_at_real=NOW,
            )
            s.add(m)
            msgs.append(m)
        await s.flush()
        s.add(
            RawMime(
                message_id=msgs[0].id, ciphertext=b"x", expires_at=datetime(2020, 1, 1, tzinfo=UTC)
            )
        )
        s.add(
            RawMime(
                message_id=msgs[1].id, ciphertext=b"y", expires_at=datetime(2099, 1, 1, tzinfo=UTC)
            )
        )
    engine = Engine(settings=None, sm=clean, gateway=None)  # type: ignore[arg-type]
    await purge_raw_mime(engine, {})
    async with clean() as s:
        left = (await s.execute(select(RawMime.ciphertext))).scalars().all()
    assert left == [b"y"]
