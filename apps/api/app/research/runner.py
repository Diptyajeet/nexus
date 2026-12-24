import asyncio
import logging
import time
import uuid
from typing import Any

from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import ResearchRun
from app.providers import ProviderError
from app.research.pipeline import Report, finish, research

log = logging.getLogger(__name__)
_POLL_SECONDS = 0.5


async def _save(run_id: uuid.UUID, **values: Any) -> None:
    async with SessionLocal() as db:
        await db.execute(update(ResearchRun).where(ResearchRun.id == run_id).values(**values))
        await db.commit()


async def _should_cancel(run_id: uuid.UUID) -> bool:
    async with SessionLocal() as db:
        flag = await db.scalar(select(ResearchRun.cancel_requested).where(ResearchRun.id == run_id))
    return flag is not False  # None means that the run was deleted.


async def run(run_id: uuid.UUID) -> None:
    """The pipeline runs in its own task. This loop stops it on cancel or at the time limit,
    whatever step it is in, and saves what was written so far."""
    async with SessionLocal() as db:
        record = await db.get(ResearchRun, run_id)
    if record is None or record.status != "queued":
        return
    started = time.monotonic()
    report = Report()
    steps: list[dict[str, Any]] = []

    async def on_step(step: dict[str, Any]) -> None:
        same = [
            s for s in steps if (s["name"], s.get("round")) == (step["name"], step.get("round"))
        ]
        if same:
            same[0].update(step)
        else:
            steps.append(step)
        await _save(run_id, steps=steps)

    await _save(run_id, status="running")
    task = asyncio.create_task(
        research(record.user_id, record.question, on_step, lambda _: None, report)
    )
    status, error = "complete", None
    shown = ""
    while not task.done():
        await asyncio.wait({task}, timeout=_POLL_SECONDS)
        if task.done():
            break
        if time.monotonic() - started > get_settings().research_time_limit_s:
            status = "timed_out"
        elif await _should_cancel(run_id):
            status = "cancelled"
        if status != "complete":
            task.cancel()
            break
        if report.text != shown:
            shown = report.text
            await _save(run_id, report=shown)
    try:
        await task
        if not report.found:
            status = "not_found"
    except asyncio.CancelledError:
        finish(report)
    except ProviderError as cause:
        status, error = "failed", str(cause)
        finish(report)
    except Exception:
        log.exception("research run %s failed", run_id)
        status, error = "failed", "Something went wrong. Try again."
        finish(report)
    await _save(
        run_id,
        status=status,
        error=error,
        report=report.text,
        steps=steps,
        sources=[
            {
                "marker": m,
                "chunk_id": str(hit.chunk_id),
                "document_id": str(hit.document_id),
                "document_title": hit.title,
                "page": hit.page,
                "quoted_text": hit.text,
            }
            for m in report.cited
            for hit in [report.sources[m - 1]]
        ],
        latency_ms=round((time.monotonic() - started) * 1000),
    )
