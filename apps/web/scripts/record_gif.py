"""Records the README GIF: a Lab shop's live Door Timeline from approval to report.

uv run python apps/web/scripts/record_gif.py <approved-lab-shop-id> docs/media/lab-run.gif
"""

from __future__ import annotations

import asyncio
import io
import sys
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright

BASE = "http://localhost:5173"


async def frames(shop: str, every_s: float = 2.0, limit: int = 160) -> list[Image.Image]:
    out: list[Image.Image] = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1200, "height": 760}, color_scheme="light")
        await page.goto(f"{BASE}/shops/{shop}/live", wait_until="networkidle")
        for _ in range(limit):
            await page.wait_for_timeout(int(every_s * 1000))
            shot = await page.screenshot(clip={"x": 0, "y": 150, "width": 1200, "height": 560})
            out.append(Image.open(io.BytesIO(shot)).convert("P", palette=Image.Palette.ADAPTIVE))
            if "Read the report" in await page.content():
                break
        await page.goto(f"{BASE}/shops/{shop}/report", wait_until="networkidle")
        await page.wait_for_timeout(1500)
        shot = await page.screenshot(clip={"x": 0, "y": 150, "width": 1200, "height": 560})
        out += [Image.open(io.BytesIO(shot)).convert("P", palette=Image.Palette.ADAPTIVE)] * 4
        await browser.close()
    return out


def main() -> None:
    imgs = asyncio.run(frames(sys.argv[1]))
    target = Path(sys.argv[2])
    # Squeeze the run into about 30 seconds.
    step = max(1, len(imgs) // 60)
    keep = imgs[::step]
    keep[0].save(target, save_all=True, append_images=keep[1:], duration=450, loop=0, optimize=True)
    print(f"{len(keep)} frames -> {target} ({target.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
