from __future__ import annotations

import os
from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from ghosted_api.app import create_app
from ghosted_engine.config import Settings
from ghosted_engine.store.db import make_engine
from ghosted_engine.store.models import Base
from pydantic import SecretStr

TEST_DB = os.environ.get("GHOSTED_DATABASE_URL", "postgresql+asyncpg://localhost/ghosted_test")
SECRET = "test-hmac-secret"


@pytest.fixture(scope="session")
async def app() -> AsyncIterator[FastAPI]:
    engine = make_engine(TEST_DB)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
    except OSError as exc:
        pytest.skip(f"Postgres not reachable: {exc}")
    await engine.dispose()
    settings = Settings(
        database_url=TEST_DB,
        embedded_worker=False,
        inbound_hmac_secret=SecretStr(SECRET),
        llm_chain="ollama",
        env="development",
        _env_file=None,  # type: ignore[call-arg]
    )
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
