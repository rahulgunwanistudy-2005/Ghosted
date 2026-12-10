"""FastAPI app factory. With GHOSTED_EMBEDDED_WORKER=true the job runner lives in this
process (ADR 0003), which keeps the free-tier deployment to one container."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from ghosted_engine.config import Settings, get_settings
from ghosted_engine.shop.runner import Runner, build_engine

from ghosted_api.routes import auth, domains, inbound, lab, public, shops, trust

log = structlog.get_logger(__name__)
RATE_LIMITS: dict[str, tuple[int, float]] = {
    "/api/lab/shops": (10, 3600.0),
    "/api/public-check": (30, 3600.0),
    "/api/auth/magic": (5, 900.0),
}


class IpRateLimiter:
    """Per-process sliding window. Enough for one container; abuse beyond it is a hosting matter."""

    def __init__(self) -> None:
        self.hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def allow(self, ip: str, path: str, limit: int, window: float) -> bool:
        now = time.monotonic()
        q = self.hits[(ip, path)]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine, db = build_engine(settings)
        app.state.engine = engine
        app.state.settings = settings
        app.state.runner = None
        task: asyncio.Task[None] | None = None
        if settings.embedded_worker:
            runner = Runner(engine)
            app.state.runner = runner
            task = asyncio.create_task(runner.run())
        try:
            yield
        finally:
            if task is not None and app.state.runner is not None:
                await app.state.runner.stop()
                await asyncio.wait_for(task, timeout=40)
            await engine.browsers.close()
            await db.dispose()

    app = FastAPI(title="Ghosted API", lifespan=lifespan, docs_url="/api/docs", redoc_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.web_base_url],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Last-Event-ID"],
    )
    limiter = IpRateLimiter()

    @app.middleware("http")
    async def rate_limit(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rule = RATE_LIMITS.get(request.url.path)
        if rule and request.method == "POST":
            ip = request.headers.get("CF-Connecting-IP") or (
                request.client.host if request.client else "unknown"
            )
            if not limiter.allow(ip, request.url.path, *rule):
                return JSONResponse(
                    {"detail": "Too many requests. Try again later."}, status_code=429
                )
        return await call_next(request)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    for module in (auth, public, lab, shops, domains, inbound, trust):
        app.include_router(module.router)
    return app
