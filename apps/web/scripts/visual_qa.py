"""Visual QA: screenshots of every screen at 1440 and 390 px in light and dark.

uv run python apps/web/scripts/visual_qa.py <reported-lab-shop-id> [out-dir]
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

BASE = "http://localhost:5173"


async def capture(shop: str, out: Path) -> None:
    pages = {
        "01-landing": "/",
        "02-lab": "/lab",
        "03-truth-sheet": f"/shops/{shop}/truth",
        "04-plan": f"/shops/{shop}/plan",
        "05-live": f"/shops/{shop}/live",
        "06-door-chat": f"/shops/{shop}/doors/chat_widget",
        "07-door-demo-form": f"/shops/{shop}/doors/demo_form",
        "08-report": f"/shops/{shop}/report",
        "09-trust": "/trust",
        "10-signin": "/signin",
    }
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for scheme in ("light", "dark"):
            for width in (1440, 390):
                ctx = await browser.new_context(
                    viewport={"width": width, "height": 900},
                    color_scheme=scheme,
                    device_scale_factor=1,
                )
                page = await ctx.new_page()
                for name, path in pages.items():
                    await page.goto(BASE + path, wait_until="networkidle")
                    await page.wait_for_timeout(900)
                    await page.screenshot(
                        path=str(out / f"{name}-{width}-{scheme}.png"), full_page=True
                    )
                await ctx.close()
        await browser.close()
    print(f"wrote {len(pages) * 4} screenshots to {out}")


def main() -> None:
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "design/qa/after")
    out.mkdir(parents=True, exist_ok=True)
    asyncio.run(capture(sys.argv[1], out))


if __name__ == "__main__":
    main()
