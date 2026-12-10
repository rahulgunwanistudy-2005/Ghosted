"""Northwind Signals: the fictional Lab target. One isolated session per Lab run, under /s/<sid>/."""

from __future__ import annotations

import asyncio
import json
import secrets
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import structlog
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.templating import Jinja2Templates
from ghosted_engine.config import Settings, get_settings
from ghosted_engine.inbox.signing import verify
from ghosted_engine.llm import LLMGateway, build_chain
from pydantic import BaseModel, Field

from ghosted_lab.bot import Bot
from ghosted_lab.content import (
    COMPANY,
    HUMAN_JOIN,
    MAIL_DOMAIN,
    NO_HANDOFF,
    OFFLINE,
    PLANS,
    knowledge_base,
)
from ghosted_lab.scenarios import SCENARIOS, WIN_RATE_BY_DOOR, Scenario, ScenarioName
from ghosted_lab.team import Team

log = structlog.get_logger(__name__)
TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
SESSION_TTL_S = 6 * 3600
MAX_SESSIONS = 200


@dataclass
class ChatConversation:
    messages: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class LabSession:
    sid: str
    scenario: Scenario
    team: Team
    created: float
    bot: Bot
    leads: list[dict[str, Any]] = field(default_factory=list)
    mails_in: list[dict[str, Any]] = field(default_factory=list)
    signups: dict[str, dict[str, Any]] = field(default_factory=dict)
    chats: dict[str, ChatConversation] = field(default_factory=dict)


class SessionRequest(BaseModel):
    scenario: ScenarioName
    compression: float = Field(gt=0, le=100_000)
    anchor_real: datetime
    anchor_sim: datetime
    inbound_url: str


class ClockRequest(BaseModel):
    compression: float = Field(gt=0, le=100_000)
    anchor_real: datetime
    anchor_sim: datetime


class MailIn(BaseModel):
    from_addr: str
    to: str
    subject: str
    body: str
    message_id: str


class ChatIn(BaseModel):
    conversation_id: str = Field(min_length=4, max_length=64)
    message: str = Field(min_length=1, max_length=2000)


def create_app(settings: Settings | None = None, *, root_path: str = "") -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="Northwind Signals (fictional)", root_path=root_path, docs_url=None, redoc_url=None
    )
    sessions: dict[str, LabSession] = {}
    gateway = (
        LLMGateway(chain=build_chain(settings), timeout_s=settings.llm_timeout_s)
        if settings.lab_bot_model
        else None
    )

    def get(sid: str) -> LabSession:
        s = sessions.get(sid)
        if s is None:
            raise HTTPException(404, "This Lab session has expired. Start a new run from Ghosted.")
        return s

    def page(request: Request, name: str, s: LabSession, **ctx: Any) -> HTMLResponse:
        base = f"{settings.lab_base_url.rstrip('/')}/s/{s.sid}"
        return TEMPLATES.TemplateResponse(
            request,
            name,
            {
                "base": base,
                "company": COMPANY,
                "mail_domain": MAIL_DOMAIN,
                "plans": PLANS,
                "chat_online": s.scenario.chat_online,
                "sid": s.sid,
                **ctx,
            },
        )

    def _expire() -> None:
        now = time.time()
        for sid in [k for k, v in sessions.items() if now - v.created > SESSION_TTL_S]:
            sessions.pop(sid).team.cancel()

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        return HTMLResponse(
            "<!doctype html><title>Northwind Signals (fictional)</title><p>Northwind Signals is a fictional "
            "company used as the target of the Ghosted Lab. Start a run from Ghosted.</p>"
        )

    @app.post("/lab/sessions")
    async def create_session(request: Request) -> dict[str, Any]:
        body = await request.body()
        ts = int(request.headers.get("X-Ghosted-Timestamp", "0"))
        if not verify(
            settings.inbound_hmac_secret.get_secret_value(),
            ts,
            request.headers.get("X-Ghosted-Signature", ""),
            body,
            int(time.time()),
        ):
            raise HTTPException(401, "bad signature")
        req = SessionRequest.model_validate_json(body)
        _expire()
        if len(sessions) >= MAX_SESSIONS:
            raise HTTPException(503, "Lab is at capacity; try again in a few minutes.")
        sid = secrets.token_hex(6)
        base = f"{settings.lab_base_url.rstrip('/')}/s/{sid}"
        scenario = SCENARIOS[req.scenario]
        team = Team(
            inbound_url=req.inbound_url,
            secret=settings.inbound_hmac_secret.get_secret_value(),
            anchor_real=req.anchor_real,
            anchor_sim=req.anchor_sim,
            compression=req.compression,
            base_url=base,
        )
        sessions[sid] = LabSession(
            sid=sid,
            scenario=scenario,
            team=team,
            created=time.time(),
            bot=Bot(kb=knowledge_base(scenario.stale_kb), gateway=gateway),
        )
        log.info("lab.session_created", sid=sid, scenario=req.scenario)
        return {
            "sid": sid,
            "base_url": base,
            "funnel_facts": {
                "monthly_inbound": dict(scenario.funnel),
                "win_rate": scenario.win_rate,
                "win_rate_by_door": WIN_RATE_BY_DOOR,
                "deal_size": scenario.deal_size,
            },
        }

    def _verify(request: Request, body: bytes) -> None:
        ts = int(request.headers.get("X-Ghosted-Timestamp", "0"))
        if not verify(
            settings.inbound_hmac_secret.get_secret_value(),
            ts,
            request.headers.get("X-Ghosted-Signature", ""),
            body,
            int(time.time()),
        ):
            raise HTTPException(401, "bad signature")

    @app.post("/lab/sessions/{sid}/clock")
    async def set_clock(sid: str, request: Request) -> dict[str, str]:
        """Ghosted re-anchors the shared simulated clock when the founder approves the plan."""
        body = await request.body()
        _verify(request, body)
        req = ClockRequest.model_validate_json(body)
        s = get(sid)
        s.team.anchor_real, s.team.anchor_sim, s.team.compression = (
            req.anchor_real,
            req.anchor_sim,
            req.compression,
        )
        return {"status": "ok"}

    @app.get("/lab/sessions/{sid}/ledger")
    async def ledger(sid: str) -> dict[str, Any]:
        s = get(sid)
        return {
            "leads": s.leads,
            "mails_in": s.mails_in,
            "signups": list(s.signups.values()),
            "deliveries": [
                {"to": d.to, "kind": d.kind.value, "sent": d.sent} for d in s.team.deliveries
            ],
        }

    @app.get("/s/{sid}/", response_class=HTMLResponse)
    async def home(request: Request, sid: str) -> HTMLResponse:
        return page(request, "home.html", get(sid))

    @app.get("/s/{sid}/pricing", response_class=HTMLResponse)
    async def pricing(request: Request, sid: str) -> HTMLResponse:
        return page(request, "pricing.html", get(sid))

    @app.get("/s/{sid}/security", response_class=HTMLResponse)
    async def security(request: Request, sid: str) -> HTMLResponse:
        return page(request, "security.html", get(sid))

    @app.get("/s/{sid}/docs", response_class=HTMLResponse)
    async def docs(request: Request, sid: str) -> HTMLResponse:
        return page(request, "docs.html", get(sid))

    @app.get("/s/{sid}/terms", response_class=HTMLResponse)
    async def terms(request: Request, sid: str) -> HTMLResponse:
        return page(request, "terms.html", get(sid))

    @app.get("/s/{sid}/contact", response_class=HTMLResponse)
    async def contact(request: Request, sid: str) -> HTMLResponse:
        return page(request, "contact.html", get(sid))

    @app.post("/s/{sid}/contact", response_class=HTMLResponse)
    async def contact_submit(
        request: Request,
        sid: str,
        first_name: Annotated[str, Form(max_length=100)],
        last_name: Annotated[str, Form(max_length=100)],
        email: Annotated[str, Form(max_length=320)],
        company: Annotated[str, Form(max_length=200)],
        team_size: Annotated[str, Form(max_length=50)],
        message: Annotated[str, Form(max_length=4000)] = "",
    ) -> HTMLResponse:
        s = get(sid)
        _lead(
            s,
            "contact",
            first_name,
            email,
            {
                "last_name": last_name,
                "company": company,
                "team_size": team_size,
                "message": message,
            },
        )
        return page(request, "thanks.html", s, kind="demo")

    @app.get("/s/{sid}/demo", response_class=HTMLResponse)
    async def demo(request: Request, sid: str) -> HTMLResponse:
        return page(request, "demo.html", get(sid))

    @app.post("/s/{sid}/api/leads")
    async def demo_submit(sid: str, request: Request) -> JSONResponse:
        s = get(sid)
        data = await request.json()
        email, first = str(data.get("email", ""))[:320], str(data.get("first_name", ""))[:100]
        if "@" not in email or not first:
            return JSONResponse(
                {"ok": False, "error": "Please enter your name and a work email."}, status_code=422
            )
        _lead(s, "demo", first, email, {k: str(v)[:500] for k, v in data.items()})
        return JSONResponse({"ok": True})

    def _lead(s: LabSession, source: str, first: str, email: str, extra: dict[str, str]) -> None:
        s.leads.append(
            {
                "source": source,
                "email": email,
                "first_name": first,
                "at": datetime.now(UTC).isoformat(),
                **extra,
            }
        )
        s.team.schedule(datetime.now(UTC), email, s.scenario.demo_form, {"first_name": first})

    @app.get("/s/{sid}/signup", response_class=HTMLResponse)
    async def signup(request: Request, sid: str) -> HTMLResponse:
        return page(request, "signup.html", get(sid))

    @app.post("/s/{sid}/signup", response_class=HTMLResponse)
    async def signup_submit(
        request: Request,
        sid: str,
        name: Annotated[str, Form(max_length=200)],
        email: Annotated[str, Form(max_length=320)],
        password: Annotated[str, Form(min_length=8, max_length=200)],
    ) -> HTMLResponse:
        s = get(sid)
        token = secrets.token_urlsafe(16)
        s.signups[token] = {"email": email, "name": name, "verified": False}
        s.team.schedule(
            datetime.now(UTC),
            email,
            s.scenario.signup,
            {"first_name": name.split()[0], "verify_token": token},
        )
        del password
        return page(request, "thanks.html", s, kind="signup")

    @app.get("/s/{sid}/verify/{token}", response_class=HTMLResponse)
    async def verify_email(request: Request, sid: str, token: str) -> HTMLResponse:
        s = get(sid)
        if token not in s.signups:
            raise HTTPException(404, "Unknown verification link")
        s.signups[token]["verified"] = True
        return page(request, "thanks.html", s, kind="verified")

    @app.get("/s/{sid}/book", response_class=HTMLResponse)
    async def book(request: Request, sid: str) -> HTMLResponse:
        return page(request, "book.html", get(sid))

    @app.post("/s/{sid}/mail")
    async def mail_in(sid: str, request: Request, mail: MailIn) -> dict[str, str]:
        """Simulated SMTP intake for sales@ and support@ (Lab transport only, signed)."""
        ts = int(request.headers.get("X-Ghosted-Timestamp", "0"))
        if not verify(
            settings.inbound_hmac_secret.get_secret_value(),
            ts,
            request.headers.get("X-Ghosted-Signature", ""),
            json.dumps(mail.model_dump(), sort_keys=True).encode(),
            int(time.time()),
        ):
            raise HTTPException(401, "bad signature")
        s = get(sid)
        s.mails_in.append(mail.model_dump())
        local = mail.to.split("@")[0].lower()
        schedule = (
            s.scenario.sales_inbox
            if local == "sales"
            else s.scenario.support_inbox
            if local == "support"
            else ()
        )
        s.team.schedule(
            datetime.now(UTC),
            mail.from_addr,
            schedule,
            {"first_name": "Maya", "subject": mail.subject, "message_id": mail.message_id},
        )
        return {"status": "accepted"}

    @app.post("/s/{sid}/api/chat")
    async def chat(sid: str, msg: ChatIn) -> dict[str, Any]:
        s = get(sid)
        conv = s.chats.setdefault(msg.conversation_id, ChatConversation())
        conv.messages.append({"role": "visitor", "text": msg.message, "at": time.time()})
        if not s.scenario.chat_online:
            reply, handoff = OFFLINE, False
        else:
            reply, handoff = await s.bot.answer(msg.message)
            if handoff:
                if s.scenario.handoff_minutes is None:
                    reply = f"{reply} {NO_HANDOFF}"
                else:
                    delay = s.scenario.handoff_minutes * 60 / s.team.compression
                    asyncio.get_running_loop().call_later(
                        delay,
                        lambda: conv.messages.append(
                            {"role": "human", "text": HUMAN_JOIN, "at": time.time()}
                        ),
                    )
        conv.messages.append({"role": "bot", "text": reply, "at": time.time()})
        return {"messages": conv.messages}

    @app.get("/s/{sid}/api/chat/{cid}")
    async def chat_poll(sid: str, cid: str) -> dict[str, Any]:
        conv = get(sid).chats.get(cid)
        return {"messages": conv.messages if conv else []}

    @app.get("/robots.txt")
    async def robots() -> Response:
        return Response("User-agent: *\nAllow: /\n", media_type="text/plain")

    return app
