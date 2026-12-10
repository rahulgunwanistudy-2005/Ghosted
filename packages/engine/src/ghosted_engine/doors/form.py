"""Form engine for demo forms and trial signups.

Fields are mapped by deterministic rules (autocomplete, name, label); one model call maps any
required field the rules cannot place. Then Playwright acts deterministically. Success is
confirmed by a DOM change, a navigation or a 2xx response, never assumed.
"""

from __future__ import annotations

import re
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import structlog
from playwright.async_api import ElementHandle, Page
from playwright.async_api import Error as PlaywrightError
from pydantic import BaseModel

from ghosted_engine.clock import utcnow
from ghosted_engine.domain import PersonaSpec
from ghosted_engine.doors.browser import captcha_present, screenshot
from ghosted_engine.errors import DoorBlocked, LLMNeedsReview, LLMUnavailable
from ghosted_engine.guards.policy import check_form_fields
from ghosted_engine.llm.gateway import LLMGateway, LLMRequest, wrap_untrusted

log = structlog.get_logger(__name__)

FIELDS_JS = """(root) => {
  document.querySelectorAll('[data-ghosted-field]').forEach(e => e.removeAttribute('data-ghosted-field'));
  const els = [...root.querySelectorAll('input,select,textarea')].filter(e => {
    const t = (e.type || '').toLowerCase();
    if (['hidden','submit','button','image','reset','file'].includes(t)) return false;
    const st = getComputedStyle(e); const r = e.getBoundingClientRect();
    return st.display !== 'none' && st.visibility !== 'hidden' && (r.width > 0 || r.height > 0);
  });
  return els.map((e, i) => {
    e.setAttribute('data-ghosted-field', String(i));
    let label = '';
    if (e.id) { const l = document.querySelector(`label[for="${CSS.escape(e.id)}"]`); if (l) label = l.innerText; }
    if (!label) { const l = e.closest('label'); if (l) label = l.innerText; }
    return { idx: i, tag: e.tagName.toLowerCase(), type: (e.type || '').toLowerCase(), name: e.name || '',
      id: e.id || '', autocomplete: e.getAttribute('autocomplete') || '',
      required: !!e.required || e.getAttribute('aria-required') === 'true',
      label: (label || e.getAttribute('aria-label') || e.placeholder || '').trim().slice(0, 120),
      options: e.tagName === 'SELECT' ? [...e.options].map(o => ({ value: o.value, text: o.text })) : [] };
  });
}"""

VISIBLE_FORMS_JS = """() => { document.querySelectorAll('[data-ghosted-form]').forEach(f => f.removeAttribute('data-ghosted-form'));
  return [...document.querySelectorAll('form')].filter(f => {
  const st = getComputedStyle(f); const r = f.getBoundingClientRect();
  return !f.hidden && st.display !== 'none' && st.visibility !== 'hidden' && r.height > 0;
}).map((f, i) => { f.setAttribute('data-ghosted-form', String(i));
  return { idx: i, email: !!f.querySelector('input[type=email],input[name*=email i],input[autocomplete=email]'),
           password: !!f.querySelector('input[type=password]'), fields: f.querySelectorAll('input,select,textarea').length }; }); }"""

SUCCESS_RE = re.compile(
    r"(thank(s| you)|we('ve| have)? (got|received)|check your (inbox|email)|success|you('re| are) all set|request (sent|received)|be in touch)",
    re.I,
)
UK_DRAMA_PHONE = "+44 20 7946 0321"


@dataclass(frozen=True)
class FieldInfo:
    idx: int
    tag: str
    type: str
    name: str
    id: str
    autocomplete: str
    required: bool
    label: str
    options: list[dict[str, str]]

    @property
    def descriptor(self) -> str:
        return f"{self.name} {self.id} {self.autocomplete} {self.label}".lower()


@dataclass
class FormRun:
    submitted: bool = False
    submitted_at: datetime | None = None
    steps: list[str] = field(default_factory=list)
    blocked_reason: str | None = None
    error: str | None = None
    screenshot: bytes | None = None
    fields_by_rules: int = 0
    fields_by_model: int = 0
    url: str | None = None
    model_calls: int = 0


class FieldValue(BaseModel):
    idx: int
    value: str


class FieldMapping(BaseModel):
    values: list[FieldValue]


def _pick_option(options: list[dict[str, str]], prefer: tuple[str, ...]) -> str | None:
    real = [o for o in options if o.get("value")]
    for p in prefer:
        for o in real:
            if p in o["text"].lower():
                return o["value"]
    return real[len(real) // 2]["value"] if real else None


def rule_value(f: FieldInfo, p: PersonaSpec, address: str, password: str) -> str | bool | None:
    d = f.descriptor
    if f.type == "password":
        return password
    if f.type == "email" or "email" in d:
        return address
    if f.type == "checkbox":
        if re.search(r"(newsletter|marketing|updates|promotion|offers)", d):
            return False
        return bool(f.required)
    if f.type == "radio":
        return None
    if re.search(r"given|first", d):
        return p.first_name
    if re.search(r"family|last|surname", d):
        return p.last_name
    if (
        re.search(r"(^|\b)(full ?name|your name|name)\b", d)
        and "company" not in d
        and "organi" not in d
    ):
        return p.full_name
    if re.search(r"organi[sz]ation|company|business|employer", d):
        return p.company
    if re.search(r"job|title|role|position", d):
        return p.title
    if f.type == "tel" or re.search(r"phone|tel|mobile", d):
        return UK_DRAMA_PHONE
    if re.search(r"website|url|domain", d):
        return f"https://{p.company_domain}"
    if f.tag == "select":
        if re.search(r"size|employees|team|seats|headcount", d):
            return _pick_option(f.options, ("6-20", "11-50", "21-50", "10-49", "12"))
        if re.search(r"country|region|location", d):
            return _pick_option(f.options, ("united kingdom", "uk", "germany", "france"))
        return None
    if f.tag == "textarea" or re.search(r"message|comment|details|how can we help|tell us", d):
        return p.message
    if re.search(r"size|employees|team|seats|headcount", d):
        return "12"
    return None


MAP_SYSTEM = (
    "You fill a web form for a fictional buyer. Given the buyer's details and the form's fields, "
    "return a value for each listed field. For selects, return one of the option values exactly. "
    "Never invent payment, bank or identity-document data; return an empty string instead."
)


@dataclass
class FormEngine:
    gateway: LLMGateway | None
    pace_s: float = 0.15

    async def run(
        self,
        page: Page,
        url: str,
        persona: PersonaSpec,
        address: str,
        *,
        signup: bool,
        shop_id: str | None,
        run_kind: str,
        on_submit: Callable[[datetime], Awaitable[None]] | None = None,
    ) -> FormRun:
        """on_submit is called with the real time of the final submit click, before the page
        answers, so replies that arrive instantly are timed against the true knock."""
        run = FormRun(url=url)
        started = time.monotonic()

        def step(msg: str) -> None:
            run.steps.append(f"+{time.monotonic() - started:5.1f}s {msg}")

        password = "Gh-" + secrets.token_urlsafe(12)
        try:
            await page.goto(url, wait_until="domcontentloaded")
            await page.wait_for_load_state("networkidle", timeout=8000)
        except PlaywrightError as exc:
            run.error = f"could not open {url}: {exc.message[:200]}"
            return run
        step(f"Opened {page.url}")
        sel = await captcha_present(page)
        if sel:
            run.blocked_reason = f"CAPTCHA detected ({sel}); stopped without solving it"
            run.screenshot = await screenshot(page)
            step(run.blocked_reason)
            return run

        bad_status: list[int] = []
        page.on(
            "response",
            lambda r: (
                bad_status.append(r.status)
                if r.request.method == "POST" and r.status >= 400
                else None
            ),
        )

        for n in range(1, 5):
            form = await self._choose_form(page, signup=signup)
            if form is None:
                if n == 1:
                    run.error = "no suitable form found on the page"
                break
            raw: list[dict[str, Any]] = await form.evaluate(FIELDS_JS)
            fields = [FieldInfo(**{k: f[k] for k in FieldInfo.__dataclass_fields__}) for f in raw]
            try:
                check_form_fields([f.descriptor for f in fields])
            except DoorBlocked as exc:
                run.blocked_reason = exc.reason
                step(exc.reason)
                return run
            values: dict[int, str | bool] = {}
            unknown: list[FieldInfo] = []
            for f in fields:
                v = rule_value(f, persona, address, password)
                if v is None:
                    if f.required:
                        unknown.append(f)
                else:
                    values[f.idx] = v
            run.fields_by_rules += len(values)
            if unknown:
                mapped = await self._map_with_model(unknown, persona, shop_id, run_kind)
                run.model_calls += 1
                values.update(mapped)
                run.fields_by_model += len(mapped)
            await self._fill(page, fields, values)
            step(f"Step {n}: filled {len(values)} of {len(fields)} fields")
            before_url, before_text = page.url, await page.inner_text("body")
            run.submitted_at = utcnow()
            if on_submit is not None:
                await on_submit(run.submitted_at)
            await self._submit(form)
            step(f"Step {n}: submitted")
            outcome = await self._await_outcome(page, before_url, before_text, form)
            if outcome == "error":
                alert = page.locator("[role=alert]:visible")
                msg = (
                    (await alert.first.inner_text())[:200]
                    if await alert.count()
                    else "validation error"
                )
                run.error = f"the form rejected the submission: {msg}"
                step(run.error)
                break
            if outcome == "timeout":
                run.error = "no confirmation appeared after submitting"
                step(run.error)
                break
            if outcome == "success":
                run.submitted = not bad_status
                if bad_status:
                    run.error = f"server answered {bad_status[0]} to the submission"
                step("Submission confirmed by the page" if run.submitted else run.error or "")
                break
            step(f"Step {n}: next step shown")
        run.screenshot = await screenshot(page)
        return run

    async def _choose_form(self, page: Page, *, signup: bool) -> ElementHandle | None:
        forms: list[dict[str, Any]] = await page.evaluate(VISIBLE_FORMS_JS)
        forms = [f for f in forms if f["fields"] > 0 and "nw-chat" not in str(f)]
        if not forms:
            return None
        if signup:
            ranked = sorted(forms, key=lambda f: (not f["password"], not f["email"], -f["fields"]))
        else:
            ranked = sorted(forms, key=lambda f: (f["password"], not f["email"], -f["fields"]))
        for f in ranked:
            handle = await page.query_selector(f"form[data-ghosted-form='{f['idx']}']")
            if handle is None:
                continue
            chat = await handle.evaluate("(f) => !!f.closest('[data-chat-widget]')")
            if not chat:
                return handle
        return None

    async def _map_with_model(
        self, unknown: list[FieldInfo], p: PersonaSpec, shop_id: str | None, run_kind: str
    ) -> dict[int, str | bool]:
        if self.gateway is None:
            return {}
        listing = "\n".join(
            f"[{f.idx}] {f.tag}/{f.type} label={f.label!r} name={f.name!r}"
            + (
                f" options={[o['value'] for o in f.options if o.get('value')][:20]}"
                if f.options
                else ""
            )
            for f in unknown
        )
        user = (
            f"Buyer: {p.full_name}, {p.title} at {p.company} ({p.company_domain}), team {p.team_size}.\n"
            f"Fields:\n{wrap_untrusted(listing)}"
        )
        try:
            res = await self.gateway.complete(
                LLMRequest(
                    task="map_form_fields",
                    system=MAP_SYSTEM,
                    user=user,
                    schema=FieldMapping,
                    contains_private_content=False,
                    shop_id=shop_id,
                    run_kind=run_kind,
                    max_tokens=400,
                    example='{"values": [{"idx": 3, "value": "Head of Revenue Operations"}]}',
                )
            )
        except (LLMUnavailable, LLMNeedsReview) as exc:
            log.info("form.model_mapping_failed", error=str(exc))
            return {}
        allowed = {f.idx for f in unknown}
        return {v.idx: v.value for v in res.value.values if v.idx in allowed and v.value}

    async def _fill(
        self, page: Page, fields: list[FieldInfo], values: dict[int, str | bool]
    ) -> None:
        for f in fields:
            if f.idx not in values:
                continue
            loc = page.locator(f"[data-ghosted-field='{f.idx}']").first
            v = values[f.idx]
            if f.type == "checkbox":
                await loc.set_checked(bool(v))
            elif f.tag == "select":
                await loc.select_option(str(v))
            else:
                await loc.fill(str(v))
            await page.wait_for_timeout(self.pace_s * 1000)

    async def _submit(self, form: ElementHandle) -> None:
        button = await form.query_selector(
            "button[type=submit], input[type=submit], button:not([type])"
        )
        if button is not None:
            await button.click()
        else:
            await form.evaluate("(f) => f.requestSubmit()")

    async def _await_outcome(
        self, page: Page, before_url: str, before_text: str, form: ElementHandle
    ) -> str:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            await page.wait_for_timeout(250)
            try:
                if page.url != before_url:
                    await page.wait_for_load_state("domcontentloaded")
                    return "success" if SUCCESS_RE.search(await page.inner_text("body")) else "next"
                if await page.locator("[role=alert]:visible").count():
                    return "error"
                text = await page.inner_text("body")
                if text != before_text:
                    new = text.replace(before_text, "")
                    if SUCCESS_RE.search(new) or (
                        SUCCESS_RE.search(text) and not SUCCESS_RE.search(before_text)
                    ):
                        return "success"
                    hidden = await form.evaluate(
                        "(f) => !f.isConnected || f.hidden || getComputedStyle(f).display === 'none'"
                    )
                    if hidden:
                        return "next"
            except PlaywrightError:
                continue
        return "timeout"
