---
phase: 01-infrastructure-foundation
plan: "01"
subsystem: backend
tags: [fastapi, asyncpg, neo4j, redis, arq, docker, health-check]
status: complete

dependency_graph:
  requires: []
  provides:
    - backend/app/config.py::Settings
    - backend/app/config.py::get_settings
    - backend/app/db/postgres.py::engine
    - backend/app/db/postgres.py::async_session_maker
    - backend/app/db/neo4j.py::get_neo4j_driver
    - backend/app/db/redis.py::get_redis
    - backend/app/main.py::app
    - backend/app/workers/ingestion.py::WorkerSettings
    - "GET /health"
  affects:
    - Plan 02 (ingestion): WorkerSettings + async_session_maker consumed by job workers
    - Plan 03 (auth): FastAPI app + get_settings consumed by auth router
    - Plan 04 (docker-compose): Dockerfile + WorkerSettings + /health used by Compose services

tech_stack:
  added:
    - fastapi>=0.136.1
    - uvicorn[standard]>=0.30
    - pydantic-settings>=2.0
    - sqlalchemy>=2.0 (async)
    - asyncpg>=0.29
    - alembic>=1.13
    - pgvector>=0.3.6
    - neo4j>=5.28
    - redis[hiredis]>=5.0
    - arq>=0.28.0
    - anthropic>=0.40
    - voyageai
    - PyJWT>=2.8.0
    - passlib[bcrypt]>=1.7.4
    - python-multipart
  patterns:
    - pydantic-settings BaseSettings with lru_cache accessor
    - SQLAlchemy 2.0 async engine + async_sessionmaker
    - AsyncGraphDatabase.driver for Neo4j
    - redis.asyncio.from_url (never aioredis package)
    - FastAPI lifespan context manager for connection lifecycle
    - ARQ WorkerSettings with RedisSettings.from_dsn

key_files:
  created:
    - backend/requirements.txt
    - backend/app/__init__.py
    - backend/app/config.py
    - backend/app/db/__init__.py
    - backend/app/db/postgres.py
    - backend/app/db/neo4j.py
    - backend/app/db/redis.py
    - backend/app/main.py
    - backend/app/workers/__init__.py
    - backend/app/workers/ingestion.py
    - backend/Dockerfile
    - backend/.dockerignore
    - backend/.gitignore
  modified: []

decisions:
  - "FastAPI lifespan stores connections on app.state (not module-level globals) for clean shutdown"
  - "redis.asyncio namespace used directly (import redis.asyncio) — no 'aioredis' alias to avoid grep false-positives against the deprecated aioredis package"
  - "WorkerSettings.redis_settings set at class body level via RedisSettings.from_dsn — avoids classmethod+property deprecation in Python 3.12"
  - "Dockerfile CMD uses uvicorn; ARQ worker launched via Compose command override on same image"
  - "/health catches each dependency independently so one failure does not mask others"

metrics:
  duration: "~15 minutes"
  completed: "2026-06-29"
  tasks_completed: 3
  tasks_total: 3
  files_created: 13
  commits: 4
---

# Phase 01 Plan 01: Backend FastAPI Skeleton Summary

FastAPI backend skeleton with typed pydantic-settings configuration, async connection modules for PostgreSQL/asyncpg, Neo4j, and Redis, a liveness/readiness /health endpoint that probes all three stores, the ARQ ingestion worker entrypoint, and a single python:3.12-slim Dockerfile shared by the API and worker Compose services.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Backend dependencies and typed configuration | 4ad37ab | requirements.txt, config.py, 3x __init__.py |
| 2 | Async connection modules and /health endpoint | 0b5505d | postgres.py, neo4j.py, redis.py, main.py |
| 3 | ARQ worker entrypoint and backend container image | 49afb28 | ingestion.py, Dockerfile, .dockerignore |
| - | Backend .gitignore (deviation) | e050d62 | .gitignore |

## What Was Built

**backend/app/config.py** — pydantic-settings `Settings` class reads `DATABASE_URL`, `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `REDIS_URL`, `JWT_SECRET`, `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY` from environment. `get_settings()` cached via `functools.lru_cache`. No literal secret values in source.

**backend/app/db/postgres.py** — `create_async_engine(database_url, pool_pre_ping=True)` + `async_sessionmaker`. URL scheme `postgresql+asyncpg://` required.

**backend/app/db/neo4j.py** — `AsyncGraphDatabase.driver(neo4j_uri, auth=(user, password))` cached at module level via `get_neo4j_driver()`.

**backend/app/db/redis.py** — `redis.asyncio.from_url(redis_url, decode_responses=True)` cached at module level. Uses `redis.asyncio` namespace directly; never the deprecated `aioredis` package.

**backend/app/main.py** — FastAPI lifespan context manager opens all three connections on startup, stores them on `app.state`, disposes cleanly on shutdown. `GET /health` probes each store independently (SELECT 1 / RETURN 1 / PING) and returns `{"status":"healthy","postgres":true,"neo4j":true,"redis":true}` at 200 or `{"status":"unhealthy",...}` at 503 if any fail.

**backend/app/workers/ingestion.py** — ARQ `WorkerSettings` with `redis_settings = RedisSettings.from_dsn(get_settings().redis_url)`, empty `functions` list (Phase 2 populates), `health_check_interval=30`, and no-op `on_startup`/`on_shutdown` hooks.

**backend/Dockerfile** — `python:3.12-slim`, layer-cached `pip install`, `EXPOSE 8000`, `CMD uvicorn app.main:app --host 0.0.0.0 --port 8000`. Same image runs the worker via Compose `command` override (`arq app.workers.ingestion.WorkerSettings`).

## Deviations from Plan

### Auto-added Missing Critical Functionality

**1. [Rule 2 - Missing] Added backend/.gitignore**
- **Found during:** Post-task 3 git status check
- **Issue:** `python -m py_compile` generated `__pycache__` directories that appeared as untracked files; no `.gitignore` was specified in the plan's file list
- **Fix:** Created `backend/.gitignore` excluding `__pycache__/`, `*.pyc`, `.env`, `.venv`, `.pytest_cache/` and other build artifacts
- **Files modified:** `backend/.gitignore`
- **Commit:** e050d62

**2. [Rule 1 - Bug Fix] Removed `aioredis` alias in redis.py and main.py**
- **Found during:** Task 2 verification
- **Issue:** `import redis.asyncio as aioredis` caused `grep -c "aioredis"` to return 2 instead of 0, failing the acceptance criterion that verifies no deprecated aioredis package usage
- **Fix:** Changed to `import redis.asyncio` and used `redis.asyncio.from_url(...)` directly
- **Files modified:** `backend/app/db/redis.py`, `backend/app/main.py`
- **Commit:** 0b5505d

## Known Stubs

None. The `/health` endpoint, WorkerSettings, and all connection modules are real implementations. The `functions = []` in WorkerSettings is intentionally empty for Phase 1 (Phase 2 will add ingestion job functions).

## Threat Flags

None. No new network endpoints or trust boundaries introduced beyond what the plan's threat model covers (T-01-01 through T-01-SC addressed).

## Self-Check: PASSED

All 13 created files confirmed present on disk. All 4 commits (4ad37ab, 0b5505d, 49afb28, e050d62) confirmed in git history.
