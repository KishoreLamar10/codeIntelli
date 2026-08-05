"""Server-side refresh-token session tracking, for real revocation on logout.

A JWT's signature and expiry can't be invalidated early on their own — a
refresh token leaked (or left in a shared browser) stays "valid" until it
naturally expires, up to 7 days later, even after the user hits logout.
Tracking each token's jti in Redis (TTL matched to its own expiry) lets
logout revoke that one session immediately, while every other still-active
session for the same user is untouched.
"""

from app.services.auth import REFRESH_TOKEN_TTL


def _session_key(jti: str) -> str:
    return f"session:{jti}"


def _user_sessions_key(user_id: str) -> str:
    return f"user_sessions:{user_id}"


async def record_session(redis_client, jti: str, user_id: str) -> None:
    ttl = int(REFRESH_TOKEN_TTL.total_seconds())
    await redis_client.set(_session_key(jti), user_id, ex=ttl)
    # Reverse index (user_id -> active jtis) enables revoke_all_sessions,
    # e.g. on password reset — deliberately not maintained perfectly (its
    # own TTL just tracks the newest session, so it may outlive any single
    # jti it references) since it's only ever used to enumerate real,
    # individually-TTL'd session keys, never trusted as a source of truth.
    await redis_client.sadd(_user_sessions_key(user_id), jti)
    await redis_client.expire(_user_sessions_key(user_id), ttl)


async def is_session_active(redis_client, jti: str) -> bool:
    return await redis_client.exists(_session_key(jti)) == 1


async def revoke_session(redis_client, jti: str) -> None:
    user_id = await redis_client.get(_session_key(jti))
    await redis_client.delete(_session_key(jti))
    if user_id:
        await redis_client.srem(_user_sessions_key(user_id), jti)


async def revoke_all_sessions(redis_client, user_id: str) -> None:
    jtis = await redis_client.smembers(_user_sessions_key(user_id))
    if jtis:
        await redis_client.delete(*(_session_key(j) for j in jtis))
    await redis_client.delete(_user_sessions_key(user_id))
