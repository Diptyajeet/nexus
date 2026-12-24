import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Cookie, Depends, HTTPException, Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.models import Session, User

COOKIE = "nexus_session"
_hasher = PasswordHasher()
# Verified when the email is unknown, so both cases take about the same time.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored: str | None) -> bool:
    try:
        ok = _hasher.verify(stored or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return ok and stored is not None


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def start_session(db: AsyncSession, user: User, response: Response) -> None:
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    lifetime = timedelta(days=settings.session_days)
    await db.execute(
        delete(Session).where(Session.user_id == user.id, Session.expires_at < datetime.now(UTC))
    )
    db.add(
        Session(
            user_id=user.id, token_hash=hash_token(token), expires_at=datetime.now(UTC) + lifetime
        )
    )
    await db.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


async def current_user(
    db: Annotated[AsyncSession, Depends(get_db)],
    nexus_session: Annotated[str | None, Cookie()] = None,
) -> User:
    if nexus_session:
        user = await db.scalar(
            select(User)
            .join(Session, Session.user_id == User.id)
            .where(
                Session.token_hash == hash_token(nexus_session),
                Session.expires_at > datetime.now(UTC),
            )
        )
        if user:
            return user
    raise HTTPException(401, "Sign in to continue.")


CurrentUser = Annotated[User, Depends(current_user)]
Db = Annotated[AsyncSession, Depends(get_db)]
