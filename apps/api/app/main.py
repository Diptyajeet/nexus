import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import analytics, auth, conversations, documents, graph, health, research, study
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.providers import get_chat
from app.retrieval.rerank import rerank_scores

setup_logging()
log = logging.getLogger(__name__)


async def _warm_up() -> None:
    """Load the models once at startup, so the first question does not wait for them."""
    settings = get_settings()
    if settings.provider == "fake":
        return
    if settings.search_mode == "hybrid_rerank":
        await rerank_scores("warm up", ["warm up"])
    try:
        await get_chat().complete([{"role": "user", "content": "Hi"}], max_tokens=1)
    except Exception:
        log.warning("chat model not loaded at startup, it will load on the first question")


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(_warm_up())
    yield
    task.cancel()


app = FastAPI(
    title="NEXUS API", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=_lifespan
)
for module in (health, auth, documents, conversations, study, graph, research, analytics):
    app.include_router(module.router, prefix="/api")
