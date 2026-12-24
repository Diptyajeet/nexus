from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from app.core.auth import CurrentUser, Db

router = APIRouter(tags=["analytics"])


class Topic(BaseModel):
    name: str
    kind: str
    passages: int


class Day(BaseModel):
    day: date
    reviews: int
    remembered: int


class Analytics(BaseModel):
    documents: int
    pages: int
    passages: int
    failed: int
    questions: int
    not_found: int
    topics: list[Topic]
    cards: int
    due: int
    learned: int
    days: list[Day]
    # Newest last.
    retrieval_ms: list[int]


_TOTALS = text("""
    SELECT
      (SELECT count(*) FROM documents WHERE user_id = :u AND status = 'ready') AS documents,
      (SELECT coalesce(sum(page_count), 0) FROM documents
        WHERE user_id = :u AND status = 'ready') AS pages,
      (SELECT count(*) FROM documents WHERE user_id = :u AND status = 'failed') AS failed,
      (SELECT count(*) FROM chunks WHERE user_id = :u) AS passages,
      (SELECT count(*) FROM messages m JOIN conversations c ON c.id = m.conversation_id
        WHERE c.user_id = :u AND m.role = 'assistant') AS questions,
      (SELECT count(*) FROM messages m JOIN conversations c ON c.id = m.conversation_id
        WHERE c.user_id = :u AND m.status = 'not_found') AS not_found,
      (SELECT count(*) FROM flashcards WHERE user_id = :u) AS cards,
      (SELECT count(*) FROM flashcards WHERE user_id = :u AND due_at <= now()) AS due,
      (SELECT count(*) FROM flashcards WHERE user_id = :u AND interval_days >= 21) AS learned
""")
_TOPICS = text("""
    SELECT e.name, e.kind, count(*) AS passages
    FROM entities e JOIN entity_mentions m ON m.entity_id = e.id
    WHERE e.user_id = :u
    GROUP BY e.id
    ORDER BY passages DESC, e.name
    LIMIT 10
""")
_DAYS = text("""
    SELECT d::date AS day, count(r.id) AS reviews,
           count(r.id) FILTER (WHERE r.grade <> 'again') AS remembered
    FROM generate_series(current_date - 13, current_date, interval '1 day') d
    LEFT JOIN reviews r ON r.user_id = :u AND r.created_at::date = d::date
    GROUP BY d
    ORDER BY d
""")
_RETRIEVAL = text("""
    SELECT m.retrieval_ms
    FROM messages m JOIN conversations c ON c.id = m.conversation_id
    WHERE c.user_id = :u AND m.retrieval_ms IS NOT NULL
    ORDER BY m.created_at DESC
    LIMIT 50
""")


@router.get("/analytics")
async def analytics(user: CurrentUser, db: Db) -> Analytics:
    who = {"u": user.id}
    totals = (await db.execute(_TOTALS, who)).one()
    topics = (await db.execute(_TOPICS, who)).all()
    days = (await db.execute(_DAYS, who)).all()
    times = (await db.scalars(_RETRIEVAL, who)).all()
    return Analytics(
        **totals._mapping,
        topics=[Topic(**t._mapping) for t in topics],
        days=[Day(**d._mapping) for d in days],
        retrieval_ms=list(reversed(times)),
    )
