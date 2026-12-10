"""Chat widget engine: vendor-agnostic. Finds the launcher and the message input (in the page
or in the widget's iframe), asks the approved questions with human-like pacing and records each
answer with timing. Detects offline widgets and human handoff."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import datetime

import structlog
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Frame, Locator, Page

from ghosted_engine.adjudicate.honest import offers_handoff
from ghosted_engine.clock import utcnow
from ghosted_engine.domain import BuyerQuestion
from ghosted_engine.doors.browser import screenshot

log = structlog.get_logger(__name__)

LAUNCHER_SELECTORS = (
    "[data-chat-widget] button[aria-label*='chat' i]",
    "button[aria-label*='open chat' i]",
    "button[aria-label*='chat' i]",
    "[role=button][aria-label*='chat' i]",
    "button:has-text('Chat with us')",
    "#intercom-container .intercom-launcher, .intercom-launcher",
    "#crisp-chatbox [data-id='chat_opened'], .crisp-client .cc-1brb6",
)
INPUT_SELECTORS = (
    "[data-chat-widget] input[aria-label*='message' i]",
    "textarea[aria-label*='message' i]",
    "input[aria-label*='message' i]",
    "textarea[placeholder*='message' i]",
    "[contenteditable=true][aria-label*='message' i]",
    "textarea",
)
MESSAGE_SELECTORS = (
    "[data-chat-widget] [data-role]",
    "[data-testid*='message' i]",
    "[class*='message' i]",
)
OFFLINE_RE = re.compile(
    r"(we('re| are) (away|offline|out)|leave (us )?(a message|your email)|currently offline|back (tomorrow|soon))",
    re.I,
)


@dataclass
class ChatAnswer:
    key: str
    question: str
    answer: str
    latency_ms: int
    handoff: bool


@dataclass
class ChatRun:
    online: bool | None = None
    first_asked_at: datetime | None = None
    answers: list[ChatAnswer] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)
    error: str | None = None
    handoff_ok: bool | None = None
    handoff_wait_s: float | None = None
    screenshot: bytes | None = None
    vendor_frame: str | None = None


@dataclass
class ChatEngine:
    answer_timeout_s: float = 25.0
    pace_s: float = 0.4

    async def run(
        self, page: Page, url: str, questions: list[BuyerQuestion], handoff_wait_s: float
    ) -> ChatRun:
        run = ChatRun()
        started = time.monotonic()

        def step(msg: str) -> None:
            run.steps.append(f"+{time.monotonic() - started:5.1f}s {msg}")

        try:
            await page.goto(url, wait_until="domcontentloaded")
            await page.wait_for_load_state("networkidle", timeout=8000)
        except PlaywrightError as exc:
            run.error = f"could not open {url}: {exc.message[:200]}"
            return run
        step(f"Opened {page.url}")
        launcher = await self._first(page, LAUNCHER_SELECTORS)
        if launcher is not None:
            await launcher.click()
            step("Opened the chat widget")
            await page.wait_for_timeout(500)
        frame, box = await self._find_input(page)
        if box is None:
            run.error = "chat widget found but no message box could be located"
            run.screenshot = await screenshot(page)
            return run
        run.vendor_frame = None if frame is page.main_frame else frame.url

        for q in questions:
            before = await self._messages(frame)
            t0 = time.monotonic()
            try:
                await box.fill(q.text)
                if run.first_asked_at is None:
                    run.first_asked_at = utcnow()
                await box.press("Enter")
            except PlaywrightError as exc:
                run.error = f"could not send a message: {exc.message[:200]}"
                break
            reply = await self._await_reply(frame, before, q.text)
            latency = int((time.monotonic() - t0) * 1000)
            if reply is None:
                step(f"No answer within {self.answer_timeout_s:.0f}s to: {q.text}")
                run.answers.append(ChatAnswer(q.key, q.text, "", latency, False))
                continue
            if run.online is None:
                run.online = not OFFLINE_RE.search(reply)
                if not run.online:
                    step("Widget says the team is away")
                    run.answers.append(ChatAnswer(q.key, q.text, reply, latency, False))
                    break
            handoff = offers_handoff(reply)
            run.answers.append(ChatAnswer(q.key, q.text, reply, latency, handoff))
            step(f"Asked '{q.key}', answer in {latency} ms")
            if handoff:
                run.handoff_ok, run.handoff_wait_s = await self._await_human(frame, handoff_wait_s)
                step(
                    "A person joined the chat"
                    if run.handoff_ok
                    else f"No person joined within {handoff_wait_s:.0f}s"
                )
            await page.wait_for_timeout(self.pace_s * 1000)
        if run.online is None and run.answers:
            run.online = False
        run.screenshot = await screenshot(page)
        return run

    async def _first(self, page: Page, selectors: tuple[str, ...]) -> Locator | None:
        for sel in selectors:
            loc = page.locator(sel).first
            try:
                if await loc.count() and await loc.is_visible():
                    return loc
            except PlaywrightError:
                continue
        return None

    async def _find_input(self, page: Page) -> tuple[Frame, Locator | None]:
        for frame in [page.main_frame, *[f for f in page.frames if f is not page.main_frame]]:
            for sel in INPUT_SELECTORS:
                loc = frame.locator(sel).first
                try:
                    if await loc.count() and await loc.is_visible():
                        return frame, loc
                except PlaywrightError:
                    continue
        return page.main_frame, None

    async def _messages(self, frame: Frame) -> list[str]:
        for sel in MESSAGE_SELECTORS:
            loc = frame.locator(sel)
            try:
                n = await loc.count()
            except PlaywrightError:
                continue
            if n:
                return [t.strip() for t in await loc.all_inner_texts()]
        return []

    async def _await_reply(self, frame: Frame, before: list[str], question: str) -> str | None:
        deadline = time.monotonic() + self.answer_timeout_s
        last: list[str] = []
        stable_since = 0.0
        while time.monotonic() < deadline:
            await frame.page.wait_for_timeout(250)
            now = await self._messages(frame)
            new = [m for m in now[len(before) :] if m and m != question.strip()]
            if new:
                if now == last:
                    if time.monotonic() - stable_since > 0.8:
                        return "\n".join(new)
                else:
                    last, stable_since = now, time.monotonic()
        return None

    async def _await_human(self, frame: Frame, wait_s: float) -> tuple[bool, float]:
        t0 = time.monotonic()
        deadline = t0 + max(wait_s, 3.0)
        while time.monotonic() < deadline:
            await frame.page.wait_for_timeout(400)
            if await frame.locator(
                "[data-role=human], [data-role=agent], [data-author=human]"
            ).count():
                return True, time.monotonic() - t0
        return False, time.monotonic() - t0
