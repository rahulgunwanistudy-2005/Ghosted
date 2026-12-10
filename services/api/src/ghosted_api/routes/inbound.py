"""Signed inbound email. The transport is fixed by the path, never by a header, so only
the Lab path can assert inbox/spam placement."""

from __future__ import annotations

import time

import structlog
from fastapi import APIRouter, HTTPException, Request
from ghosted_engine.clock import utcnow
from ghosted_engine.inbox.signing import verify
from ghosted_engine.shop.inbound import ingest
from pydantic import BaseModel

from ghosted_api.deps import EngineDep, RunnerDep

router = APIRouter(prefix="/api/inbound", tags=["inbound"])
log = structlog.get_logger(__name__)
MAX_MESSAGE_BYTES = 10 * 1024 * 1024


class InboundOut(BaseModel):
    status: str


async def _receive(
    request: Request, engine: EngineDep, runner: RunnerDep, transport: str
) -> InboundOut:
    arrived = utcnow()
    body = await request.body()
    if len(body) > MAX_MESSAGE_BYTES:
        raise HTTPException(413, "message too large")
    try:
        ts = int(request.headers.get("X-Ghosted-Timestamp", "0"))
    except ValueError:
        ts = 0
    secret = engine.settings.inbound_hmac_secret.get_secret_value()
    if not verify(
        secret, ts, request.headers.get("X-Ghosted-Signature", ""), body, int(time.time())
    ):
        log.warning("inbound.bad_signature", transport=transport)
        raise HTTPException(401, "bad signature")
    result = await ingest(
        engine, body, transport, request.headers.get("X-Ghosted-Placement"), arrived
    )
    if runner:
        runner.poke()
    return InboundOut(status=result.status)


@router.post("/email")
async def inbound_email(request: Request, engine: EngineDep, runner: RunnerDep) -> InboundOut:
    return await _receive(request, engine, runner, "cloudflare")


@router.post("/lab")
async def inbound_lab(request: Request, engine: EngineDep, runner: RunnerDep) -> InboundOut:
    return await _receive(request, engine, runner, "lab")
