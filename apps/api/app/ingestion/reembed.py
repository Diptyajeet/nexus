"""Re-embed every chunk after changing EMBEDDING_MODEL.

Run: docker compose exec api python -m app.ingestion.reembed
Search only reads vectors from the current model, so a partial run is safe to continue.
"""

import asyncio

from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.ingestion.service import BATCH, embedding_text
from app.models import Chunk
from app.providers import get_embedder


async def reembed() -> int:
    embedder = get_embedder()
    stale = Chunk.embedding_model != embedder.model
    done = 0
    async with SessionLocal() as db:
        total = await db.scalar(select(func.count()).select_from(Chunk).where(stale))
        while chunks := (await db.scalars(select(Chunk).where(stale).limit(BATCH))).all():
            vectors = await embedder.embed([embedding_text(c) for c in chunks])
            for chunk, vector in zip(chunks, vectors, strict=True):
                chunk.embedding, chunk.embedding_model = vector, embedder.model
            await db.commit()
            done += len(chunks)
            print(f"{done}/{total}")
    return done


if __name__ == "__main__":
    print(f"Re-embedded {asyncio.run(reembed())} chunks.")
