---
phase: 01-infrastructure-foundation
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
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
autonomous: true
requirements: [INFRA-04, INFRA-05]
user_setup: []

must_haves:
  truths:
    - "GET /health returns 200 only when PostgreSQL, Neo4j, and Redis all respond; 503 otherwise"
    - "ARQ worker is importable as a separate process via app.workers.ingestion.WorkerSettings"
    - "All connection settings come from environment variables, never hardcoded"
  artifacts:
    - backend/app/main.py
    - backend/app/config.py
    - backend/app/db/postgres.py
    - backend/app/db/neo4j.py
    - backend/app/db/redis.py
    - backend/app/workers/ingestion.py
    - backend/Dockerfile
    - backend/requirements.txt
  key_links:
    - "main.py lifespan opens postgres engine + neo4j driver + redis client and stores them on app.state"
    - "/health probes the same three clients opened in lifespan"
    - "WorkerSettings.redis_settings is derived from the same REDIS_URL config used by the API"
---

<objective>
Build the FastAPI backend application skeleton: typed configuration, async database/cache connection modules, a liveness/readiness `/health` endpoint that probes all three backing stores, the ARQ worker entrypoint, and the backend container image.

Purpose: Establish the backend service and the separate ARQ worker service that Docker Compose (Plan 04) wires together. The `/health` endpoint is the contract Compose uses to gate `service_healthy` for the API.
Output: A runnable FastAPI app and ARQ worker module plus the backend Dockerfile, all driven by environment variables.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.planning/ROADMAP.md
@./.claude/CLAUDE.md
</context>

<artifacts_this_phase_produces>
This plan contributes the following symbols (full phase list aggregated in Plan 04):
- Files: backend/requirements.txt, backend/app/config.py, backend/app/main.py, backend/app/db/postgres.py, backend/app/db/neo4j.py, backend/app/db/redis.py, backend/app/workers/ingestion.py, backend/Dockerfile, backend/.dockerignore
- Endpoint: GET /health (returns 200 {"status":"healthy"} or 503)
- Config keys consumed: DATABASE_URL, NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, REDIS_URL, JWT_SECRET, ANTHROPIC_API_KEY, VOYAGE_API_KEY
- Symbol: app.workers.ingestion.WorkerSettings (ARQ worker entrypoint)
- Python objects: get_settings(), Settings (pydantic-settings), engine, async_session_maker, get_neo4j_driver(), get_redis()
</artifacts_this_phase_produces>

<!-- planner-discipline-allow: redis.asyncio -->
<!-- planner-discipline-allow: aioredis -->

<tasks>

<task type="auto">
  <name>Task 1: Backend dependencies and typed configuration</name>
  <read_first>
    - ./.claude/CLAUDE.md (Technology Stack tables — exact package versions and rationale)
    - .planning/STATE.md (Key Decisions: ARQ, PyJWT, redis.asyncio, voyage-code-3)
  </read_first>
  <files>backend/requirements.txt, backend/app/__init__.py, backend/app/config.py, backend/app/db/__init__.py, backend/app/workers/__init__.py</files>
  <action>
    Create backend/requirements.txt pinning exactly the versions from CLAUDE.md: fastapi>=0.136.1, uvicorn[standard]>=0.30, pydantic-settings (latest v2), sqlalchemy>=2.0, asyncpg>=0.29, alembic>=1.13, pgvector>=0.3.6, neo4j>=5.28, redis[hiredis]>=5.0, arq>=0.28.0, anthropic>=0.40, voyageai (latest), PyJWT>=2.8.0, passlib[bcrypt]>=1.7.4, python-multipart. Group with header comments matching the CLAUDE.md sections (Framework, Database, Neo4j, Redis + Job Queue, AI/Agents, Auth, Config). Do not pin tree-sitter or langgraph here — those belong to later phases; keeping this file minimal speeds the Phase 1 image build.
    Create empty package markers backend/app/__init__.py, backend/app/db/__init__.py, backend/app/workers/__init__.py.
    Create backend/app/config.py defining a pydantic-settings Settings class (pydantic v2, BaseSettings from pydantic_settings) with fields: database_url (env DATABASE_URL), neo4j_uri (env NEO4J_URI), neo4j_user (env NEO4J_USER), neo4j_password (env NEO4J_PASSWORD), redis_url (env REDIS_URL), jwt_secret (env JWT_SECRET), anthropic_api_key (env ANTHROPIC_API_KEY, optional/None default for Phase 1), voyage_api_key (env VOYAGE_API_KEY, optional/None default for Phase 1). Use model_config = SettingsConfigDict(env_file=".env", extra="ignore"). Expose a cached accessor get_settings() decorated with functools.lru_cache returning a single Settings instance. No literal secret values may appear — every field reads from an env var.
  </action>
  <verify>
    <automated>python -m py_compile backend/app/config.py && grep -q "lru_cache" backend/app/config.py && grep -Eq "asyncpg" backend/requirements.txt && grep -Eq "arq>=0.28" backend/requirements.txt</automated>
  </verify>
  <acceptance_criteria>
    - backend/requirements.txt contains asyncpg>=0.29, neo4j>=5.28, redis[hiredis]>=5.0, arq>=0.28.0, PyJWT>=2.8.0 (one package per line)
    - backend/app/config.py defines a pydantic-settings Settings class with database_url, neo4j_uri, neo4j_user, neo4j_password, redis_url, jwt_secret fields
    - `grep -nE "= *\"[A-Za-z0-9+/]{16,}\"" backend/app/config.py` returns no lines (no hardcoded secret literals)
    - `python -m py_compile backend/app/config.py` exits 0
  </acceptance_criteria>
  <done>requirements.txt and config.py exist; config compiles; all connection values read from environment.</done>
</task>

<task type="auto">
  <name>Task 2: Async connection modules, FastAPI app, and /health endpoint</name>
  <read_first>
    - backend/app/config.py (Settings + get_settings created in Task 1)
    - ./.claude/CLAUDE.md (Database Layer, Neo4j, Redis sections — async driver patterns)
  </read_first>
  <files>backend/app/db/postgres.py, backend/app/db/neo4j.py, backend/app/db/redis.py, backend/app/main.py</files>
  <action>
    Create backend/app/db/postgres.py: build an async engine with create_async_engine(settings.database_url, pool_pre_ping=True) and an async_session_maker via async_sessionmaker(engine, expire_on_commit=False). Import get_settings from app.config. Expose engine and async_session_maker module-level. The database_url must use the postgresql+asyncpg:// scheme.
    Create backend/app/db/neo4j.py: a get_neo4j_driver() returning AsyncGraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)), created once and cached at module level.
    Create backend/app/db/redis.py: a get_redis() returning a redis.asyncio client via redis.asyncio.from_url(settings.redis_url, decode_responses=True), cached at module level. Import from the redis.asyncio namespace, never aioredis (per STATE.md decision).
    Create backend/app/main.py: a FastAPI app using an async lifespan context manager that, on startup, instantiates the postgres engine, neo4j driver, and redis client and stores them on app.state; on shutdown disposes the engine, closes the neo4j driver, and closes the redis client. Define GET /health that: runs SELECT 1 against postgres via the engine, runs the Cypher RETURN 1 via the neo4j driver session, and runs redis ping. If all three succeed return JSON {"status":"healthy","postgres":true,"neo4j":true,"redis":true} with HTTP 200. If any fails, return HTTP 503 with {"status":"unhealthy", ...} naming which dependency failed (catch per-dependency, do not let one failure mask the others). This is the readiness gate Compose depends on per INFRA-05.
  </action>
  <verify>
    <automated>python -m py_compile backend/app/db/postgres.py backend/app/db/neo4j.py backend/app/db/redis.py backend/app/main.py && grep -q "redis.asyncio" backend/app/db/redis.py && grep -q "AsyncGraphDatabase" backend/app/db/neo4j.py && grep -q "/health" backend/app/main.py && grep -q "503" backend/app/main.py</automated>
  </verify>
  <acceptance_criteria>
    - backend/app/db/redis.py imports from redis.asyncio (assert: `grep -c "redis.asyncio" backend/app/db/redis.py` >= 1) and contains no reference to aioredis (`grep -c "aioredis" backend/app/db/redis.py` == 0)
    - backend/app/db/neo4j.py uses AsyncGraphDatabase.driver
    - backend/app/db/postgres.py uses create_async_engine and async_sessionmaker
    - backend/app/main.py defines GET /health and returns 503 on any dependency failure
    - All four files pass `python -m py_compile`
  </acceptance_criteria>
  <done>Connection modules and main.py compile; /health probes all three stores and returns 200/503 accordingly.</done>
</task>

<task type="auto">
  <name>Task 3: ARQ worker entrypoint and backend container image</name>
  <read_first>
    - backend/app/config.py (Settings + get_settings)
    - backend/app/db/redis.py (redis client pattern)
    - ./.claude/CLAUDE.md (ARQ section, Docker Compose backend/worker service notes)
  </read_first>
  <files>backend/app/workers/ingestion.py, backend/Dockerfile, backend/.dockerignore</files>
  <action>
    Create backend/app/workers/ingestion.py defining an ARQ WorkerSettings class. Derive RedisSettings from settings.redis_url using arq.connections.RedisSettings.from_dsn(get_settings().redis_url). Provide an empty functions list (no ingestion jobs yet — those arrive in Phase 2), and on_startup / on_shutdown async hooks that are safe no-ops for Phase 1 (may log readiness). Add a health_check_interval so the worker maintains an ARQ health key in Redis (this is how Compose confirms worker liveness in INFRA-04/INFRA-05). The worker is launched in Compose with the command `arq app.workers.ingestion.WorkerSettings` — keep the class importable at that dotted path.
    Create backend/Dockerfile: base image python:3.12-slim, set WORKDIR /app, copy requirements.txt first and run pip install --no-cache-dir -r requirements.txt (layer caching), then copy the app package. Do NOT bake a CMD that hardcodes uvicorn vs arq — leave the default CMD as the uvicorn invocation (uvicorn app.main:app --host 0.0.0.0 --port 8000) so the same image serves both the API service and (via command override in Compose) the worker service. Expose port 8000.
    Create backend/.dockerignore excluding __pycache__, *.pyc, .pytest_cache, .env, .venv, alembic/versions/*.pyc.
  </action>
  <verify>
    <automated>python -m py_compile backend/app/workers/ingestion.py && grep -q "WorkerSettings" backend/app/workers/ingestion.py && grep -q "python:3.12-slim" backend/Dockerfile && grep -q "0.0.0.0" backend/Dockerfile && grep -q "^.env" backend/.dockerignore</automated>
  </verify>
  <acceptance_criteria>
    - backend/app/workers/ingestion.py defines WorkerSettings importable at app.workers.ingestion.WorkerSettings
    - WorkerSettings derives RedisSettings from the REDIS_URL config (assert: `grep -c "from_dsn" backend/app/workers/ingestion.py` >= 1)
    - backend/Dockerfile uses python:3.12-slim and a default uvicorn CMD binding host 0.0.0.0 port 8000
    - backend/.dockerignore lists .env
    - `python -m py_compile backend/app/workers/ingestion.py` exits 0
  </acceptance_criteria>
  <done>Worker module compiles and is importable at the documented dotted path; backend image builds the same image for API and worker.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| container env → app config | Secrets (DB passwords, API keys, JWT secret) cross from the environment into the process |
| network → /health | Unauthenticated readiness probe is publicly reachable |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-01-01 | Information Disclosure | config.py / secrets | high | mitigate | All secrets read from env vars; no literal secret values committed (grep gate in Task 1 acceptance) |
| T-01-02 | Information Disclosure | /health response | low | mitigate | /health returns only boolean per-dependency status, never connection strings or credentials |
| T-01-03 | Denial of Service | /health probing backing stores | low | accept | Phase 1 is local-demo scope; rate limiting deferred to later phase per portfolio constraint |
| T-01-SC | Tampering | pip install (Dockerfile) | high | mitigate | All packages pinned from the vetted CLAUDE.md stack table with official sources; supply-chain review checkpoint enforced in Plan 04 before image build |
</threat_model>

<verification>
- `python -m py_compile` succeeds for every .py file in backend/app
- `grep -rnE "= *\"[A-Za-z0-9+/]{16,}\"" backend/app/config.py` returns nothing (no hardcoded secrets)
- WorkerSettings importable at app.workers.ingestion.WorkerSettings
- Full runtime /health 200 verification happens in Plan 04 once Compose brings the stack up
</verification>

<success_criteria>
- Backend app skeleton, three async connection modules, /health endpoint, ARQ worker module, and backend Dockerfile all exist and compile
- INFRA-04: ARQ worker entrypoint exists as a standalone importable module
- INFRA-05: /health endpoint probes Neo4j, PostgreSQL, and Redis and returns 200 only when all three pass
</success_criteria>

<output>
Create `.planning/phases/01-infrastructure-foundation/01-01-SUMMARY.md` when done
</output>
