"""Northwind's simulated team. It writes real RFC 5322 messages and delivers them to Ghosted
over the signed inbound webhook ("simulated transport", labelled as such in the UI)."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid

import httpx
import structlog
from ghosted_engine.inbox.signing import sign

from ghosted_lab.content import COMPANY, MAIL_DOMAIN, MISCONFIGURED_MAIL_DOMAIN
from ghosted_lab.scenarios import MailKind, ScheduledMail

log = structlog.get_logger(__name__)
DELIVERY_ATTEMPTS = 4


@dataclass
class Delivery:
    to: str
    kind: MailKind
    spam: bool
    sim_at: datetime
    sent: bool = False


@dataclass
class Team:
    inbound_url: str
    secret: str
    anchor_real: datetime
    anchor_sim: datetime
    compression: float
    base_url: str
    deliveries: list[Delivery] = field(default_factory=list)
    _tasks: set[asyncio.Task[None]] = field(default_factory=set)

    def sim_now(self, real: datetime) -> datetime:
        return self.anchor_sim + (real - self.anchor_real) * self.compression

    def schedule(
        self, now_real: datetime, to: str, mails: tuple[ScheduledMail, ...], context: dict[str, str]
    ) -> None:
        for m in mails:
            delay = m.after_minutes * 60 / self.compression
            d = Delivery(
                to=to,
                kind=m.kind,
                spam=m.spam,
                sim_at=self.sim_now(now_real) + timedelta(minutes=m.after_minutes),
            )
            self.deliveries.append(d)
            task = asyncio.create_task(self._send_later(delay, d, context))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def _send_later(self, delay_s: float, d: Delivery, context: dict[str, str]) -> None:
        await asyncio.sleep(delay_s)
        msg = build_message(d.kind, d.to, d.sim_at, self.base_url, context, spam=d.spam)
        for attempt in range(DELIVERY_ATTEMPTS):
            try:
                await deliver(self.inbound_url, self.secret, msg, d.spam)
                d.sent = True
                return
            except httpx.HTTPError as exc:
                log.warning("lab.delivery_failed", kind=d.kind, attempt=attempt + 1, error=str(exc))
                await asyncio.sleep(2**attempt)

    def cancel(self) -> None:
        for t in list(self._tasks):
            t.cancel()


async def deliver(inbound_url: str, secret: str, msg: EmailMessage, spam: bool) -> None:
    body = msg.as_bytes()
    ts = int(time.time())
    headers = {
        "Content-Type": "message/rfc822",
        "X-Ghosted-Timestamp": str(ts),
        "X-Ghosted-Signature": sign(secret, ts, body),
        "X-Ghosted-Transport": "lab",
        "X-Ghosted-Placement": "spam" if spam else "inbox",
    }
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(inbound_url, content=body, headers=headers)
        resp.raise_for_status()


def _base(sender: str, to: str, subject: str, sim_at: datetime, auth: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = format_datetime(sim_at)
    msg["Message-ID"] = make_msgid(domain=MAIL_DOMAIN)
    msg["Authentication-Results"] = f"lab.ghosted.invalid; {auth}"
    msg["X-Ghosted-Transport"] = "lab"
    return msg


AUTH_OK = f"spf=pass smtp.mailfrom={MAIL_DOMAIN}; dkim=pass header.d={MAIL_DOMAIN}; dmarc=pass header.from={MAIL_DOMAIN}"
AUTH_MISALIGNED = f"spf=pass smtp.mailfrom={MISCONFIGURED_MAIL_DOMAIN}; dkim=none; dmarc=fail header.from={MAIL_DOMAIN}"


def build_message(
    kind: MailKind,
    to: str,
    sim_at: datetime,
    base_url: str,
    ctx: dict[str, str],
    *,
    spam: bool = False,
) -> EmailMessage:
    first = ctx.get("first_name", "there")
    book = f"{base_url}/book"
    if kind is MailKind.AUTO_ACK:
        msg = _base(
            f"{COMPANY} <no-reply@{MAIL_DOMAIN}>",
            to,
            f"Thanks for your interest in {COMPANY}",
            sim_at,
            AUTH_OK,
        )
        msg["Auto-Submitted"] = "auto-generated"
        msg.set_content(
            f"Hi {first},\n\nThis is an automated message to confirm we received your request. "
            "A member of our team will get back to you soon.\n\nThe Northwind Signals team"
        )
    elif kind is MailKind.HUMAN_DEMO:
        msg = _base(
            f"Tom Reyes <tom@{MAIL_DOMAIN}>", to, "Re: your Northwind demo request", sim_at, AUTH_OK
        )
        msg.set_content(
            f"Hi {first},\n\nThanks for reaching out. Yes, SAML SSO is included on the Growth plan. "
            f"Happy to show you how teams like yours use Northwind. Pick any slot that suits you: {book}\n\n"
            "Best,\nTom Reyes\nAccount Executive, Northwind Signals"
        )
    elif kind is MailKind.HUMAN_SALES:
        msg = _base(
            f"Ana Duarte <ana@{MAIL_DOMAIN}>",
            to,
            "Re: " + ctx.get("subject", "Question about Northwind"),
            sim_at,
            AUTH_OK,
        )
        if ctx.get("message_id"):
            msg["In-Reply-To"] = ctx["message_id"]
            msg["References"] = ctx["message_id"]
        msg.set_content(
            f"Hi {first},\n\nGood question. SAML SSO is included on Growth, which is €49 per seat per month. "
            f"If it helps, I can walk your team through it: {book}\n\nCheers,\nAna Duarte\nSales, Northwind Signals"
        )
    elif kind is MailKind.TICKET_ACK:
        msg = _base(
            f"Northwind Support <support@{MAIL_DOMAIN}>",
            to,
            "[#4821] We received your request",
            sim_at,
            AUTH_OK,
        )
        msg["Auto-Submitted"] = "auto-replied"
        msg.set_content(
            "Your ticket number is 4821. This is an automated response; our team will reply as soon as possible."
        )
    elif kind is MailKind.HUMAN_SUPPORT:
        msg = _base(
            f"Lena Park <lena@{MAIL_DOMAIN}>",
            to,
            "Re: [#4821] " + ctx.get("subject", "Your question"),
            sim_at,
            AUTH_OK,
        )
        if ctx.get("message_id"):
            msg["In-Reply-To"] = ctx["message_id"]
        msg.set_content(
            f"Hi {first},\n\nYou can export everything from Settings > Data > Export as CSV, at any time and on any plan. "
            "I've marked this ticket resolved; just reply if anything is unclear.\n\nBest,\nLena Park\nSupport, Northwind Signals"
        )
    elif kind is MailKind.MARKETING:
        msg = _base(
            f"Northwind Signals <news@{MAIL_DOMAIN}>",
            to,
            "5 ways revenue teams use buying signals",
            sim_at,
            AUTH_OK,
        )
        msg.set_content(
            "Join our webinar next Thursday and grab the case study on how revenue teams cut response time. "
            "Limited seats."
        )
    elif kind is MailKind.HUMAN_FOLLOW_UP:
        msg = _base(
            f"Tom Reyes <tom@{MAIL_DOMAIN}>", to, "Following up on your demo", sim_at, AUTH_OK
        )
        msg.set_content(
            f"Hi {first},\n\nJust checking whether you found a time that works: {book}\n\nBest,\nTom Reyes\nNorthwind Signals"
        )
    elif kind is MailKind.VERIFY:
        sender_domain = MISCONFIGURED_MAIL_DOMAIN if spam else MAIL_DOMAIN
        msg = _base(
            f"Northwind <no-reply@{sender_domain}>",
            to,
            "Verify your email address",
            sim_at,
            AUTH_MISALIGNED if spam else AUTH_OK,
        )
        msg.replace_header("From", f"Northwind <no-reply@{MAIL_DOMAIN}>")
        msg["Return-Path"] = f"<bounce@{sender_domain}>"
        msg["Auto-Submitted"] = "auto-generated"
        msg.set_content(
            f"Welcome to Northwind. Confirm your email address to start your trial: {base_url}/verify/{ctx.get('verify_token', '')}"
        )
    else:
        msg = _base(
            f"Mail Delivery System <MAILER-DAEMON@{MAIL_DOMAIN}>",
            to,
            "Undelivered Mail Returned to Sender",
            sim_at,
            AUTH_OK,
        )
        msg.set_content(
            f"This is the mail system at host mx.{MAIL_DOMAIN}.\n\nYour message could not be delivered to "
            f"sales@{MAIL_DOMAIN}: mailbox unavailable (550 5.1.1 user unknown)."
        )
    return msg
