import logging

from arq.connections import RedisSettings

from app.config import get_settings

logger = logging.getLogger(__name__)


async def on_startup(ctx: dict) -> None:
    logger.info("ARQ ingestion worker started")


async def on_shutdown(ctx: dict) -> None:
    logger.info("ARQ ingestion worker shutting down")


class WorkerSettings:
    functions = []
    on_startup = on_startup
    on_shutdown = on_shutdown
    health_check_interval = 30
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
