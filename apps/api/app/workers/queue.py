import uuid

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.core.config import get_settings

_pool: ArqRedis | None = None


async def _get_pool() -> ArqRedis:
    global _pool
    if _pool is None:
        _pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    return _pool


async def enqueue(job: str, item_id: uuid.UUID) -> None:
    """The job id is fixed per item, so one item is never queued twice at the same time."""
    await (await _get_pool()).enqueue_job(job, str(item_id), _job_id=f"{job}:{item_id}")
