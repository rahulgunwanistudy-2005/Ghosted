"""One Chromium per worker, one context per door run, with the allowlist enforced on every
navigation and every non-GET request."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import structlog
from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    Request,
    Route,
    async_playwright,
)

from ghosted_engine.guards.policy import Allowlist

log = structlog.get_logger(__name__)

CAPTCHA_SELECTORS = (
    "iframe[src*='recaptcha']",
    ".g-recaptcha",
    "iframe[src*='hcaptcha']",
    ".h-captcha",
    "iframe[src*='challenges.cloudflare.com']",
    ".cf-turnstile",
    "[data-sitekey]",
)


@dataclass
class BrowserPool:
    headless: bool = True
    _pw: Playwright | None = None
    _browser: Browser | None = None
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def browser(self) -> Browser:
        async with self._lock:
            if self._browser is None or not self._browser.is_connected():
                if self._pw is None:
                    self._pw = await async_playwright().start()
                self._browser = await self._pw.chromium.launch(headless=self.headless)
            return self._browser

    async def close(self) -> None:
        if self._browser is not None:
            await self._browser.close()
        if self._pw is not None:
            await self._pw.stop()
        self._browser, self._pw = None, None

    @asynccontextmanager
    async def context(
        self, allowlist: Allowlist, blocked: list[str]
    ) -> AsyncIterator[BrowserContext]:
        browser = await self.browser()
        ctx = await browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0 Safari/537.36 GhostedBuyer/0.1",
            locale="en-GB",
        )

        async def guard(route: Route, request: Request) -> None:
            is_nav = (
                request.is_navigation_request() and request.frame == request.frame.page.main_frame
            )
            if (is_nav or request.method != "GET") and not allowlist.allows(request.url):
                blocked.append(f"{request.method} {request.url}")
                log.warning("browser.blocked", method=request.method, url=request.url)
                await route.abort("blockedbyclient")
                return
            await route.continue_()

        await ctx.route("**/*", guard)
        ctx.set_default_timeout(15_000)
        try:
            yield ctx
        finally:
            await ctx.close()


async def captcha_present(page: Page) -> str | None:
    for sel in CAPTCHA_SELECTORS:
        if await page.locator(sel).count():
            return sel
    for frame in page.frames:
        if any(k in frame.url for k in ("recaptcha", "hcaptcha", "challenges.cloudflare.com")):
            return frame.url
    return None


async def screenshot(page: Page) -> bytes | None:
    try:
        return await page.screenshot(type="jpeg", quality=60, full_page=False)
    except Exception as exc:
        log.info("browser.screenshot_failed", error=str(exc))
        return None
