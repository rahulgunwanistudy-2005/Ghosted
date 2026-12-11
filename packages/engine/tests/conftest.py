from __future__ import annotations

import os
from collections.abc import AsyncIterator
from email.message import EmailMessage
from email.utils import format_datetime

import pytest
from ghosted_engine.store.db import make_engine, make_sessionmaker
from ghosted_engine.store.models import Base
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

TEST_DB = os.environ.get("GHOSTED_DATABASE_URL", "postgresql+asyncpg://localhost/ghosted_test")


@pytest.fixture(scope="session")
async def sm() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = make_engine(TEST_DB)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
    except OSError as exc:
        pytest.skip(f"Postgres not reachable at {TEST_DB}: {exc}")
    yield make_sessionmaker(engine)
    await engine.dispose()


def build_mime(
    *,
    sender: str = "Priya <priya@northwind-signals.example>",
    to: str = "buyer+abc123def456@fernhollow.example",
    subject: str = "Re: your demo request",
    body: str = "Hi Maya, happy to show you around. Does Tuesday work?",
    headers: dict[str, str] | None = None,
    date: object = None,
) -> bytes:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = sender, to, subject
    m["Message-ID"] = "<t1@northwind-signals.example>"
    if date is not None:
        m["Date"] = format_datetime(date)  # type: ignore[arg-type]
    for k, v in (headers or {}).items():
        m[k] = v
    m.set_content(body)
    return m.as_bytes()


@pytest.fixture
def mime() -> object:
    return build_mime
