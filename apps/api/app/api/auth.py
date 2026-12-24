import uuid
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.core.auth import (
    COOKIE,
    CurrentUser,
    Db,
    hash_password,
    hash_token,
    start_session,
    verify_password,
)
from app.core.config import get_settings
from app.core.ratelimit import rate_limit
from app.models import Session, User

router = APIRouter(prefix="/auth", tags=["auth"])


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str


async def _limit(request: Request, email: str) -> None:
    limit = get_settings().login_limit_per_5min
    peer = request.client.host if request.client else "unknown"
    await rate_limit("login", email, limit, 300)
    # Requests share the web container's address, so this limit is much wider.
    await rate_limit("login-peer", peer, limit * 20, 300)


@router.post("/signup", status_code=201)
async def signup(body: Credentials, request: Request, response: Response, db: Db) -> UserOut:
    email = body.email.lower()
    await _limit(request, email)
    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as error:
        raise HTTPException(409, "An account with this email already exists.") from error
    await start_session(db, user, response)
    return UserOut(id=user.id, email=user.email)


@router.post("/login")
async def login(body: Credentials, request: Request, response: Response, db: Db) -> UserOut:
    email = body.email.lower()
    await _limit(request, email)
    user = await db.scalar(select(User).where(User.email == email))
    if not verify_password(body.password, user.password_hash if user else None) or not user:
        raise HTTPException(401, "Email or password is incorrect.")
    await start_session(db, user, response)
    return UserOut(id=user.id, email=user.email)


@router.post("/logout", status_code=204)
async def logout(
    response: Response, db: Db, nexus_session: Annotated[str | None, Cookie()] = None
) -> None:
    if nexus_session:
        await db.execute(delete(Session).where(Session.token_hash == hash_token(nexus_session)))
        await db.commit()
    response.delete_cookie(COOKIE, path="/")


@router.get("/me")
async def me(user: CurrentUser) -> UserOut:
    return UserOut(id=user.id, email=user.email)
