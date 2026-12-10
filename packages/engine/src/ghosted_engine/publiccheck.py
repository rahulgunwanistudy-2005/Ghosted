"""Public check: passive only. DNS email authentication, which doors exist, CAPTCHA
presence and buyer-agent friction. Never submits a form, never sends an email."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

import structlog

from ghosted_engine.clock import Clock, RealClock
from ghosted_engine.dns.checks import TxtLookup, email_auth_findings, resolve
from ghosted_engine.domain import DetectedDoor, Door, FrictionHint, PublicCheckResult
from ghosted_engine.errors import ExternalCallError
from ghosted_engine.web.detect import (
    DEMO_WORDS,
    SALES_LOCALPARTS,
    SUPPORT_LOCALPARTS,
    PageSignals,
    analyse_page,
    pick_email,
)
from ghosted_engine.web.fetch import Fetcher, clean_url, normalise_domain, same_site

log = structlog.get_logger(__name__)

MAX_PAGES = 8
GUESSED_PATHS = ("/pricing", "/contact", "/demo", "/signup")


@dataclass
class PublicChecker:
    fetcher: Fetcher = field(default_factory=Fetcher)
    dns_lookup: TxtLookup = resolve
    clock: Clock = field(default_factory=RealClock)

    async def run(self, raw_domain: str) -> PublicCheckResult:
        domain = normalise_domain(raw_domain)
        dns_task = asyncio.create_task(email_auth_findings(domain, self.dns_lookup))
        signals, fetched, gaps = await crawl_signals(self.fetcher, f"https://{domain}/", domain)
        dns = await dns_task
        doors = detect_doors(domain, signals)
        friction = friction_hints(signals, doors)
        if not signals:
            gaps.append("No page could be fetched, so no door could be detected.")
        if any(d.door is Door.CHAT_WIDGET and d.found for d in doors):
            gaps.append(
                "Chatbot answers are not checked in a public check without the optional "
                "question run; the widget's presence is all we report."
            )
        gaps.append(
            "Static HTML only: forms and widgets drawn by JavaScript are found by a shop's "
            "browser run, not by this check."
        )
        gaps.append("Reply speed and reply quality need a shop on a verified domain.")
        return PublicCheckResult(
            domain=domain,
            checked_at=self.clock.now(),
            dns=dns,
            doors=doors,
            friction=friction,
            pages_fetched=fetched,
            coverage_gaps=gaps,
        )


async def crawl_signals(
    fetcher: Fetcher, start_url: str, domain: str
) -> tuple[list[PageSignals], list[str], list[str]]:
    gaps: list[str] = []
    signals: list[PageSignals] = []
    fetched: list[str] = []
    seen: set[str] = set()
    root = start_url.rstrip("/")
    async with fetcher.client() as client:
        queue = [start_url]
        home_ok = False
        while queue and len(fetched) < MAX_PAGES:
            url = clean_url(queue.pop(0))
            if url in seen or not same_site(url, domain):
                continue
            seen.add(url)
            try:
                page = await fetcher.get(client, url)
            except ExternalCallError as exc:
                log.info("publiccheck.fetch_failed", url=url, reason=exc.reason)
                if not home_ok and url.rstrip("/") == root:
                    gaps.append(f"Home page could not be fetched ({exc.reason}).")
                continue
            if page.status >= 400 or "html" not in page.content_type:
                continue
            fetched.append(page.url)
            sig = analyse_page(page.url, page.html)
            signals.append(sig)
            if not home_ok:
                home_ok = True
                candidates = (
                    sig.pricing_links[:1]
                    + sig.demo_links[:2]
                    + sig.signup_links[:1]
                    + sig.support_links[:1]
                )
                queue.extend(candidates + [f"{root}{p}" for p in GUESSED_PATHS])
    return signals, fetched, gaps


async def detect_site(
    fetcher: Fetcher, start_url: str, domain: str, extra_email_domains: tuple[str, ...] = ()
) -> tuple[list[DetectedDoor], list[FrictionHint], list[str], list[str]]:
    signals, fetched, gaps = await crawl_signals(fetcher, start_url, domain)
    doors = detect_doors(domain, signals, extra_email_domains)
    return doors, friction_hints(signals, doors), fetched, gaps


def detect_doors(
    domain: str, signals: list[PageSignals], extra_email_domains: tuple[str, ...] = ()
) -> list[DetectedDoor]:
    all_emails: set[str] = set()
    for s in signals:
        all_emails |= s.emails

    demo = _detect_demo(signals)
    chat = next((s for s in signals if s.chat_vendors), None)
    signup_link = next(
        (link for s in signals for link in s.signup_links if same_site(link, domain)), None
    )
    signup_page = next(
        (s for s in signals if signup_link and s.url.rstrip("/") == signup_link.rstrip("/")), None
    )
    sales = next(
        (
            e
            for d in (domain, *extra_email_domains)
            if (e := pick_email(all_emails, d, SALES_LOCALPARTS))
        ),
        None,
    )
    support = next(
        (
            e
            for d in (domain, *extra_email_domains)
            if (e := pick_email(all_emails, d, SUPPORT_LOCALPARTS))
        ),
        None,
    )

    doors = [demo]
    doors.append(
        DetectedDoor(
            door=Door.SALES_INBOX,
            found=bool(sales),
            url=f"mailto:{sales}" if sales else None,
            detail=f"Published address {sales}."
            if sales
            else "No sales or contact address published on the pages we read.",
        )
    )
    if chat:
        vendor = sorted(chat.chat_vendors)[0]
        doors.append(
            DetectedDoor(
                door=Door.CHAT_WIDGET,
                found=True,
                url=chat.url,
                vendor=vendor,
                detail=f"{vendor} widget script found on {chat.url}.",
            )
        )
    else:
        doors.append(
            DetectedDoor(
                door=Door.CHAT_WIDGET,
                found=False,
                detail="No known chat widget script on the pages we read.",
            )
        )
    if signup_link:
        blocked = None
        if signup_page and signup_page.captchas:
            blocked = f"{', '.join(sorted(signup_page.captchas))} on the signup page"
        doors.append(
            DetectedDoor(
                door=Door.TRIAL_SIGNUP,
                found=True,
                url=signup_link,
                blocked_reason=blocked,
                detail="Signup link found."
                + (f" Blocked for automated buyers: {blocked}." if blocked else ""),
            )
        )
    else:
        doors.append(
            DetectedDoor(
                door=Door.TRIAL_SIGNUP, found=False, detail="No signup or free-trial link found."
            )
        )
    doors.append(
        DetectedDoor(
            door=Door.SUPPORT_INBOX,
            found=bool(support),
            url=f"mailto:{support}" if support else None,
            detail=f"Published address {support}."
            if support
            else "No support address published on the pages we read.",
        )
    )
    return doors


def _is_buying_page(s: PageSignals) -> bool:
    return bool(
        DEMO_WORDS.search(s.url.replace("-", " ").replace("/", " ")) or DEMO_WORDS.search(s.title)
    )


def _detect_demo(signals: list[PageSignals]) -> DetectedDoor:
    ranked = sorted(signals, key=lambda s: not _is_buying_page(s))
    for s in ranked:
        lead_forms = [f for f in s.forms if f.is_lead_form]
        if s.form_platforms or lead_forms:
            vendor = sorted(s.form_platforms)[0] if s.form_platforms else "Native HTML form"
            blocked = f"{', '.join(sorted(s.captchas))} on the form page" if s.captchas else None
            return DetectedDoor(
                door=Door.DEMO_FORM,
                found=True,
                url=s.url,
                vendor=vendor,
                blocked_reason=blocked,
                detail=f"{vendor} on {s.url}."
                + (f" Blocked for automated buyers: {blocked}." if blocked else ""),
            )
    for s in signals:
        if s.booking_vendors:
            vendor = sorted(s.booking_vendors)[0]
            return DetectedDoor(
                door=Door.DEMO_FORM,
                found=True,
                url=s.url,
                vendor=vendor,
                detail=f"{vendor} booking embed on {s.url}; no lead form in front of it.",
            )
    return DetectedDoor(
        door=Door.DEMO_FORM,
        found=False,
        detail="No lead form or booking embed on the pages we read.",
    )


def friction_hints(signals: list[PageSignals], doors: list[DetectedDoor]) -> list[FrictionHint]:
    hints: list[FrictionHint] = []
    pricing = [s for s in signals if "pric" in s.url.lower() or "plan" in s.url.lower()]
    if not pricing:
        hints.append(
            FrictionHint(
                code="no_pricing_page",
                detail="No pricing page found. Buyers and their AI agents cannot self-qualify on price.",
            )
        )
    elif not any(s.has_prices_in_text for s in pricing):
        hints.append(
            FrictionHint(
                code="pricing_not_in_html",
                url=pricing[0].url,
                detail="The pricing page has no prices in its HTML. Agents that do not run JavaScript, and many that do, will not see them.",
            )
        )
    for s in signals:
        if s.captchas:
            hints.append(
                FrictionHint(
                    code="captcha",
                    url=s.url,
                    detail=f"{', '.join(sorted(s.captchas))} present. A buyer's AI agent stops here.",
                )
            )
        if s.booking_vendors:
            hints.append(
                FrictionHint(
                    code="booking_iframe",
                    url=s.url,
                    detail=f"Booking runs in a {', '.join(sorted(s.booking_vendors))} iframe, which many agents cannot operate.",
                )
            )
        if s.has_password_field and any(k in s.url.lower() for k in ("pric", "demo", "contact")):
            hints.append(
                FrictionHint(
                    code="login_wall", url=s.url, detail="A password field sits on a buying page."
                )
            )
        if s.visible_text_chars < 200:
            hints.append(
                FrictionHint(
                    code="js_only_page",
                    url=s.url,
                    detail="Almost no text in the HTML; the page is rendered by JavaScript.",
                )
            )
    if not any(d.found for d in doors):
        hints.append(
            FrictionHint(
                code="no_doors", detail="No door at all was found for a buyer to knock on."
            )
        )
    seen: set[str] = set()
    unique: list[FrictionHint] = []
    for h in hints:
        if h.code not in seen:
            seen.add(h.code)
            unique.append(h)
    return unique
