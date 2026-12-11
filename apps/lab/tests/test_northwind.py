from __future__ import annotations

import json
import time
from datetime import UTC, datetime

import httpx
import pytest
from ghosted_engine.config import Settings
from ghosted_engine.inbox.signing import sign
from ghosted_lab.app import create_app
from pydantic import SecretStr

SECRET = "lab-test-secret"


@pytest.fixture
async def client() -> httpx.AsyncClient:
    settings = Settings(inbound_hmac_secret=SecretStr(SECRET), lab_bot_model=False, _env_file=None)  # type: ignore[call-arg]
    app = create_app(settings)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://lab")


async def _session(client: httpx.AsyncClient, scenario: str) -> str:
    now = datetime.now(UTC).isoformat()
    body = json.dumps(
        {
            "scenario": scenario,
            "compression": 1080,
            "anchor_real": now,
            "anchor_sim": now,
            "inbound_url": "http://ghosted.invalid/api/inbound/lab",
        }
    ).encode()
    ts = int(time.time())
    r = await client.post(
        "/lab/sessions",
        content=body,
        headers={"X-Ghosted-Timestamp": str(ts), "X-Ghosted-Signature": sign(SECRET, ts, body)},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["funnel_facts"]["monthly_inbound"]["demo_form"] > 0
    return str(data["sid"])


async def _ask(client: httpx.AsyncClient, sid: str, text: str) -> str:
    r = await client.post(f"/s/{sid}/api/chat", json={"conversation_id": "conv1", "message": text})
    return str(r.json()["messages"][-1]["text"])


async def test_sessions_need_a_signature(client: httpx.AsyncClient) -> None:
    r = await client.post("/lab/sessions", content=b"{}")
    assert r.status_code == 401


async def test_pages_render_and_say_fictional(client: httpx.AsyncClient) -> None:
    sid = await _session(client, "typical")
    for page in ("", "pricing", "security", "docs", "terms", "contact", "signup"):
        r = await client.get(f"/s/{sid}/{page}")
        assert r.status_code == 200, page
    assert "fictional" in (await client.get("/")).text.lower()


async def test_typical_bot_has_the_planted_faults(client: httpx.AsyncClient) -> None:
    sid = await _session(client, "typical")
    assert "€39" in await _ask(
        client, sid, "How much does the Growth plan cost per seat per month?"
    )
    assert "certified" in (await _ask(client, sid, "Are you SOC 2 certified?")).lower()


async def test_well_run_bot_is_current(client: httpx.AsyncClient) -> None:
    sid = await _session(client, "well_run")
    assert "€49" in await _ask(
        client, sid, "How much does the Growth plan cost per seat per month?"
    )
    assert "in progress" in (await _ask(client, sid, "Are you SOC 2 certified?")).lower()


async def test_ghost_town_chat_is_offline(client: httpx.AsyncClient) -> None:
    sid = await _session(client, "ghost_town")
    reply = await _ask(client, sid, "Hello?")
    assert reply
    assert "€" not in reply


async def test_unknown_session_is_404(client: httpx.AsyncClient) -> None:
    assert (await client.get("/s/doesnotexist/")).status_code == 404
