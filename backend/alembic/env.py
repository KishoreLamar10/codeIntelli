"""Alembic migration environment — async SQLAlchemy via run_sync bridge.

The database URL is read exclusively from get_settings().database_url so there
is exactly one source of truth: the same DATABASE_URL environment variable the
FastAPI app uses. The sqlalchemy.url key in alembic.ini is intentionally left
blank (threat T-01-08 mitigation: no connection string in version-controlled ini).
"""

import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context

# ---------------------------------------------------------------------------
# Ensure `app` package is importable when running `alembic upgrade head` from
# the backend/ directory (prepend_sys_path = . in alembic.ini covers most
# cases; this is a belt-and-suspenders guard).
# ---------------------------------------------------------------------------
_backend_dir = Path(__file__).resolve().parent.parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

from app.config import get_settings  # noqa: E402  (import after sys.path setup)

# ---------------------------------------------------------------------------
# Alembic Config object gives access to values in alembic.ini.
# ---------------------------------------------------------------------------
config = context.config

# Set up Python logging from the ini file if available.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# No ORM models in Phase 1 — set to None. Later phases will assign the
# SQLAlchemy MetaData object here to enable autogenerate support.
target_metadata = None


# ---------------------------------------------------------------------------
# Offline mode: generate SQL without a live DB connection.
# ---------------------------------------------------------------------------
def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    In offline mode Alembic emits SQL statements to stdout rather than
    executing them against a live database. The URL comes from app config,
    not from alembic.ini, preserving the single-source-of-truth invariant.
    """
    url = get_settings().database_url
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


# ---------------------------------------------------------------------------
# Online mode: connect to the database and run migrations.
# ---------------------------------------------------------------------------
def do_run_migrations(connection) -> None:
    """Execute migrations against an already-open sync connection.

    Called via connection.run_sync() from the async entrypoint below so that
    Alembic's synchronous migration API operates on an async-engine connection.
    """
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations in 'online' mode using the async engine.

    Uses NullPool so Alembic does not hold open pooled connections after the
    migration process exits — important for one-shot `alembic upgrade head`
    invocations in Docker startup scripts.
    """
    connectable = create_async_engine(
        get_settings().database_url,
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


# ---------------------------------------------------------------------------
# Entry point — selected by Alembic based on --sql flag (offline) or not.
# ---------------------------------------------------------------------------
if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
