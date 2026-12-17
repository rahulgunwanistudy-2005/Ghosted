"""Renders the Mermaid blocks of a Markdown file to standalone SVGs, locally (no web service).

make diagrams
"""

from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path

from playwright.async_api import async_playwright

RENDER = "async (c) => (await mermaid.render('d' + Math.random().toString(36).slice(2), c)).svg"
INIT = "mermaid.initialize({startOnLoad: false, theme: 'neutral', fontFamily: 'IBM Plex Sans, sans-serif'})"


async def render(source: str, out: Path, names: list[str], mermaid_js: str) -> None:
    blocks = re.findall(r"```mermaid\n(.*?)```", source, re.S)
    if len(blocks) != len(names):
        raise SystemExit(f"{len(blocks)} diagrams but {len(names)} names")
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.set_content("<html><body></body></html>")
        await page.add_script_tag(content=mermaid_js)
        await page.evaluate(INIT)
        for code, name in zip(blocks, names, strict=True):
            svg = await page.evaluate(RENDER, code)
            svg = re.sub(r"<br\s*>", "<br/>", svg)  # a standalone SVG must be XHTML
            await asyncio.to_thread((out / f"{name}.svg").write_text, svg)
            print("ok", name)
        await browser.close()


def main() -> None:
    markdown, out, names, js = (
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        sys.argv[3].split(","),
        sys.argv[4],
    )
    out.mkdir(parents=True, exist_ok=True)
    asyncio.run(render(markdown.read_text(), out, names, Path(js).read_text()))


if __name__ == "__main__":
    main()
