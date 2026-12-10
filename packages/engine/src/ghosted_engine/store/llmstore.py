"""Postgres-backed LLM cache and call recorder."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ghosted_engine.llm.cache import LLMCallRecord
from ghosted_engine.store.models import LLMCacheRow, LLMCall


@dataclass
class DbCache:
    sm: async_sessionmaker[AsyncSession]

    async def get(self, key: str) -> str | None:
        async with self.sm() as s:
            return (
                await s.execute(select(LLMCacheRow.value).where(LLMCacheRow.key == key))
            ).scalar_one_or_none()

    async def put(self, key: str, value: str) -> None:
        async with self.sm() as s, s.begin():
            await s.execute(
                insert(LLMCacheRow)
                .values(key=key, value=value)
                .on_conflict_do_update(index_elements=["key"], set_={"value": value})
            )


@dataclass
class DbRecorder:
    sm: async_sessionmaker[AsyncSession]

    async def record(self, call: LLMCallRecord) -> None:
        async with self.sm() as s, s.begin():
            s.add(
                LLMCall(
                    task=call.task,
                    provider=call.provider,
                    model=call.model,
                    prompt_tokens=call.prompt_tokens,
                    completion_tokens=call.completion_tokens,
                    latency_ms=call.latency_ms,
                    cache_hit=call.cache_hit,
                    ok=call.ok,
                    error=call.error,
                    shop_id=call.shop_id,
                    run_kind=call.run_kind,
                    created_at=call.created_at,
                )
            )
