---
phase: 01-infrastructure-foundation
plan: 03
type: execute
wave: 2
depends_on: ["01-01"]
files_modified:
  - backend/alembic.ini
  - backend/alembic/env.py
  - backend/alembic/script.py.mako
  - backend/alembic/versions/0001_enable_pgvector.py
autonomous: true
requirements: [INFRA-03]
user_setup: []

must_haves:
  truths:
    - "Running `alembic upgrade head` enables the pgvector extension before any vector column is ever created"
    - "Alembic reads its database URL from the same DATABASE_URL config the app uses (no duplicated connection string)"
    - "After migration, SELECT * FROM pg_extension WHERE extname='vector' returns one row"
  artifacts:
    - backend/alembic.ini
    - backend/alembic/env.py
    - backend/alembic/versions/0001_enable_pgvector.py
  key_links:
    - "alembic/env.py imports get_settings().database_url so migrations and the app share one source of truth"
    - "migration 0001 issues CREATE EXTENSION IF NOT EXISTS vector as the very first revision"
---

<objective>
Set up Alembic for async SQLAlchemy and author the first migration that enables the pgvector extension, satisfying the CLAUDE.md compatibility flag that `CREATE EXTENSION IF NOT EXISTS vector` must run before the first vector column.

Purpose: INFRA-03 requires the `vector` extension to be enabled via the first Alembic migration (not ad-hoc SQL). This migration is run by the backend service command in Plan 04 (`alembic upgrade head`) before the app starts serving.
Output: A working async Alembic environment and revision 0001 enabling pgvector.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@./.claude/CLAUDE.md
@backend/app/config.py
</context>

<artifacts_this_phase_produces>
This plan contributes the following symbols (full phase list aggregated in Plan 04):
- Files: backend/alembic.ini, backend/alembic/env.py, backend/alembic/script.py.mako, backend/alembic/versions/0001_enable_pgvector.py
- Migration revision: 0001_enable_pgvector (CREATE EXTENSION IF NOT EXISTS vector)
- CLI contract (run by Plan 04): `alembic upgrade head` (executed from backend/ working dir)
</artifacts_this_phase_produces>

<tasks>

<task type="auto">
  <name>Task 1: Async Alembic environment wired to app config</name>
  <read_first>
    - backend/app/config.py (get_settings + database_url field — the single source of truth for the connection)
    - backend/app/db/postgres.py (async engine pattern; reuse the postgresql+asyncpg scheme)
    - ./.claude/CLAUDE.md (alembic >=1.13 supports async engines via run_sync bridge)
  </read_first>
  <files>backend/alembic.ini, backend/alembic/env.py, backend/alembic/script.py.mako</files>
  <action>
    Create backend/alembic.ini with script_location = alembic, a versions path, and leave sqlalchemy.url blank (the real URL is injected in env.py from app config — do not hardcode a connection string here).
    Create backend/alembic/env.py for an async engine: import get_settings from app.config, build an AsyncEngine via async_engine_from_config or create_async_engine using get_settings().database_url, and run migrations through the run_sync bridge (connection.run_sync(do_run_migrations)) inside an asyncio entrypoint. Implement both offline and online modes; online mode uses the async engine. Set target_metadata to None for now (no ORM models in Phase 1). The env must NOT read sqlalchemy.url from the ini — it must read DATABASE_URL via get_settings so there is one source of truth.
    Create backend/alembic/script.py.mako as the standard Alembic revision template (upgrade/downgrade functions, revision identifiers).
  </action>
  <verify>
    <automated>python -m py_compile backend/alembic/env.py && grep -q "get_settings" backend/alembic/env.py && grep -q "run_sync" backend/alembic/env.py && grep -q "script_location" backend/alembic.ini</automated>
  </verify>
  <acceptance_criteria>
    - backend/alembic/env.py imports get_settings from app.config and uses get_settings().database_url (assert: `grep -c "get_settings" backend/alembic/env.py` >= 1)
    - backend/alembic/env.py uses the run_sync async bridge
    - backend/alembic.ini does not contain a literal postgresql connection string (`grep -c "postgresql" backend/alembic.ini` == 0)
    - `python -m py_compile backend/alembic/env.py` exits 0
  </acceptance_criteria>
  <done>Alembic env compiles, runs async, and derives its URL from app config.</done>
</task>

<task type="auto">
  <name>Task 2: First migration enabling the pgvector extension</name>
  <read_first>
    - backend/alembic/script.py.mako (revision template created in Task 1)
    - backend/alembic/env.py (so the revision is consistent with the configured environment)
    - ./.claude/CLAUDE.md (Compatibility Flags: pgvector extension init must run before first migration/column)
  </read_first>
  <files>backend/alembic/versions/0001_enable_pgvector.py</files>
  <action>
    Create backend/alembic/versions/0001_enable_pgvector.py as the initial revision (revision id "0001_enable_pgvector", down_revision None). The upgrade() function executes op.execute with the SQL that creates the vector extension if it does not already exist. The downgrade() function executes op.execute that drops the vector extension. Add a module docstring stating this revision enables pgvector and must remain the first revision so later phases' Vector(1024) columns have the extension available. No table is created in Phase 1 — only the extension is enabled.
  </action>
  <verify>
    <automated>python -m py_compile backend/alembic/versions/0001_enable_pgvector.py && grep -qi "EXTENSION IF NOT EXISTS vector" backend/alembic/versions/0001_enable_pgvector.py && grep -q "down_revision = None" backend/alembic/versions/0001_enable_pgvector.py</automated>
  </verify>
  <acceptance_criteria>
    - backend/alembic/versions/0001_enable_pgvector.py upgrade() issues CREATE EXTENSION IF NOT EXISTS vector (assert: `grep -ci "EXTENSION IF NOT EXISTS vector" backend/alembic/versions/0001_enable_pgvector.py` >= 1)
    - The revision sets down_revision to None (it is the first revision)
    - downgrade() drops the vector extension
    - `python -m py_compile backend/alembic/versions/0001_enable_pgvector.py` exits 0
  </acceptance_criteria>
  <done>Revision 0001 compiles, is the root revision, and enables pgvector. Runtime confirmation (pg_extension row) happens in Plan 04.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| migration runner → PostgreSQL | Alembic connects with DB superuser-capable credentials to run DDL (CREATE EXTENSION) |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-01-07 | Elevation of Privilege | CREATE EXTENSION DDL | medium | accept | pgvector image grants the default role extension-create rights; local-demo scope, single-tenant per portfolio constraint |
| T-01-08 | Information Disclosure | alembic.ini DB URL | high | mitigate | sqlalchemy.url left blank in ini; real URL injected from DATABASE_URL env via get_settings (Task 1 grep gate) |
| T-01-09 | Tampering | migration ordering | medium | mitigate | 0001 fixed as root (down_revision None) so the extension is guaranteed enabled before any future vector column |
</threat_model>

<verification>
- Alembic env and revision 0001 compile
- alembic.ini holds no literal connection string; URL comes from DATABASE_URL config
- Revision 0001 is the root and enables the vector extension
- `alembic upgrade head` execution and the pg_extension confirmation are performed in Plan 04
</verification>

<success_criteria>
- INFRA-03: pgvector extension is enabled via the first Alembic migration, wired to run via `alembic upgrade head`
- Migration environment shares the app's DATABASE_URL configuration (single source of truth)
</success_criteria>

<output>
Create `.planning/phases/01-infrastructure-foundation/01-03-SUMMARY.md` when done
</output>
