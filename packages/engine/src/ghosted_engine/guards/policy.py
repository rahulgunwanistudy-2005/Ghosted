"""Guardrails. Each check raises GuardrailViolation or DoorBlocked; callers never swallow them."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from ghosted_engine.errors import DoorBlocked, GuardrailViolation

VENDOR_HOSTS = (
    "hsforms.net",
    "hsforms.com",
    "hubspot.com",
    "hs-scripts.com",
    "usemessages.com",
    "typeform.com",
    "calendly.com",
    "chilipiper.com",
    "savvycal.com",
    "cal.com",
    "intercom.io",
    "intercomcdn.com",
    "crisp.chat",
    "driftt.com",
    "drift.com",
    "zdassets.com",
    "zendesk.com",
    "tawk.to",
    "tidio.co",
    "livechatinc.com",
    "chatbase.co",
    "freshchat.com",
    "olark.com",
    "frontapp.com",
    "helpscout.net",
    "gorgias.chat",
    "formspree.io",
    "tally.so",
    "jotform.com",
    "webflow.com",
    "website-files.com",
)
CAPTCHA_MARKERS = ("recaptcha", "hcaptcha", "turnstile", "g-recaptcha", "h-captcha", "cf-turnstile")
PAYMENT_AUTOCOMPLETE = ("cc-number", "cc-csc", "cc-exp", "cc-name")
PAYMENT_NAMES = (
    "cardnumber",
    "card-number",
    "card_number",
    "card number",
    "credit card",
    "credit-card",
    "creditcard",
    "cvc",
    "cvv",
    "iban",
)


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


@dataclass(frozen=True)
class Allowlist:
    domain: str
    extra_hosts: tuple[str, ...] = field(default=())

    def allows(self, url: str) -> bool:
        scheme = urlsplit(url).scheme
        if scheme in ("about", "data", "blob"):
            return True
        if scheme not in ("http", "https"):
            return False
        host = host_of(url)
        if host == self.domain or host.endswith("." + self.domain):
            return True
        return any(host == v or host.endswith("." + v) for v in (*VENDOR_HOSTS, *self.extra_hosts))

    def require(self, url: str) -> None:
        if not self.allows(url):
            raise GuardrailViolation(
                "off_allowlist", f"{url} is outside {self.domain} and known vendors"
            )


def require_owner_verified(domain_status: str | None, verified_at: datetime | None) -> None:
    if domain_status != "verified" or verified_at is None:
        raise GuardrailViolation("owner_only", "domain is not verified by its owner")


def require_team_notice(acked: bool) -> None:
    if not acked:
        raise GuardrailViolation(
            "team_notice", "the founder has not confirmed the team was told about test shops"
        )


def require_cooldown(last_shop_at: datetime | None, now: datetime, days: int) -> None:
    if last_shop_at is not None and now - last_shop_at < timedelta(days=days):
        raise GuardrailViolation("rate_limit", f"one real shop per domain every {days} days")


def check_form_fields(field_descriptors: list[str]) -> None:
    """field_descriptors: lowercased name/autocomplete/id strings of a form's inputs."""
    joined = " ".join(field_descriptors)
    if any(a in joined for a in PAYMENT_AUTOCOMPLETE) or any(n in joined for n in PAYMENT_NAMES):
        raise DoorBlocked("payment field on the form; Ghosted never enters card or bank details")


def check_captcha(html_or_markers: str) -> None:
    lower = html_or_markers.lower()
    found = [m for m in CAPTCHA_MARKERS if m in lower]
    if found:
        raise DoorBlocked(f"CAPTCHA present ({found[0]}); reported as a block, never solved")
