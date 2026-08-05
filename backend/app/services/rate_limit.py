"""Redis-backed fixed-window rate limiting, as FastAPI dependencies.

Fixed window (INCR + EXPIRE on first hit) rather than sliding window/token
bucket: one Redis round trip per request, good enough at this traffic scale,
and the burst-at-window-boundary imprecision it trades away doesn't matter
for protecting these endpoints from abuse.
"""

from fastapi import Depends, HTTPException, Request

from app.deps import get_current_user
from app.models.user import User


async def _check(redis_client, key: str, limit: int, window_seconds: int) -> None:
    current = await redis_client.incr(key)
    if current == 1:
        await redis_client.expire(key, window_seconds)
    if current > limit:
        ttl = await redis_client.ttl(key)
        retry_after = max(ttl, 1)
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded, retry after {retry_after}s",
            headers={"Retry-After": str(retry_after)},
        )


def rate_limit_by_ip(prefix: str, limit: int, window_seconds: int):
    """For unauthenticated endpoints (register/login) — keys by client IP."""

    async def dependency(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        key = f"ratelimit:{prefix}:{client_ip}"
        await _check(request.app.state.redis_client, key, limit, window_seconds)

    return dependency


def rate_limit_by_user(prefix: str, limit: int, window_seconds: int):
    """For authenticated endpoints — keys by user id.

    Drop-in replacement for `Depends(get_current_user)`: runs auth first,
    then rate-limits, then returns the same User.
    """

    async def dependency(request: Request, user: User = Depends(get_current_user)) -> User:
        key = f"ratelimit:{prefix}:{user.id}"
        await _check(request.app.state.redis_client, key, limit, window_seconds)
        return user

    return dependency


def gated_user(prefix: str, *, burst_limit: int, burst_window_seconds: int, daily_limit: int):
    """Burst rate limit + a 24h cost quota, both keyed by user id.

    The per-minute burst limit alone doesn't bound a full day of steady,
    below-burst-threshold traffic — and ingest/search/pr-review calls cost
    real Gemini/Voyage spend, so a second daily ceiling is layered on top.
    Drop-in replacement for `Depends(get_current_user)`.
    """

    async def dependency(
        request: Request,
        user: User = Depends(rate_limit_by_user(prefix, burst_limit, burst_window_seconds)),
    ) -> User:
        key = f"quota:{prefix}:{user.id}"
        await _check(request.app.state.redis_client, key, daily_limit, window_seconds=86400)
        return user

    return dependency
