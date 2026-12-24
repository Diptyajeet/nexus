import hashlib
import logging
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.ingestion.chunk import ChunkDraft, chunk_blocks
from app.ingestion.extract import ExtractError, detect_mime, extract
from app.models import Chunk, Document
from app.providers import get_embedder

log = logging.getLogger(__name__)
BATCH = 32


class TooLargeError(Exception):
    pass


async def save_upload(
    db: AsyncSession, user_id: uuid.UUID, filename: str, body: AsyncIterator[bytes]
) -> tuple[Document, bool]:
    """Store a file under a generated name. Returns the document and whether it is new."""
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    path = settings.storage_dir / uuid.uuid4().hex
    limit = settings.max_upload_mb * 1024 * 1024
    digest = hashlib.sha256()
    size = 0
    kept = False
    try:
        with path.open("wb") as file:
            async for part in body:
                size += len(part)
                if size > limit:
                    raise TooLargeError
                digest.update(part)
                file.write(part)
        mime = await run_in_threadpool(detect_mime, filename, path)
        created = await db.scalar(
            insert(Document)
            .values(
                id=uuid.uuid4(),
                user_id=user_id,
                title=Path(filename.replace("\\", "/")).name.replace("\x00", "")[:300],
                mime=mime,
                storage_path=path.name,
                file_hash=digest.hexdigest(),
                status="queued",
            )
            .on_conflict_do_nothing(index_elements=["user_id", "file_hash"])
            .returning(Document)
        )
        await db.commit()
        if created:
            kept = True
            return created, True
        existing = await db.scalar(
            select(Document).where(
                Document.user_id == user_id, Document.file_hash == digest.hexdigest()
            )
        )
        if existing is None:
            raise ExtractError("This file was just removed. Upload it again.")
        return existing, False
    finally:
        if not kept:
            path.unlink(missing_ok=True)


def file_path(document: Document) -> Path:
    return get_settings().storage_dir / document.storage_path


def _read(path: Path, mime: str) -> tuple[list[ChunkDraft], int]:
    blocks, pages = extract(path, mime)
    return chunk_blocks(blocks), pages


async def _set_status(document_id: uuid.UUID, status: str, error: str | None = None) -> None:
    async with SessionLocal() as db:
        document = await db.get(Document, document_id)
        if document:
            document.status = status
            document.error = error
            await db.commit()


async def mark_failed(document_id: uuid.UUID, message: str) -> None:
    await _set_status(document_id, "failed", message)


async def ingest(document_id: uuid.UUID) -> None:
    """Safe to run again: old chunks are replaced in the same transaction that adds new ones."""
    async with SessionLocal() as db:
        document = await db.get(Document, document_id)
    if document is None:
        return
    await _set_status(document_id, "processing")
    drafts, pages = await run_in_threadpool(_read, file_path(document), document.mime)
    if not drafts:
        raise ExtractError("No text was found in this file.")

    embedder = get_embedder()
    vectors: list[list[float]] = []
    for start in range(0, len(drafts), BATCH):
        vectors += await embedder.embed([embedding_text(d) for d in drafts[start : start + BATCH]])

    async with SessionLocal() as db:
        # The lock makes a second run of the same job wait, instead of adding duplicates.
        locked = await db.scalar(
            select(Document).where(Document.id == document_id).with_for_update()
        )
        if locked is None:
            return  # Deleted while it was being processed.
        await db.execute(delete(Chunk).where(Chunk.document_id == document_id))
        db.add_all(
            Chunk(
                document_id=document_id,
                user_id=locked.user_id,
                ordinal=i,
                text=draft.text,
                page_start=draft.page,
                page_end=draft.page,
                heading=draft.heading,
                token_count=draft.token_count,
                embedding=vector,
                embedding_model=embedder.model,
            )
            for i, (draft, vector) in enumerate(zip(drafts, vectors, strict=True))
        )
        locked.status, locked.error, locked.page_count = "ready", None, pages
        await db.commit()
    log.info("document %s ready: %d pages, %d chunks", document_id, pages, len(drafts))


def embedding_text(draft: ChunkDraft | Chunk) -> str:
    """Adds the heading, so a chunk from the middle of a section keeps its topic."""
    if draft.heading and draft.heading not in draft.text:
        return f"{draft.heading}\n{draft.text}"
    return draft.text
