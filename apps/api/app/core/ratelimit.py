from fastapi import HTTPException

from app.core.redis import get_redis

# INCR and EXPIRE run together, so a crash cannot leave a counter that never expires.
_SCRIPT = """
local n = redis.call('INCR', KEYS[1])
if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return {n, redis.call('TTL', KEYS[1])}
"""


async def rate_limit(name: str, subject: str, limit: int, window_seconds: int) -> None:
    """Fixed-window limit. Raises 429 when `subject` goes over `limit`."""
    count, ttl = await get_redis().eval(  # type: ignore[misc]
        _SCRIPT, 1, f"rl:{name}:{subject}", str(window_seconds)
    )
    if int(count) > limit:
        wait = max(int(ttl), 1)
        raise HTTPException(
            429, f"Too many requests. Try again in {wait} seconds.", {"Retry-After": str(wait)}
        )
