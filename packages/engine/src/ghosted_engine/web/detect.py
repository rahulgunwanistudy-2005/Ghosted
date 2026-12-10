"""Static detection of doors, vendors, CAPTCHAs and buyer-agent friction from HTML.

Fingerprints come from the vendors' public install snippets (script hosts and globals).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

from selectolax.lexbor import LexborHTMLParser as HTMLParser

CHAT_VENDORS: dict[str, tuple[str, ...]] = {
    "Intercom": ("widget.intercom.io", "js.intercomcdn.com", "intercomsettings"),
    "Crisp": ("client.crisp.chat", "$crisp"),
    "HubSpot Chat": ("js.usemessages.com", "hubspot-messages-iframe-container"),
    "Drift": ("js.driftt.com", "drift.load("),
    "Zendesk": ("static.zdassets.com", "ze-snippet"),
    "Tawk.to": ("embed.tawk.to",),
    "Tidio": ("code.tidio.co",),
    "LiveChat": ("cdn.livechatinc.com",),
    "Chatbase": ("chatbase.co/embed", "chatbase.co/chatbot-iframe"),
    "Freshchat": ("wchat.freshchat.com", "freshchat.com/js"),
    "Olark": ("static.olark.com",),
    "Front Chat": ("chat-assets.frontapp.com",),
    "Help Scout Beacon": ("beacon-v2.helpscout.net",),
    "Gorgias": ("config.gorgias.chat",),
    "Generic widget": ("data-chat-widget",),
}

FORM_PLATFORMS: dict[str, tuple[str, ...]] = {
    "HubSpot Forms": ("js.hsforms.net", "hbspt.forms.create", "hs-form"),
    "Typeform": ("embed.typeform.com", "form.typeform.com", "data-tf-widget"),
    "Webflow": ("data-wf-form", "w-form"),
    "Formspree": ("formspree.io",),
    "Tally": ("tally.so",),
    "Jotform": ("jotform.com",),
    "Google Forms": ("docs.google.com/forms",),
    "Multi-step embed": ("data-multistep-form",),
}

BOOKING_VENDORS: dict[str, tuple[str, ...]] = {
    "Calendly": ("calendly.com",),
    "HubSpot Meetings": ("meetings.hubspot.com",),
    "Chili Piper": ("chilipiper.com",),
    "SavvyCal": ("savvycal.com",),
    "Cal.com": ("cal.com/",),
}

CAPTCHAS: dict[str, tuple[str, ...]] = {
    "reCAPTCHA": (
        "google.com/recaptcha",
        "gstatic.com/recaptcha",
        "g-recaptcha",
        "recaptcha/api.js",
    ),
    "hCaptcha": ("hcaptcha.com", "h-captcha"),
    "Turnstile": ("challenges.cloudflare.com/turnstile", "cf-turnstile"),
}

DEMO_WORDS = re.compile(
    r"\b(book a demo|request a demo|get a demo|demo|talk to sales|contact sales|contact us|contact)\b",
    re.I,
)
SIGNUP_WORDS = re.compile(
    r"\b(sign ?up|start (?:your )?free|free trial|start trial|get started|create (?:an )?account|register|try (?:it )?free)\b",
    re.I,
)
PRICING_WORDS = re.compile(r"\bpricing\b|\bplans\b", re.I)
SUPPORT_WORDS = re.compile(r"\b(support|help ?center|help)\b", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PRICE_RE = re.compile(r"(?:[$€£]\s?\d|\d\s?(?:€|EUR|USD|GBP)\b|/\s?(?:mo|month|seat|user)\b)", re.I)
SALES_LOCALPARTS = ("sales", "demo", "hello", "contact", "info", "team", "founders", "hi")
SUPPORT_LOCALPARTS = ("support", "help", "care", "success")


@dataclass(frozen=True)
class FormInfo:
    fields: int
    has_email: bool
    has_password: bool
    has_textarea: bool
    action: str

    @property
    def is_lead_form(self) -> bool:
        """An email field, no password, and more than a lone newsletter box."""
        return self.has_email and not self.has_password and (self.fields >= 3 or self.has_textarea)


@dataclass
class PageSignals:
    url: str
    chat_vendors: set[str] = field(default_factory=set)
    form_platforms: set[str] = field(default_factory=set)
    booking_vendors: set[str] = field(default_factory=set)
    captchas: set[str] = field(default_factory=set)
    forms: list[FormInfo] = field(default_factory=list)
    has_password_field: bool = False
    has_payment_field: bool = False
    emails: set[str] = field(default_factory=set)
    demo_links: list[str] = field(default_factory=list)
    signup_links: list[str] = field(default_factory=list)
    pricing_links: list[str] = field(default_factory=list)
    support_links: list[str] = field(default_factory=list)
    other_links: list[str] = field(default_factory=list)
    visible_text_chars: int = 0
    has_prices_in_text: bool = False
    title: str = ""


def _match(haystack: str, table: dict[str, tuple[str, ...]]) -> set[str]:
    return {name for name, needles in table.items() if any(n in haystack for n in needles)}


def _is_own_vendor(host: str, needles: tuple[str, ...]) -> bool:
    """A vendor's own site embeds its own product; that is not a third-party embed."""
    for needle in needles:
        vendor_host = needle.strip("/").split("/")[0]
        if host == vendor_host or host.endswith("." + vendor_host):
            return True
    return False


def analyse_page(url: str, html: str) -> PageSignals:
    lower = html.lower()
    tree = HTMLParser(html)
    sig = PageSignals(url=url)
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    sig.chat_vendors = _match(lower, CHAT_VENDORS)
    sig.form_platforms = _match(lower, FORM_PLATFORMS)
    sig.booking_vendors = {
        v for v in _match(lower, BOOKING_VENDORS) if not _is_own_vendor(host, BOOKING_VENDORS[v])
    }
    sig.captchas = _match(lower, CAPTCHAS)

    title = tree.css_first("title")
    sig.title = title.text(strip=True) if title else ""

    for form in tree.css("form"):
        inputs = [
            i
            for i in form.css("input")
            if (i.attributes.get("type") or "text").lower()
            not in ("hidden", "submit", "button", "checkbox", "radio")
        ]
        types = {(i.attributes.get("type") or "text").lower() for i in inputs}
        names = " ".join(
            (i.attributes.get("name") or "") + " " + (i.attributes.get("autocomplete") or "")
            for i in inputs
        ).lower()
        textareas = form.css("textarea")
        selects = form.css("select")
        info = FormInfo(
            fields=len(inputs) + len(textareas) + len(selects),
            has_email="email" in types or "email" in names,
            has_password="password" in types,
            has_textarea=bool(textareas),
            action=form.attributes.get("action") or "",
        )
        sig.forms.append(info)
        if info.has_password:
            sig.has_password_field = True
        if any(k in names for k in ("cc-number", "cardnumber", "card-number", "cc-csc")):
            sig.has_payment_field = True

    for a in tree.css("a[href]"):
        href = (a.attributes.get("href") or "").strip()
        text = a.text(strip=True)
        if href.lower().startswith("mailto:"):
            addr = href[7:].split("?")[0].strip().lower()
            if EMAIL_RE.fullmatch(addr):
                sig.emails.add(addr)
            continue
        if href.startswith(("#", "javascript:", "tel:")):
            continue
        absolute = urljoin(url, href)
        if urlsplit(absolute).scheme not in ("http", "https"):
            continue
        label = f"{text} {href}"
        if SIGNUP_WORDS.search(label):
            sig.signup_links.append(absolute)
        elif PRICING_WORDS.search(label):
            sig.pricing_links.append(absolute)
        elif DEMO_WORDS.search(label):
            sig.demo_links.append(absolute)
        elif SUPPORT_WORDS.search(label):
            sig.support_links.append(absolute)
        else:
            sig.other_links.append(absolute)

    body = tree.body
    for node in tree.css("script, style, noscript"):
        node.decompose()
    text = body.text(separator=" ", strip=True) if body else ""
    sig.visible_text_chars = len(text)
    sig.has_prices_in_text = bool(PRICE_RE.search(text))
    sig.emails |= {
        e.lower()
        for e in EMAIL_RE.findall(text)
        if not e.lower().endswith((".png", ".jpg", ".svg"))
    }
    return sig


def pick_email(emails: set[str], domain: str, localparts: tuple[str, ...]) -> str | None:
    own = sorted(
        e for e in emails if e.split("@")[1] == domain or e.split("@")[1].endswith("." + domain)
    )
    for lp in localparts:
        for e in own:
            if e.split("@")[0] == lp:
                return e
    return None
