"""Standalone worker, for when the API runs with GHOSTED_EMBEDDED_WORKER=false."""

from __future__ import annotations

import asyncio
import signal

from ghosted_engine.config import get_settings
from ghosted_engine.shop.runner import Runner, build_engine


async def _run() -> None:
    engine, db = build_engine(get_settings())
    runner = Runner(engine)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, lambda: asyncio.ensure_future(runner.stop()))
    try:
        await runner.run()
    finally:
        await engine.browsers.close()
        await db.dispose()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
