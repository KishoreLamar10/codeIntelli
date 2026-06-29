import redis.asyncio

from app.config import get_settings

_redis_client = None


def get_redis():
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = redis.asyncio.from_url(
            settings.redis_url,
            decode_responses=True,
        )
    return _redis_client
