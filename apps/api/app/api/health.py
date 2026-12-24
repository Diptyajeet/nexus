from typing import Any

from fastapi import APIRouter

from app.core.health import health_report

router = APIRouter(tags=["health"])


@router.get("/live")
async def live() -> dict[str, bool]:
    return {"ok": True}


@router.get("/health")
async def health() -> dict[str, Any]:
    return await health_report()
