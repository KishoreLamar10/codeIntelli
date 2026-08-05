"""Redis-backed login lockout — separate from (and complementary to) the P0
per-IP rate limit on /api/auth/login: that bounds request *volume* from one
IP, this bounds failed *attempts* against one account regardless of which IP
they come from, which is what actually stops a distributed brute force.
"""

from fastapi import HTTPException

FAILURE_THRESHOLD = 5
LOCKOUT_WINDOW_SECONDS = 900  # 15 minutes


def _lockout_key(email: str) -> str:
    return f"lockout:{email}"


async def check_lockout(redis_client, email: str) -> None:
    attempts = await redis_client.get(_lockout_key(email))
    if attempts is not None and int(attempts) >= FAILURE_THRESHOLD:
        ttl = await redis_client.ttl(_lockout_key(email))
        retry_after = max(ttl, 1)
        raise HTTPException(
            status_code=423,
            detail=f"Too many failed login attempts, retry after {retry_after}s",
            headers={"Retry-After": str(retry_after)},
        )


async def record_failed_login(redis_client, email: str) -> None:
    key = _lockout_key(email)
    current = await redis_client.incr(key)
    if current == 1:
        await redis_client.expire(key, LOCKOUT_WINDOW_SECONDS)


async def clear_lockout(redis_client, email: str) -> None:
    await redis_client.delete(_lockout_key(email))
