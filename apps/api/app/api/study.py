import uuid
from datetime import datetime
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.documents import owned
from app.core.auth import CurrentUser, Db
from app.core.config import get_settings
from app.core.ratelimit import rate_limit
from app.models import Chunk, Document, Flashcard, Review, Summary, SummaryPoint, Task
from app.study.export import to_markdown
from app.study.schedule import Grade, State, due_after, review
from app.workers.tasks import start_task

router = APIRouter(tags=["study"])


async def _now(db: Db) -> datetime:
    """The database clock, which also stamps new cards. Two clocks could disagree on what is due."""
    return (await db.execute(select(func.now()))).scalar_one()


class SourceRef(BaseModel):
    document_id: uuid.UUID
    document_title: str
    page: int
    quoted_text: str


class TaskOut(BaseModel):
    kind: str
    status: str
    error: str | None
    done: int
    total: int


class PointOut(BaseModel):
    text: str
    source: SourceRef


class CardOut(BaseModel):
    id: uuid.UUID
    question: str
    answer: str
    due_at: datetime
    interval_days: float
    repetitions: int
    source: SourceRef


class StudyOut(BaseModel):
    tasks: list[TaskOut]
    overview: str | None
    points: list[PointOut]
    cards: list[CardOut]


class DueOut(BaseModel):
    due: list[CardOut]
    due_count: int
    total: int
    next_due_at: datetime | None


class GradeIn(BaseModel):
    grade: Grade


def _source(chunk: Chunk, title: str) -> SourceRef:
    return SourceRef(
        document_id=chunk.document_id,
        document_title=title,
        page=chunk.page_start,
        quoted_text=chunk.text,
    )


def _card(card: Flashcard, chunk: Chunk, title: str) -> CardOut:
    return CardOut(
        id=card.id,
        question=card.question,
        answer=card.answer,
        due_at=card.due_at,
        interval_days=card.interval_days,
        repetitions=card.repetitions,
        source=_source(chunk, title),
    )


@router.get("/documents/{document_id}/study")
async def study(document_id: uuid.UUID, user: CurrentUser, db: Db) -> StudyOut:
    document = await owned(db, user, document_id)
    tasks = await db.scalars(select(Task).where(Task.document_id == document.id))
    summary = await db.scalar(select(Summary).where(Summary.document_id == document.id))
    points = (
        await db.execute(
            select(SummaryPoint, Chunk)
            .join(Chunk, Chunk.id == SummaryPoint.chunk_id)
            .where(SummaryPoint.summary_id == (summary.id if summary else None))
            .order_by(SummaryPoint.ordinal)
        )
    ).all()
    cards = await db.execute(
        select(Flashcard, Chunk)
        .join(Chunk, Chunk.id == Flashcard.chunk_id)
        .where(Flashcard.document_id == document.id)
        .order_by(Flashcard.created_at)
    )
    return StudyOut(
        tasks=[
            TaskOut(kind=t.kind, status=t.status, error=t.error, done=t.done, total=t.total)
            for t in tasks
        ],
        overview=summary.overview if summary else None,
        points=[PointOut(text=p.text, source=_source(c, document.title)) for p, c in points],
        cards=[_card(f, c, document.title) for f, c in cards],
    )


@router.post("/documents/{document_id}/study/{kind}", status_code=202)
async def generate(
    document_id: uuid.UUID, kind: Literal["summary", "flashcards"], user: CurrentUser, db: Db
) -> TaskOut:
    document = await owned(db, user, document_id)
    if document.status != "ready":
        raise HTTPException(409, "This document is not ready yet.")
    await rate_limit("chat", str(user.id), get_settings().chat_limit_per_minute, 60)
    task = await start_task(db, document, kind)
    return TaskOut(kind=kind, status=task.status, error=None, done=0, total=0)


@router.get("/documents/{document_id}/export.md")
async def export(document_id: uuid.UUID, user: CurrentUser, db: Db) -> Response:
    document = await owned(db, user, document_id)
    notes = await study(document_id, user, db)
    rows = await db.execute(
        select(Flashcard, Chunk.page_start)
        .join(Chunk, Chunk.id == Flashcard.chunk_id)
        .where(Flashcard.document_id == document.id)
        .order_by(Flashcard.created_at)
    )
    text = to_markdown(
        document.title,
        notes.overview,
        [(p.text, p.source.page) for p in notes.points],
        [(card, page) for card, page in rows],
    )
    name = quote(f"{document.title} - notes.md".replace("\r", "").replace("\n", ""))
    return Response(
        text,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"},
    )


@router.get("/flashcards/due")
async def due(user: CurrentUser, db: Db) -> DueOut:
    now = await _now(db)
    mine = Flashcard.user_id == user.id
    rows = await db.execute(
        select(Flashcard, Chunk, Document.title)
        .join(Chunk, Chunk.id == Flashcard.chunk_id)
        .join(Document, Document.id == Flashcard.document_id)
        .where(mine, Flashcard.due_at <= now)
        .order_by(Flashcard.due_at)
        .limit(50)
    )
    counts = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(Flashcard.due_at <= now),
                func.min(Flashcard.due_at).filter(Flashcard.due_at > now),
            ).where(mine)
        )
    ).one()
    return DueOut(
        due=[_card(f, c, title) for f, c, title in rows],
        total=counts[0],
        due_count=counts[1],
        next_due_at=counts[2],
    )


async def _owned_card(db: Db, user: CurrentUser, card_id: uuid.UUID) -> Flashcard:
    card = await db.scalar(
        select(Flashcard)
        .where(Flashcard.id == card_id, Flashcard.user_id == user.id)
        .with_for_update()
    )
    if card is None:
        raise HTTPException(404, "Flashcard not found.")
    return card


@router.post("/flashcards/{card_id}/review")
async def grade(card_id: uuid.UUID, body: GradeIn, user: CurrentUser, db: Db) -> dict[str, object]:
    card = await _owned_card(db, user, card_id)
    now = await _now(db)
    state = review(State(card.interval_days, card.ease, card.repetitions, card.lapses), body.grade)
    card.interval_days, card.ease = state.interval_days, state.ease
    card.repetitions, card.lapses = state.repetitions, state.lapses
    card.last_reviewed_at, card.due_at = now, due_after(state, now)
    db.add(Review(user_id=user.id, flashcard_id=card.id, grade=body.grade))
    await db.commit()
    return {"due_at": card.due_at, "interval_days": card.interval_days}


@router.delete("/flashcards/{card_id}", status_code=204)
async def remove_card(card_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    await db.delete(await _owned_card(db, user, card_id))
    await db.commit()
