import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.generation.citations import clean_citations
from app.generation.prompts import NOT_FOUND, answer_prompt, rewrite_prompt
from app.models import Citation, Message
from app.providers import ChatMessage, ProviderError, get_chat
from app.retrieval.search import Hit, search

log = logging.getLogger(__name__)
_slots = asyncio.Semaphore(get_settings().max_concurrent_generations)
_running: set[asyncio.Task[None]] = set()
Event = tuple[str, dict[str, Any]]


def sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def _standalone(question: str, turns: list[ChatMessage]) -> str:
    if not turns:
        return question
    rewritten = (await get_chat().complete(rewrite_prompt(question, turns), max_tokens=120)).strip()
    # A long reply means the model answered instead of rewriting.
    return rewritten if 0 < len(rewritten) <= 600 else question


def _source(marker: int, hit: Hit) -> dict[str, Any]:
    return {
        "marker": marker,
        "chunk_id": str(hit.chunk_id),
        "document_id": str(hit.document_id),
        "document_title": hit.title,
        "page": hit.page,
        "quoted_text": hit.text,
    }


async def _save(
    conversation_id: uuid.UUID,
    text: str,
    status: str,
    hits: list[Hit],
    model: str,
    started: float,
    retrieval_ms: int | None = None,
) -> dict[str, Any]:
    content, used = clean_citations(text, len(hits))
    message = Message(
        id=uuid.uuid4(),
        conversation_id=conversation_id,
        role="assistant",
        content=content,
        status=status,
        model=model,
        latency_ms=round((time.monotonic() - started) * 1000),
        retrieval_ms=retrieval_ms,
    )
    async with SessionLocal() as db:
        db.add(message)
        await db.flush()
        for marker in used:
            hit = hits[marker - 1]
            db.add(
                Citation(
                    message_id=message.id,
                    chunk_id=hit.chunk_id,
                    marker=marker,
                    document_title=hit.title,
                    page=hit.page,
                    quoted_text=hit.text,
                )
            )
        await db.commit()
    return {
        "id": str(message.id),
        "role": "assistant",
        "content": content,
        "status": status,
        "latency_ms": message.latency_ms,
        "citations": [_source(m, hits[m - 1]) for m in used],
    }


async def _generate(
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    question: str,
    events: asyncio.Queue[Event | None],
) -> None:
    started = time.monotonic()
    chat = get_chat()
    text = ""
    hits: list[Hit] = []
    retrieval_ms: int | None = None
    try:
        async with SessionLocal() as db:
            # The newest message is the question itself.
            rows = await db.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id, Message.content != "")
                .order_by(Message.created_at.desc())
                .limit(7)
            )
            turns: list[ChatMessage] = [
                {"role": m.role, "content": m.content} for m in reversed(rows.all()[1:])
            ]
        async with _slots:
            query = await _standalone(question, turns)
            searched = time.monotonic()
            async with SessionLocal() as db:
                result = await search(db, user_id, query)
            retrieval_ms = round((time.monotonic() - searched) * 1000)
            if not result.relevant:
                saved = await _save(
                    conversation_id, NOT_FOUND, "not_found", [], "none", started, retrieval_ms
                )
                await events.put(("done", saved))
                return
            hits = result.hits
            await events.put(
                ("sources", {"sources": [_source(i, h) for i, h in enumerate(hits, start=1)]})
            )
            async for token in chat.stream(answer_prompt(question, hits, turns)):
                text += token
                await events.put(("token", {"text": token}))
        status = "not_found" if text.strip().startswith(NOT_FOUND) else "complete"
        saved = await _save(conversation_id, text, status, hits, chat.model, started, retrieval_ms)
        await events.put(("done", saved))
    except asyncio.CancelledError:
        # The reader closed the page or pressed Stop. Keep what was written so far.
        await _save(conversation_id, text, "cancelled", hits, chat.model, started, retrieval_ms)
    except Exception as error:
        shown = "Something went wrong while answering. Try again."
        if isinstance(error, ProviderError):
            shown = str(error)
        else:
            log.exception("answer failed in conversation %s", conversation_id)
        await _save(conversation_id, text, "failed", hits, chat.model, started, retrieval_ms)
        await events.put(("error", {"message": shown}))
    finally:
        events.put_nowait(None)


async def stream_answer(
    user_id: uuid.UUID, conversation_id: uuid.UUID, question: str
) -> AsyncIterator[str]:
    """Generation runs in its own task, so a disconnect can cancel it and still save the text."""
    events: asyncio.Queue[Event | None] = asyncio.Queue()
    task = asyncio.create_task(_generate(user_id, conversation_id, question, events))
    _running.add(task)
    task.add_done_callback(_running.discard)
    try:
        while (event := await events.get()) is not None:
            yield sse(*event)
    finally:
        if not task.done():
            task.cancel()
