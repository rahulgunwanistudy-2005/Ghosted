"""Magic-link sign-in. No passwords are stored."""

from __future__ import annotations

import secrets
from datetime import timedelta

import structlog
from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import RedirectResponse
from ghosted_engine.clock import utcnow
from ghosted_engine.errors import ExternalCallError
from ghosted_engine.shop.transport import OutboundMail, ResendTransport
from ghosted_engine.store.models import AuthToken, Org, User
from sqlalchemy import select, update

from ghosted_api.deps import (
    SESSION_COOKIE,
    MaybeUserDep,
    SessionDep,
    SettingsDep,
    UserDep,
    hash_token,
)
from ghosted_api.schemas import MagicLinkIn, MagicLinkOut, MeOut

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = structlog.get_logger(__name__)
LOGIN_TTL = timedelta(minutes=20)
SESSION_TTL = timedelta(days=14)


@router.post("/magic")
async def magic(body: MagicLinkIn, session: SessionDep, settings: SettingsDep) -> MagicLinkOut:
    email = str(body.email).lower()
    async with session.begin():
        user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None:
            org = Org(name=email.split("@")[1])
            session.add(org)
            await session.flush()
            user = User(org_id=org.id, email=email)
            session.add(user)
            await session.flush()
        token = secrets.token_urlsafe(32)
        session.add(
            AuthToken(
                user_id=user.id,
                token_hash=hash_token(token),
                purpose="login",
                expires_at=utcnow() + LOGIN_TTL,
            )
        )
    link = f"{settings.public_base_url.rstrip('/')}/api/auth/callback?token={token}"
    key = settings.resend_api_key.get_secret_value()
    if key and settings.resend_from:
        try:
            await ResendTransport(key).send(
                OutboundMail(
                    from_addr=settings.resend_from,
                    from_name="Ghosted",
                    to=email,
                    subject="Your Ghosted sign-in link",
                    body=f"Sign in to Ghosted (valid for 20 minutes):\n\n{link}\n\n"
                    "If you did not ask for this, ignore this email.",
                )
            )
        except ExternalCallError as exc:
            raise HTTPException(
                502, "Could not send the sign-in email. Try again shortly."
            ) from exc
        return MagicLinkOut(sent=True)
    if settings.env != "development":
        raise HTTPException(503, "Email sign-in is not configured on this server.")
    log.info("auth.dev_link", email=email)
    return MagicLinkOut(sent=False, dev_link=link)


@router.get("/callback")
async def callback(token: str, session: SessionDep, settings: SettingsDep) -> Response:
    async with session.begin():
        row = (
            await session.execute(
                update(AuthToken)
                .where(
                    AuthToken.token_hash == hash_token(token),
                    AuthToken.purpose == "login",
                    AuthToken.used_at.is_(None),
                    AuthToken.expires_at > utcnow(),
                )
                .values(used_at=utcnow())
                .returning(AuthToken.user_id)
            )
        ).scalar_one_or_none()
        if row is None:
            return RedirectResponse(
                f"{settings.web_base_url}/signin?error=expired", status_code=303
            )
        session_token = secrets.token_urlsafe(32)
        session.add(
            AuthToken(
                user_id=row,
                token_hash=hash_token(session_token),
                purpose="session",
                expires_at=utcnow() + SESSION_TTL,
            )
        )
    resp = RedirectResponse(f"{settings.web_base_url}/app", status_code=303)
    resp.set_cookie(
        SESSION_COOKIE,
        session_token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.env == "production",
        path="/",
    )
    return resp


@router.post("/logout")
async def logout(session: SessionDep, user: MaybeUserDep, response: Response) -> dict[str, bool]:
    if user is not None:
        async with session.begin():
            await session.execute(
                update(AuthToken)
                .where(AuthToken.user_id == user.id, AuthToken.purpose == "session")
                .values(expires_at=utcnow())
            )
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
async def me(user: UserDep) -> MeOut:
    return MeOut(email=user.email, org_id=user.org_id)
