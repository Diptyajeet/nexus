import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.redis import get_redis


async def _database() -> dict[str, Any]:
    async with SessionLocal() as db:
        version = await db.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname='vector'")
        )
    return {"ok": version is not None, "detail": f"pgvector {version or 'missing'}"}


async def _redis() -> dict[str, Any]:
    await get_redis().ping()
    return {"ok": True, "detail": "Connected"}


async def _ollama() -> dict[str, Any]:
    settings = get_settings()
    if settings.provider == "fake":
        return {"ok": True, "detail": "Fake provider in use, no model needed"}
    async with httpx.AsyncClient(base_url=settings.ollama_base_url, timeout=3) as client:
        tags, running = await asyncio.gather(client.get("/api/tags"), client.get("/api/ps"))
    installed = {m["name"].removesuffix(":latest") for m in tags.json()["models"]}
    missing = [m for m in (settings.chat_model, settings.embedding_model) if m not in installed]
    if settings.chat_model in missing and settings.fallback_chat_model in installed:
        missing.remove(settings.chat_model)
    loaded = [
        {
            "name": m["name"],
            "gpu_percent": round(100 * m.get("size_vram", 0) / m["size"]) if m.get("size") else 0,
        }
        for m in running.json()["models"]
    ]
    detail = f"Missing models: {', '.join(missing)}" if missing else "Models installed"
    return {"ok": not missing, "detail": detail, "loaded": loaded}


async def _check(probe: Callable[[], Awaitable[dict[str, Any]]]) -> dict[str, Any]:
    try:
        return await asyncio.wait_for(probe(), 5)
    except Exception:
        return {"ok": False, "detail": "Not reachable"}


async def health_report() -> dict[str, Any]:
    database, redis, ollama = await asyncio.gather(
        _check(_database), _check(_redis), _check(_ollama)
    )
    return {
        "ok": database["ok"] and redis["ok"] and ollama["ok"],
        "database": database,
        "redis": redis,
        "ollama": ollama,
    }
