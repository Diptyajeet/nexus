import logging
from functools import lru_cache
from typing import Any

from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings

log = logging.getLogger(__name__)


@lru_cache
def _model() -> Any:
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    settings = get_settings()
    return TextCrossEncoder(settings.rerank_model, cache_dir=str(settings.model_cache_dir))


def _score(query: str, texts: list[str]) -> list[float]:
    return [float(s) for s in _model().rerank(query, texts)]


async def rerank_scores(query: str, texts: list[str]) -> list[float] | None:
    """Scores from a small cross-encoder on the CPU. None if the model cannot be loaded."""
    try:
        return await run_in_threadpool(_score, query, texts)
    except Exception:
        log.warning("reranker unavailable, keeping the fused order", exc_info=True)
        return None
