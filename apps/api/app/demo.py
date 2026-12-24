"""Create a demo account with sample documents, a summary, flashcards, a graph and an answer.

    docker compose --profile demo run --rm demo

Running it again replaces the demo account. Other accounts are not touched.
"""

import asyncio
import secrets
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

from sqlalchemy import delete, select

from app.core.auth import hash_password
from app.core.db import SessionLocal
from app.generation.chat import stream_answer
from app.graph.extract import build_graph
from app.ingestion.service import file_path, ingest, save_upload
from app.models import Conversation, Document, Message, Task, User
from app.study.generate import make_flashcards, summarize

EMAIL = "demo@example.com"
CORPUS = Path("/evals/corpus")
FILES = [
    "skarholm-manual.md",
    "eastmere-manual.md",
    "tides.md",
    "berth_allocator.py",
    "incident-report-2019.pdf",
    "lighthouse-history.pdf",
]
QUESTIONS = [
    "Why did the Pelican Star break free, and what was recommended afterwards?",
    "How did ships find their way in when the lighthouse lamp failed?",
]


async def _stream(data: bytes) -> AsyncIterator[bytes]:
    yield data


async def _quiet(done: int, total: int) -> None:
    return None


async def main() -> None:
    password = secrets.token_urlsafe(12)
    documents: dict[str, uuid.UUID] = {}
    async with SessionLocal() as db:
        old = await db.scalar(select(User.id).where(User.email == EMAIL))
        if old:
            for document in await db.scalars(select(Document).where(Document.user_id == old)):
                file_path(document).unlink(missing_ok=True)
            await db.execute(delete(User).where(User.id == old))
        user = User(email=EMAIL, password_hash=hash_password(password))
        db.add(user)
        await db.commit()
        for name in FILES:
            document, _ = await save_upload(
                db, user.id, name, _stream((CORPUS / name).read_bytes())
            )
            documents[name] = document.id
    for name, document_id in documents.items():
        await ingest(document_id)
        print(f"Added {name}", flush=True)

    history, incident = documents["lighthouse-history.pdf"], documents["incident-report-2019.pdf"]
    jobs = [
        ("summary", summarize, history),
        ("flashcards", make_flashcards, history),
        ("graph", build_graph, history),
        ("graph", build_graph, incident),
    ]
    for kind, job, document_id in jobs:
        await job(user.id, document_id, _quiet)
        async with SessionLocal() as db:
            db.add(Task(user_id=user.id, document_id=document_id, kind=kind, status="ready"))
            await db.commit()
        print(f"Made {kind}", flush=True)
    for question in QUESTIONS:
        async with SessionLocal() as db:
            conversation = Conversation(user_id=user.id, title=question)
            db.add(conversation)
            await db.flush()
            db.add(Message(conversation_id=conversation.id, role="user", content=question))
            await db.commit()
        async for _ in stream_answer(user.id, conversation.id, question):
            pass
    print(f"\nDemo account ready.\n  Email:    {EMAIL}\n  Password: {password}")


if __name__ == "__main__":
    asyncio.run(main())
