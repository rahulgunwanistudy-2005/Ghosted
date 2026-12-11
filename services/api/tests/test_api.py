from __future__ import annotations

import time
import uuid

import httpx
import pytest
from fastapi import FastAPI
from ghosted_engine.inbox.signing import sign
from ghosted_engine.shop.context import Engine
from ghosted_engine.store.models import Job, Shop, TruthClaim
from sqlalchemy import select

pytestmark = pytest.mark.db
SECRET = "test-hmac-secret"


async def _lab_shop(app: FastAPI, *, ready: bool = True) -> uuid.UUID:
    engine: Engine = app.state.engine
    async with engine.sm() as s, s.begin():
        shop = Shop(
            domain="northwind-signals.example",
            mode="lab",
            prepare_status={"stage": "ready" if ready else "reading"},
            plan={
                "domain": "northwind-signals.example",
                "doors": ["demo_form", "sales_inbox"],
                "persona": {
                    "first_name": "Maya",
                    "last_name": "O",
                    "company": "F",
                    "company_domain": "f.example",
                    "title": "t",
                    "team_size": "12",
                    "message": "hi",
                },
                "questions": [],
                "windows": ["weekday_morning"],
                "sales_email": "sales@northwind-signals.example",
                "demo_url": "http://localhost:8100/s/x/contact",
            },
        )
        s.add(shop)
        await s.flush()
        s.add(
            TruthClaim(
                shop_id=shop.id,
                text="Growth plan costs €49 per seat per month.",
                original_text="Growth plan costs €49 per seat per month.",
                quote="Growth: €49 per seat per month.",
                url="u",
                topic="pricing",
            )
        )
        return shop.id


async def test_health(client: httpx.AsyncClient) -> None:
    assert (await client.get("/healthz")).json() == {"status": "ok"}


async def test_inbound_rejects_unsigned_and_accepts_signed(client: httpx.AsyncClient) -> None:
    body = b"From: a@b.example\r\nTo: nobody@else.example\r\nSubject: hi\r\n\r\nhello"
    r = await client.post("/api/inbound/email", content=body)
    assert r.status_code == 401
    ts = int(time.time())
    r = await client.post(
        "/api/inbound/email",
        content=body,
        headers={"X-Ghosted-Timestamp": str(ts), "X-Ghosted-Signature": sign(SECRET, ts, body)},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "uncorrelated"


async def test_public_check_rejects_non_domains(client: httpx.AsyncClient) -> None:
    r = await client.post("/api/public-check", json={"domain": "not a domain"})
    assert r.status_code == 422


async def test_truth_sheet_gate_then_approval(app: FastAPI, client: httpx.AsyncClient) -> None:
    shop_id = await _lab_shop(app)
    claims = (await client.get(f"/api/shops/{shop_id}/claims")).json()
    assert [c["status"] for c in claims] == ["proposed"]

    r = await client.post(f"/api/shops/{shop_id}/approve", json={"understood": True})
    assert r.status_code == 409
    assert "need your decision" in r.json()["detail"]

    r = await client.patch(
        f"/api/shops/{shop_id}/claims/{claims[0]['id']}",
        json={"status": "confirmed", "text": "Growth plan costs EUR 49 per seat per month."},
    )
    assert r.json()["edited"] is True

    r = await client.post(
        f"/api/shops/{shop_id}/approve", json={"understood": True, "doors": ["sales_inbox"]}
    )
    assert r.status_code == 200
    shop = (await client.get(f"/api/shops/{shop_id}")).json()
    assert shop["state"] == "approved"
    assert shop["plan"]["doors"] == ["sales_inbox"]

    engine: Engine = app.state.engine
    async with engine.sm() as s:
        job = (await s.execute(select(Job).where(Job.key == f"start:{shop_id}"))).scalar_one()
    assert job.kind == "shop.start"

    r = await client.patch(
        f"/api/shops/{shop_id}/claims/{claims[0]['id']}", json={"status": "rejected"}
    )
    assert r.status_code == 409


async def test_approval_waits_for_preparation(app: FastAPI, client: httpx.AsyncClient) -> None:
    shop_id = await _lab_shop(app, ready=False)
    r = await client.post(f"/api/shops/{shop_id}/approve", json={"understood": True})
    assert r.status_code == 409


async def test_challenge_needs_a_report(app: FastAPI, client: httpx.AsyncClient) -> None:
    shop_id = await _lab_shop(app)
    r = await client.post(
        f"/api/shops/{shop_id}/verdicts/{uuid.uuid4()}/challenge",
        json={"reason": "that was our CTO", "decision": "upheld"},
    )
    assert r.status_code == 409


async def test_real_shops_need_sign_in(client: httpx.AsyncClient) -> None:
    assert (
        await client.post("/api/real/shops", json={"domain_id": str(uuid.uuid4())})
    ).status_code == 401
    assert (await client.get("/api/domains")).status_code == 401


async def test_magic_link_dev_flow_sets_session(client: httpx.AsyncClient) -> None:
    r = await client.post("/api/auth/magic", json={"email": "founder@acme.example"})
    link = r.json()["dev_link"]
    token = link.split("token=")[1]
    r = await client.get(f"/api/auth/callback?token={token}")
    assert r.status_code == 303
    assert "ghosted_session" in r.headers["set-cookie"]
    client.cookies.set("ghosted_session", r.cookies["ghosted_session"])
    assert (await client.get("/api/auth/me")).json()["email"] == "founder@acme.example"
    again = await client.get(f"/api/auth/callback?token={token}")
    assert "error=expired" in again.headers["location"]


async def test_trust_reports_free_chain_and_no_paid_calls(client: httpx.AsyncClient) -> None:
    t = (await client.get("/api/trust")).json()
    assert t["paid_calls"] == 0
    assert all(not p["trains_on_inputs"] for p in t["chain"] if p["name"] == "ollama")


async def _sign_in(client: httpx.AsyncClient, email: str) -> None:
    link = (await client.post("/api/auth/magic", json={"email": email})).json()["dev_link"]
    r = await client.get(f"/api/auth/callback?token={link.split('token=')[1]}")
    client.cookies.set("ghosted_session", r.cookies["ghosted_session"])


async def test_signed_in_domain_flow_needs_proof_and_notice(client: httpx.AsyncClient) -> None:
    await _sign_in(client, "owner@acme.example")
    d = (await client.post("/api/domains", json={"domain": "https://www.Acme.example/"})).json()
    assert d["domain"] == "acme.example"
    assert d["status"] == "pending"
    assert d["txt_record"].endswith(d["verification_token"])
    r = await client.post("/api/real/shops", json={"domain_id": d["id"]})
    assert r.status_code == 409
    assert "Verify" in r.json()["detail"]
    assert [x["domain"] for x in (await client.get("/api/domains")).json()] == ["acme.example"]


async def test_other_orgs_cannot_see_a_domain(client: httpx.AsyncClient) -> None:
    await _sign_in(client, "a@one.example")
    d = (await client.post("/api/domains", json={"domain": "one.example"})).json()
    await _sign_in(client, "b@two.example")
    r = await client.post(
        f"/api/domains/{d['id']}/team-notice", json={"version": "1", "confirmed": True}
    )
    assert r.status_code == 404


async def test_public_check_caches_per_domain(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC, datetime

    from ghosted_engine.domain import PublicCheckResult
    from ghosted_engine.publiccheck import PublicChecker

    calls: list[str] = []

    async def fake_run(self: PublicChecker, domain: str) -> PublicCheckResult:
        calls.append(domain)
        return PublicCheckResult(
            domain=domain,
            checked_at=datetime.now(UTC),
            dns=[],
            doors=[],
            friction=[],
            pages_fetched=[],
            coverage_gaps=[],
        )

    monkeypatch.setattr(PublicChecker, "run", fake_run)
    first = (await client.post("/api/public-check", json={"domain": "cache.example"})).json()
    second = (await client.post("/api/public-check", json={"domain": "CACHE.example"})).json()
    assert calls == ["cache.example"]
    assert (first["cached"], second["cached"]) == (False, True)
