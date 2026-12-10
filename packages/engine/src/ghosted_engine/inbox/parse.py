"""Parse raw RFC 5322 messages into a ParsedMessage. Bodies are untrusted data."""

from __future__ import annotations

import email
import email.policy
import re
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr, parsedate_to_datetime

from ghosted_engine.domain import AuthResult, ParsedMessage

RECIPIENT_HEADERS = ("to", "cc", "delivered-to", "x-original-to", "x-forwarded-to", "envelope-to")
KEPT_HEADERS = (
    "from",
    "to",
    "cc",
    "reply-to",
    "subject",
    "date",
    "message-id",
    "in-reply-to",
    "references",
    "auto-submitted",
    "precedence",
    "x-autoreply",
    "x-autorespond",
    "x-auto-response-suppress",
    "list-unsubscribe",
    "list-unsubscribe-post",
    "list-id",
    "authentication-results",
    "content-type",
    "x-mailer",
    "feedback-id",
    "x-campaign",
    "x-hubspot-email-id",
    "x-mailchimp-campaign",
    "x-ghosted-transport",
    "return-path",
)
_AUTH = re.compile(r"\b(spf|dkim|dmarc)\s*=\s*([a-z]+)", re.I)
_TAG_RE = re.compile(r"<[^>]+>")
URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.I)


def token_pattern(persona_localpart: str, persona_domain: str) -> re.Pattern[str]:
    return re.compile(
        rf"{re.escape(persona_localpart)}\+([a-z0-9]{{6,32}})@{re.escape(persona_domain)}", re.I
    )


def _auth(value: str, mech: str) -> AuthResult:
    for m, result in _AUTH.findall(value):
        if m.lower() == mech:
            try:
                return AuthResult(result.lower())
            except ValueError:
                return AuthResult.UNKNOWN
    return AuthResult.NONE if value else AuthResult.UNKNOWN


def _body(msg: EmailMessage) -> tuple[str, str | None]:
    text_part = msg.get_body(preferencelist=("plain",))
    html_part = msg.get_body(preferencelist=("html",))
    html = html_part.get_content() if isinstance(html_part, EmailMessage) else None
    if isinstance(text_part, EmailMessage):
        text = text_part.get_content()
    elif html:
        text = re.sub(r"\s+", " ", _TAG_RE.sub(" ", html)).strip()
    else:
        text = ""
    return str(text), (str(html) if html is not None else None)


def parse_message(raw: bytes, persona_localpart: str, persona_domain: str) -> ParsedMessage:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    if not isinstance(msg, EmailMessage):
        raise ValueError("not an RFC 5322 message")
    headers = {h: str(msg[h]) for h in KEPT_HEADERS if msg[h] is not None}
    from_name, from_addr = parseaddr(str(msg.get("from", "")))
    to_addrs = [a.lower() for _, a in getaddresses([str(v) for v in msg.get_all("to", [])]) if a]

    pattern = token_pattern(persona_localpart, persona_domain)
    token: str | None = None
    for h in RECIPIENT_HEADERS:
        for value in msg.get_all(h, []):
            m = pattern.search(str(value))
            if m:
                token = m.group(1).lower()
                break
        if token:
            break

    date = None
    if msg.get("date"):
        try:
            date = parsedate_to_datetime(str(msg["date"]))
        except (TypeError, ValueError):
            date = None
    auth_header = str(msg.get_all("authentication-results", [""])[0])
    text, html = _body(msg)
    refs = str(msg.get("references", "")).split()
    return ParsedMessage(
        message_id=str(msg.get("message-id", "")).strip() or f"<no-id-{hash(raw)}>",
        in_reply_to=str(msg["in-reply-to"]).strip() if msg.get("in-reply-to") else None,
        references=refs,
        from_addr=from_addr.lower(),
        from_name=from_name or None,
        to_addrs=to_addrs,
        subject=str(msg.get("subject", "")),
        date=date,
        headers=headers,
        text=text[:50_000],
        html=html[:200_000] if html else None,
        auth_spf=_auth(auth_header, "spf"),
        auth_dkim=_auth(auth_header, "dkim"),
        auth_dmarc=_auth(auth_header, "dmarc"),
        list_unsubscribe=headers.get("list-unsubscribe"),
        correlation_token=token,
    )


def extract_links(text: str, html: str | None) -> list[str]:
    found = URL_RE.findall(text)
    if html:
        found += re.findall(r'href=["\'](https?://[^"\']+)["\']', html, re.I)
    seen: list[str] = []
    for url in found:
        url = url.rstrip(".,;:")
        if url not in seen:
            seen.append(url)
    return seen
