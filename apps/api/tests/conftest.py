"""Tests run against a real Postgres with pgvector and a real Redis, with fake models.

Each pytest-xdist worker gets its own database and Redis index, so tests can run in parallel.
"""

import asyncio
import os
import tempfile
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable

import asyncpg
import pytest

_worker = os.environ.get("PYTEST_XDIST_WORKER", "gw0")
_admin = os.environ.get("TEST_DATABASE_URL", "postgresql://nexus:nexus@127.0.0.1:5432/nexus")
_name = f"nexus_test_{_worker}"
_server = _admin.rsplit("/", 1)[0]
os.environ["DATABASE_URL"] = f"{_server}/{_name}".replace("postgresql://", "postgresql+asyncpg://")
os.environ["REDIS_URL"] = (
    os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379") + f"/{int(_worker[2:]) % 14 + 1}"
)
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="nexus-test-")
os.environ["PROVIDER"] = "fake"
os.environ["CHAT_LIMIT_PER_MINUTE"] = "1000"


async def _recreate() -> None:
    db = await asyncpg.connect(_admin)
    await db.execute(f'DROP DATABASE IF EXISTS "{_name}" WITH (FORCE)')
    await db.execute(f'CREATE DATABASE "{_name}"')
    await db.close()


asyncio.run(_recreate())

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

command.upgrade(Config("alembic.ini"), "head")

import httpx  # noqa: E402

from app.core.redis import get_redis  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = "correct horse battery"


@pytest.fixture(autouse=True)
async def _clean_redis() -> None:
    await get_redis().flushdb()


@pytest.fixture
async def anon() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


NewUser = Callable[[], Awaitable[httpx.AsyncClient]]


@pytest.fixture
async def new_user() -> AsyncIterator[NewUser]:
    clients: list[httpx.AsyncClient] = []

    async def make() -> httpx.AsyncClient:
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        clients.append(client)
        email = f"{uuid.uuid4().hex}@example.com"
        res = await client.post("/api/auth/signup", json={"email": email, "password": PASSWORD})
        assert res.status_code == 201, res.text
        return client

    yield make
    for client in clients:
        await client.aclose()
