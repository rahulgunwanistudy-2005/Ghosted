"""Lab shops against Northwind Signals, the fictional target. No sign-in needed."""

from __future__ import annotations

import json
import time

import httpx
from fastapi import APIRouter, HTTPException
from ghosted_engine.clock import utcnow
from ghosted_engine.inbox.signing import sign
from ghosted_engine.shop.events import audit, emit
from ghosted_engine.shop.jobs import lab_sim_anchor
from ghosted_engine.store import queue
from ghosted_engine.store.models import Shop

from ghosted_api.deps import MaybeUserDep, RunnerDep, SessionDep, SettingsDep, actor
from ghosted_api.schemas import LabShopIn, ShopCreated

router = APIRouter(prefix="/api/lab", tags=["lab"])
LAB_DOMAIN = "northwind-signals.example"


@router.post("/shops")
async def create_lab_shop(
    body: LabShopIn,
    session: SessionDep,
    settings: SettingsDep,
    user: MaybeUserDep,
    runner: RunnerDep,
) -> ShopCreated:
    now = utcnow()
    payload = json.dumps(
        {
            "scenario": body.scenario,
            "compression": settings.lab_compression,
            "anchor_real": now.isoformat(),
            "anchor_sim": lab_sim_anchor(now).isoformat(),
            "inbound_url": f"{(settings.lab_inbound_base_url or settings.public_base_url).rstrip('/')}/api/inbound/lab",
        }
    ).encode()
    ts = int(time.time())
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                f"{settings.lab_base_url.rstrip('/')}/lab/sessions",
                content=payload,
                headers={
                    "Content-Type": "application/json",
                    "X-Ghosted-Timestamp": str(ts),
                    "X-Ghosted-Signature": sign(
                        settings.inbound_hmac_secret.get_secret_value(), ts, payload
                    ),
                },
            )
            resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Northwind (the Lab target) is not reachable right now.") from exc
    lab = resp.json()
    async with session.begin():
        shop = Shop(
            org_id=user.org_id if user else None,
            domain=LAB_DOMAIN,
            mode="lab",
            scenario=body.scenario,
            lab_session=lab["sid"],
            lab_base_url=lab["base_url"],
            clock_mode="compressed",
            compression=settings.lab_compression,
            funnel_facts={
                **lab["funnel_facts"],
                "source": "Northwind's fictional founder estimates",
            },
            created_by=actor(user),
            prepare_status={"stage": "queued"},
        )
        session.add(shop)
        await session.flush()
        emit(session, shop.id, "shop.created", now, mode="lab", scenario=body.scenario)
        audit(
            session,
            actor=actor(user),
            action="shop.create",
            subject_type="shop",
            subject_id=str(shop.id),
            shop_id=shop.id,
            mode="lab",
            scenario=body.scenario,
        )
        await queue.enqueue(
            session, "shop.prepare", f"prepare:{shop.id}", {"shop_id": str(shop.id)}, now
        )
    if runner:
        runner.poke()
    return ShopCreated(id=shop.id)
