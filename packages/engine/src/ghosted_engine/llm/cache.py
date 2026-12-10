"""Content-hash cache and call recorder interfaces, plus in-memory implementations."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

_WS = re.compile(r"\s+")


def normalise(text: str) -> str:
    return _WS.sub(" ", text).strip()


def cache_key(task: str, model: str, system: str, user: str, schema_name: str) -> str:
    payload = json.dumps(
        [task, model, normalise(system), normalise(user), schema_name], ensure_ascii=False
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class LLMCallRecord:
    task: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    cache_hit: bool
    ok: bool
    error: str | None
    shop_id: str | None
    run_kind: str
    created_at: datetime


class CacheStore(Protocol):
    async def get(self, key: str) -> str | None: ...

    async def put(self, key: str, value: str) -> None: ...


class CallRecorder(Protocol):
    async def record(self, call: LLMCallRecord) -> None: ...


@dataclass
class MemoryCache:
    data: dict[str, str] = field(default_factory=dict)

    async def get(self, key: str) -> str | None:
        return self.data.get(key)

    async def put(self, key: str, value: str) -> None:
        self.data[key] = value


@dataclass
class MemoryRecorder:
    calls: list[LLMCallRecord] = field(default_factory=list)

    async def record(self, call: LLMCallRecord) -> None:
        self.calls.append(call)
