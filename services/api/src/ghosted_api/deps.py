"""Request-scoped dependencies: settings, DB session, the engine, the signed-in user."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from ghosted_engine.clock import utcnow
from ghosted_engine.config import Settings
from ghosted_engine.shop.context import Engine
from ghosted_engine.shop.runner import Runner
from ghosted_engine.store.models import AuthToken, Shop, User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

SESSION_COOKIE = "ghosted_session"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def get_engine(request: Request) -> Engine:
    engine: Engine = request.app.state.engine
    return engine


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_runner(request: Request) -> Runner | None:
    runner: Runner | None = request.app.state.runner
    return runner


async def get_session(
    engine: Annotated[Engine, Depends(get_engine)],
) -> AsyncIterator[AsyncSession]:
    async with engine.sm() as session:
        yield session


async def current_user_optional(
    request: Request, session: Annotated[AsyncSession, Depends(get_session)]
) -> User | None:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        return None
    async with session.begin():
        row = (
            await session.execute(
                select(User)
                .join(AuthToken, AuthToken.user_id == User.id)
                .where(
                    AuthToken.token_hash == hash_token(raw),
                    AuthToken.purpose == "session",
                    AuthToken.expires_at > utcnow(),
                )
            )
        ).scalar_one_or_none()
    return row


async def current_user(user: Annotated[User | None, Depends(current_user_optional)]) -> User:
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


async def shop_for(
    shop_id: uuid.UUID,
    session: AsyncSession,
    user: User | None,
    *,
    lock: bool = False,
) -> Shop:
    """Lab shops are reachable by their unguessable id (fictional data only).
    Real shops only by members of the owning organisation."""
    stmt = select(Shop).where(Shop.id == shop_id)
    if lock:
        stmt = stmt.with_for_update()
    shop = (await session.execute(stmt)).scalar_one_or_none()
    if shop is None:
        raise HTTPException(404, "No such shop.")
    if shop.mode == "real" and (user is None or user.org_id != shop.org_id):
        raise HTTPException(404, "No such shop.")
    return shop


def actor(user: User | None) -> str:
    return user.email if user else "lab-visitor"


SessionDep = Annotated[AsyncSession, Depends(get_session)]
EngineDep = Annotated[Engine, Depends(get_engine)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
UserDep = Annotated[User, Depends(current_user)]
MaybeUserDep = Annotated[User | None, Depends(current_user_optional)]
RunnerDep = Annotated[Runner | None, Depends(get_runner)]
