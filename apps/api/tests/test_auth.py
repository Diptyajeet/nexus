import uuid

import httpx
from sqlalchemy import select

from app.core.auth import COOKIE, hash_token
from app.core.db import SessionLocal
from app.models import Session, User
from tests.conftest import PASSWORD, NewUser


def creds(email: str | None = None, password: str = PASSWORD) -> dict[str, str]:
    return {"email": email or f"{uuid.uuid4().hex}@example.com", "password": password}


async def test_signup_login_logout(anon: httpx.AsyncClient) -> None:
    body = creds()
    assert (await anon.get("/api/auth/me")).status_code == 401
    res = await anon.post("/api/auth/signup", json=body)
    assert res.status_code == 201
    cookie = res.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert (await anon.get("/api/auth/me")).json()["email"] == body["email"]

    token = anon.cookies[COOKIE]
    assert (await anon.post("/api/auth/logout")).status_code == 204
    # The old token must stop working on the server, not only disappear from the browser.
    res = await anon.get("/api/auth/me", headers={"Cookie": f"{COOKIE}={token}"})
    assert res.status_code == 401
    assert (await anon.post("/api/auth/login", json=body)).status_code == 200


async def test_secrets_are_stored_hashed(anon: httpx.AsyncClient) -> None:
    body = creds()
    await anon.post("/api/auth/signup", json=body)
    token = anon.cookies[COOKIE]
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == body["email"]))
        assert user
        assert user.password_hash.startswith("$argon2id$")
        hashes = (await db.scalars(select(Session.token_hash))).all()
    assert hash_token(token) in hashes
    assert token not in hashes


async def test_bad_logins_and_duplicates(anon: httpx.AsyncClient) -> None:
    body = creds()
    await anon.post("/api/auth/signup", json=body)
    assert (await anon.post("/api/auth/signup", json=body)).status_code == 409
    wrong = await anon.post("/api/auth/login", json={**body, "password": "wrong password"})
    unknown = await anon.post("/api/auth/login", json=creds())
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_login_is_rate_limited(anon: httpx.AsyncClient) -> None:
    body = creds()
    codes = [(await anon.post("/api/auth/login", json=body)).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]


async def test_health(new_user: NewUser, anon: httpx.AsyncClient) -> None:
    report = (await anon.get("/api/health")).json()
    assert report["ok"] is True
    assert report["database"]["detail"].startswith("pgvector")
