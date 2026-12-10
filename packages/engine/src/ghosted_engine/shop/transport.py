"""Outbound mail for the persona: Lab (simulated, signed HTTP to Northwind) or Resend (real)."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from email.utils import make_msgid
from typing import Protocol

import httpx

from ghosted_engine.errors import ExternalCallError
from ghosted_engine.inbox.signing import sign


@dataclass(frozen=True)
class OutboundMail:
    from_addr: str
    from_name: str
    to: str
    subject: str
    body: str
    in_reply_to: str | None = None


class MailTransport(Protocol):
    name: str

    async def send(self, mail: OutboundMail) -> str: ...


@dataclass
class LabMailTransport:
    session_base_url: str
    secret: str
    name: str = "lab"

    async def send(self, mail: OutboundMail) -> str:
        message_id = make_msgid(domain=mail.from_addr.split("@")[1])
        payload = {
            "from_addr": mail.from_addr,
            "to": mail.to,
            "subject": mail.subject,
            "body": mail.body,
            "message_id": message_id,
        }
        body = json.dumps(payload, sort_keys=True).encode()
        ts = int(time.time())
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(
                    f"{self.session_base_url}/mail",
                    content=body,
                    headers={
                        "Content-Type": "application/json",
                        "X-Ghosted-Timestamp": str(ts),
                        "X-Ghosted-Signature": sign(self.secret, ts, body),
                    },
                )
                resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise ExternalCallError("lab mail", type(exc).__name__) from exc
        return message_id


@dataclass
class ResendTransport:
    api_key: str
    name: str = "resend"

    async def send(self, mail: OutboundMail) -> str:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload: dict[str, object] = {
            "from": f"{mail.from_name} <{mail.from_addr}>",
            "to": [mail.to],
            "subject": mail.subject,
            "text": mail.body,
        }
        if mail.in_reply_to:
            payload["headers"] = {"In-Reply-To": mail.in_reply_to, "References": mail.in_reply_to}
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    "https://api.resend.com/emails", json=payload, headers=headers
                )
                resp.raise_for_status()
                return str(resp.json().get("id", ""))
        except httpx.HTTPError as exc:
            raise ExternalCallError("resend", type(exc).__name__) from exc
