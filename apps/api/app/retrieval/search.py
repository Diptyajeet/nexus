import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.providers import get_embedder
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.rerank import rerank_scores

Mode = Literal["vector", "hybrid", "hybrid_rerank"]


@dataclass
class Hit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    page: int
    heading: str | None
    text: str
    token_count: int


@dataclass
class SearchResult:
    hits: list[Hit]
    best_similarity: float

    @property
    def relevant(self) -> bool:
        return bool(self.hits) and self.best_similarity >= similarity_threshold()


def similarity_threshold() -> float:
    settings = get_settings()
    # The fake embeddings only measure shared words, so they need their own scale.
    return 0.12 if settings.provider == "fake" else settings.min_similarity


# Filtering by user happens after the HNSW index is read, so a plain scan can return too few
# rows. The iterative scan keeps reading until it has enough.
_VECTOR = text("""
    SELECT id, embedding <=> CAST(:embedding AS vector) AS dist
    FROM chunks
    WHERE user_id = :user_id AND embedding_model = :model
    ORDER BY dist
    LIMIT :n
""")

# Terms are joined with OR: with AND, a full-sentence question often matches nothing.
# Equal scores are ordered by content, not by random id, so the same library ranks the same way.
_KEYWORD = text("""
    WITH q AS (
      SELECT replace(plainto_tsquery('english', :query)::text, '&', '|')::tsquery AS ts
    )
    SELECT c.id
    FROM chunks c, q
    WHERE c.user_id = :user_id AND c.tsv @@ q.ts
    ORDER BY ts_rank_cd(c.tsv, q.ts) DESC, c.ordinal, c.text
    LIMIT :n
""")

_LOAD = text("""
    SELECT c.id AS chunk_id, c.document_id, d.title, c.page_start AS page, c.heading, c.text,
           c.token_count
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE c.id = ANY(:ids) AND c.user_id = :user_id
""")


async def search(
    db: AsyncSession, user_id: uuid.UUID, query: str, mode: Mode | None = None
) -> SearchResult:
    settings = get_settings()
    if mode is None:
        mode = "hybrid_rerank" if settings.rerank and settings.provider != "fake" else "hybrid"
    embedder = get_embedder()
    [embedding] = await embedder.embed([query])

    await db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    await db.execute(text("SET LOCAL hnsw.ef_search = 100"))
    vector_rows = (
        await db.execute(
            _VECTOR,
            {
                "embedding": str(embedding),
                "user_id": user_id,
                "model": embedder.model,
                "n": settings.candidates,
            },
        )
    ).all()
    if not vector_rows:
        return SearchResult([], 0.0)
    rankings = [[row.id for row in vector_rows]]
    if mode != "vector":
        keyword_rows = await db.execute(
            _KEYWORD, {"query": query, "user_id": user_id, "n": settings.candidates}
        )
        rankings.append([row.id for row in keyword_rows])

    ids = reciprocal_rank_fusion(rankings)[: settings.fused]
    rows = (await db.execute(_LOAD, {"ids": ids, "user_id": user_id})).all()
    by_id = {row.chunk_id: Hit(**row._mapping) for row in rows}
    hits = [by_id[i] for i in ids if i in by_id]

    if mode == "hybrid_rerank":
        scores = await rerank_scores(query, [hit.text for hit in hits])
        if scores:
            order = sorted(range(len(hits)), key=lambda i: -scores[i])
            hits = [hits[i] for i in order]
    return SearchResult(_within_budget(hits), 1 - vector_rows[0].dist)


def _within_budget(hits: list[Hit]) -> list[Hit]:
    settings = get_settings()
    kept: list[Hit] = []
    used = 0
    for hit in hits:
        if len(kept) == settings.keep:
            break
        if used + hit.token_count <= settings.source_token_budget:
            kept.append(hit)
            used += hit.token_count
    return kept
