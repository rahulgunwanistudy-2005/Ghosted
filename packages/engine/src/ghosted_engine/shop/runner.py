"""The job loop. One process may run it embedded in the API (ADR 0003) or as its own worker."""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import os
import socket
from datetime import timedelta

import structlog
from sqlalchemy.ext.asyncio import AsyncEngine

from ghosted_engine.clock import utcnow
from ghosted_engine.config import Settings
from ghosted_engine.errors import GuardrailViolation
from ghosted_engine.llm.gateway import LLMGateway
from ghosted_engine.llm.providers import build_chain
from ghosted_engine.shop.context import Engine
from ghosted_engine.shop.jobs import HANDLERS, stop_for_guardrail
from ghosted_engine.store import outbox, queue
from ghosted_engine.store.db import make_engine, make_sessionmaker
from ghosted_engine.store.llmstore import DbCache, DbRecorder

log = structlog.get_logger(__name__)
OUTBOX_LEASE = timedelta(minutes=10)
IDLE_POLL_S = 1.0


def build_engine(settings: Settings) -> tuple[Engine, AsyncEngine]:
    db = make_engine(settings.database_url)
    sm = make_sessionmaker(db)
    gateway = LLMGateway(
        chain=build_chain(settings),
        cache=DbCache(sm),
        recorder=DbRecorder(sm),
        timeout_s=settings.llm_timeout_s,
    )
    return Engine(settings=settings, sm=sm, gateway=gateway), db


class Runner:
    def __init__(self, engine: Engine, *, concurrency: int = 4) -> None:
        self.engine = engine
        self.worker_id = f"{socket.gethostname()}:{os.getpid()}"
        self.slots = asyncio.Semaphore(concurrency)
        self.concurrency = concurrency
        self.stopping = asyncio.Event()
        self.wake = asyncio.Event()
        self._tasks: set[asyncio.Task[None]] = set()

    def poke(self) -> None:
        """Called after enqueueing so a due job starts without waiting for the poll."""
        self.wake.set()

    async def run(self) -> None:
        async with self.engine.sm() as session, session.begin():
            n = await outbox.recover_in_flight(session, utcnow(), OUTBOX_LEASE)
        if n:
            log.warning("outbox.recovered_uncertain", count=n)
        async with self.engine.sm() as session, session.begin():
            today = utcnow().date().isoformat()
            await queue.enqueue(
                session, "maintenance.purge_mime", f"purge_mime:{today}", {}, utcnow()
            )
        log.info("runner.started", worker=self.worker_id, concurrency=self.concurrency)
        while not self.stopping.is_set():
            free = self.concurrency - len(self._tasks)
            claimed = []
            if free > 0:
                async with self.engine.sm() as session, session.begin():
                    claimed = await queue.claim(session, self.worker_id, utcnow(), limit=free)
            for job in claimed:
                task = asyncio.create_task(self._execute(job))
                self._tasks.add(task)
                task.add_done_callback(self._tasks.discard)
            if not claimed:
                self.wake.clear()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self.wake.wait(), timeout=IDLE_POLL_S)
        if self._tasks:
            await asyncio.wait(self._tasks, timeout=30)

    async def stop(self) -> None:
        self.stopping.set()
        self.wake.set()

    async def _execute(self, job: queue.ClaimedJob) -> None:
        handler = HANDLERS.get(job.kind)
        bound = log.bind(job=job.id, kind=job.kind, key=job.key, attempt=job.attempts)
        async with self.slots:
            if handler is None:
                async with self.engine.sm() as session, session.begin():
                    await queue.fail(
                        session,
                        dataclasses.replace(job, attempts=job.max_attempts),
                        f"no handler for {job.kind}",
                        utcnow(),
                    )
                return
            try:
                await handler(self.engine, job.payload)
            except GuardrailViolation as exc:
                bound.warning("job.guardrail_stop", error=str(exc))
                await stop_for_guardrail(self.engine, job.payload, str(exc))
                async with self.engine.sm() as session, session.begin():
                    await queue.fail(
                        session,
                        dataclasses.replace(job, attempts=job.max_attempts),
                        f"guardrail: {exc}",
                        utcnow(),
                    )
                return
            except Exception as exc:
                bound.exception("job.failed")
                async with self.engine.sm() as session, session.begin():
                    status = await queue.fail(
                        session, job, f"{type(exc).__name__}: {exc}", utcnow()
                    )
                bound.info("job.rescheduled", status=status)
                return
            async with self.engine.sm() as session, session.begin():
                await queue.complete(session, job.id, utcnow())
            bound.info("job.done")
