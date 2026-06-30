---
phase: 01-infrastructure-foundation
plan: "03"
subsystem: database-migrations
status: complete
tags: [alembic, pgvector, postgresql, async, migrations]
requirements: [INFRA-03]

dependency_graph:
  requires: [01-01]
  provides: [alembic-env, pgvector-migration-0001]
  affects: [01-04]

tech_stack:
  added:
    - alembic>=1.13 (async migration runner via run_sync bridge)
  patterns:
    - async engine + NullPool for one-shot alembic invocations
    - get_settings() as single source of truth for DATABASE_URL across app and migrations
    - CREATE EXTENSION IF NOT EXISTS vector as idempotent root migration

key_files:
  created:
    - backend/alembic.ini
    - backend/alembic/env.py
    - backend/alembic/script.py.mako
    - backend/alembic/versions/0001_enable_pgvector.py

decisions:
  - NullPool chosen for async engine in env.py so one-shot `alembic upgrade head` releases all connections on exit
  - sqlalchemy.url intentionally blank in alembic.ini — URL injected from get_settings() only (threat T-01-08 mitigation)
  - sys.path guard added in env.py (belt-and-suspenders alongside prepend_sys_path=. in alembic.ini)

metrics:
  duration_seconds: 248
  completed_date: "2026-06-29"
  tasks_completed: 2
  tasks_total: 2
  files_created: 4
  files_modified: 0
---

# Phase 1 Plan 03: Alembic Async Setup + pgvector Migration Summary

**One-liner:** Async Alembic environment wired to app config via get_settings(), with root revision enabling pgvector via idempotent CREATE EXTENSION IF NOT EXISTS vector.

## What Was Built

Set up Alembic for async SQLAlchemy (alembic>=1.13) so migrations share the app's DATABASE_URL configuration. Authored the root migration (revision 0001) that enables the pgvector extension — satisfying the CLAUDE.md compatibility constraint that CREATE EXTENSION must run before any Vector(1024) column is created.

## Tasks Completed

| Task | Name | Commit | Key Files |
|------|------|--------|-----------|
| 1 | Async Alembic environment wired to app config | ea0ae74 | backend/alembic.ini, backend/alembic/env.py, backend/alembic/script.py.mako |
| 2 | First migration enabling the pgvector extension | eed020c | backend/alembic/versions/0001_enable_pgvector.py |

## Decisions Made

### NullPool for migration engine
Using `pool.NullPool` in `env.py`'s `create_async_engine` ensures connections are fully released after `alembic upgrade head` completes. Without NullPool, SQLAlchemy keeps pool threads alive after the asyncio event loop finishes, producing confusing asyncio "event loop is closed" warnings in Docker startup logs.

### URL from get_settings() only — never from alembic.ini
`sqlalchemy.url` in `alembic.ini` is left blank. The only connection string in the project is in `app/config.py` (or the `DATABASE_URL` environment variable). Both offline and online migration modes in `env.py` call `get_settings().database_url` directly. This mitigates threat T-01-08 (information disclosure via version-controlled ini file).

### sys.path guard in env.py
`alembic.ini` sets `prepend_sys_path = .` which Alembic uses to insert the `backend/` directory into `sys.path`. As a belt-and-suspenders measure, `env.py` also inserts the backend directory programmatically, ensuring `from app.config import get_settings` resolves correctly regardless of the working directory when Alembic is invoked.

## Verification Results

All acceptance criteria passed at commit time:

- `python -m py_compile backend/alembic/env.py` exits 0
- `grep -c "get_settings" backend/alembic/env.py` = 4 (>= 1 required)
- `grep -c "run_sync" backend/alembic/env.py` = 3 (>= 1 required)
- `grep -c "postgresql" backend/alembic.ini` = 0 (no hardcoded connection string)
- `python -m py_compile backend/alembic/versions/0001_enable_pgvector.py` exits 0
- `grep -ci "EXTENSION IF NOT EXISTS vector"` = 2 (>= 1 required)
- `grep -c "down_revision = None"` = 3 (>= 1 required, root revision confirmed)

Runtime confirmation (`SELECT * FROM pg_extension WHERE extname='vector'` returns one row after `alembic upgrade head`) is deferred to Plan 04 which runs inside Docker Compose.

## Deviations from Plan

None — plan executed exactly as written.

## Known Stubs

None. No UI or data-rendering code in this plan.

## Threat Flags

No new threat surface introduced beyond the trust boundaries declared in the plan's threat model (T-01-07 through T-01-09). All mitigations applied as designed.

## Self-Check: PASSED

- [x] `backend/alembic.ini` exists
- [x] `backend/alembic/env.py` exists
- [x] `backend/alembic/script.py.mako` exists
- [x] `backend/alembic/versions/0001_enable_pgvector.py` exists
- [x] Task 1 commit ea0ae74 exists in git log
- [x] Task 2 commit eed020c exists in git log
