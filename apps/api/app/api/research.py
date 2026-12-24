import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.api.conversations import Question
from app.core.auth import CurrentUser, Db
from app.core.config import get_settings
from app.core.ratelimit import rate_limit
from app.models import Document, ResearchRun
from app.workers.queue import enqueue

router = APIRouter(prefix="/research", tags=["research"])


class RunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question: str
    status: str
    created_at: datetime


class RunOut(RunSummary):
    steps: list[dict[str, Any]]
    report: str
    sources: list[dict[str, Any]]
    error: str | None
    latency_ms: int | None
    time_limit_s: int = 0


async def _owned(db: Db, user: CurrentUser, run_id: uuid.UUID) -> ResearchRun:
    run = await db.scalar(
        select(ResearchRun).where(ResearchRun.id == run_id, ResearchRun.user_id == user.id)
    )
    if run is None:
        raise HTTPException(404, "Research not found.")
    return run


@router.get("")
async def list_runs(user: CurrentUser, db: Db) -> list[RunSummary]:
    rows = await db.scalars(
        select(ResearchRun)
        .where(ResearchRun.user_id == user.id)
        .order_by(ResearchRun.created_at.desc())
        .limit(50)
    )
    return [RunSummary.model_validate(r) for r in rows]


@router.post("", status_code=202)
async def start(body: Question, user: CurrentUser, db: Db) -> RunSummary:
    await rate_limit("chat", str(user.id), get_settings().chat_limit_per_minute, 60)
    active = await db.scalar(
        select(ResearchRun.id).where(
            ResearchRun.user_id == user.id, ResearchRun.status.in_(["queued", "running"])
        )
    )
    if active:
        raise HTTPException(409, "Research is already running. Stop it or wait for it to finish.")
    run = ResearchRun(user_id=user.id, question=body.content)
    db.add(run)
    await db.commit()
    await enqueue("run_research", run.id)
    return RunSummary.model_validate(run)


@router.get("/{run_id}")
async def detail(run_id: uuid.UUID, user: CurrentUser, db: Db) -> RunOut:
    run = await _owned(db, user, run_id)
    out = RunOut.model_validate(run)
    out.time_limit_s = get_settings().research_time_limit_s
    ids = [uuid.UUID(s["document_id"]) for s in run.sources]
    kept = {str(i) for i in await db.scalars(select(Document.id).where(Document.id.in_(ids)))}
    out.sources = [
        s if s["document_id"] in kept else {**s, "document_id": None, "chunk_id": None}
        for s in run.sources
    ]
    return out


@router.post("/{run_id}/cancel", status_code=202)
async def cancel(run_id: uuid.UUID, user: CurrentUser, db: Db) -> RunSummary:
    run = await _owned(db, user, run_id)
    if run.status == "queued":
        run.status = "cancelled"
    run.cancel_requested = True
    await db.commit()
    return RunSummary.model_validate(run)


@router.delete("/{run_id}", status_code=204)
async def remove(run_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    await db.delete(await _owned(db, user, run_id))
    await db.commit()
