import logging
import uuid
from typing import Any, ClassVar

from arq import Retry, func
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.ingestion.extract import ExtractError
from app.ingestion.service import ingest, mark_failed
from app.providers import ProviderError
from app.research import runner
from app.workers import tasks

log = logging.getLogger(__name__)
MAX_TRIES = 4


async def ingest_document(ctx: dict[str, Any], document_id: str) -> None:
    key = uuid.UUID(document_id)
    try:
        await ingest(key)
    except ExtractError as error:
        await mark_failed(key, str(error))
    except ProviderError as error:
        if ctx["job_try"] < MAX_TRIES:
            raise Retry(defer=10 * ctx["job_try"]) from error
        await mark_failed(key, str(error))
    except Exception:
        log.exception("ingestion failed for document %s", key)
        await mark_failed(key, "Something went wrong while processing this file.")


async def run_task(ctx: dict[str, Any], task_id: str) -> None:
    await tasks.run(uuid.UUID(task_id))


async def run_research(ctx: dict[str, Any], run_id: str) -> None:
    await runner.run(uuid.UUID(run_id))


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging()


class WorkerSettings:
    # Results are not kept: a stored result would block queueing the same document again.
    functions: ClassVar[list[Any]] = [
        func(ingest_document, keep_result=0, max_tries=MAX_TRIES),
        func(run_research, keep_result=0, max_tries=1),
        func(run_task, keep_result=0, timeout=4 * 3600),
    ]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 3
    job_timeout = 1800
