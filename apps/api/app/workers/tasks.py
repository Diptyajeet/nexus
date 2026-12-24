import logging
import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal
from app.graph.extract import build_graph
from app.models import Document, Task
from app.providers import ProviderError
from app.study.generate import Progress, make_flashcards, summarize
from app.workers.queue import enqueue

log = logging.getLogger(__name__)
Runner = Callable[[uuid.UUID, uuid.UUID, Progress], Awaitable[None]]
RUNNERS: dict[str, Runner] = {
    "summary": summarize,
    "flashcards": make_flashcards,
    "graph": build_graph,
}


async def start_task(db: AsyncSession, document: Document, kind: str) -> Task:
    """Queue a job, unless the same one is already waiting or running."""
    task = await db.scalar(
        select(Task).where(Task.document_id == document.id, Task.kind == kind).with_for_update()
    )
    if task is None:
        task = Task(id=uuid.uuid4(), user_id=document.user_id, document_id=document.id, kind=kind)
        db.add(task)
    task.status, task.error, task.done, task.total = "queued", None, 0, 0
    await db.commit()
    # The queue ignores a second job with the same id, so asking twice is harmless.
    await enqueue("run_task", task.id)
    return task


async def run(task_id: uuid.UUID) -> None:
    async with SessionLocal() as db:
        task = await db.get(Task, task_id)
    if task is None:
        return

    async def save(**values: object) -> None:
        async with SessionLocal() as db:
            await db.execute(update(Task).where(Task.id == task_id).values(**values))
            await db.commit()

    async def progress(done: int, total: int) -> None:
        await save(status="running", done=done, total=total)

    try:
        await RUNNERS[task.kind](task.user_id, task.document_id, progress)
        await save(status="ready", error=None)
    except ProviderError as error:
        await save(status="failed", error=str(error))
    except Exception:
        log.exception("task %s (%s) failed", task_id, task.kind)
        await save(status="failed", error="Something went wrong. Try again.")
