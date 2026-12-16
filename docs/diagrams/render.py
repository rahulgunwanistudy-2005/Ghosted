"""Renders the Mermaid blocks of a Markdown file to standalone SVGs, locally (no web service).

uv run python docs/diagrams/render.py docs/architecture.md docs/diagrams components,shop-lifecycle,door-run-sequence apps/web/node_modules/mermaid/dist/mermaid.min.js
"""

import asyncio
import re
import sys
from pathlib import Path
from playwright.async_api import async_playwright

src = Path(sys.argv[1]).read_text()
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
blocks = re.findall(r"```mermaid\n(.*?)```", src, re.S)
names = sys.argv[3].split(",")
js = Path(sys.argv[4]).read_text()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page()
        await pg.set_content("<html><body></body></html>")
        await pg.add_script_tag(content=js)
        await pg.evaluate(
            "mermaid.initialize({startOnLoad:false, theme:'neutral', fontFamily:'IBM Plex Sans, sans-serif'})"
        )
        for code, name in zip(blocks, names):
            try:
                svg = await pg.evaluate(
                    "async (c) => (await mermaid.render('d'+Math.random().toString(36).slice(2), c)).svg",
                    code,
                )
                svg = re.sub(r"<br\\s*>", "<br/>", svg)  # standalone SVG must be XHTML
                (out / f"{name}.svg").write_text(svg)
                print("ok", name, len(svg))
            except Exception as e:
                print("FAIL", name, str(e)[:300])
        await b.close()


asyncio.run(main())
