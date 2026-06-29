---
phase: 01-infrastructure-foundation
plan: 04
type: execute
wave: 3
depends_on: ["01-01", "01-02", "01-03"]
files_modified:
  - docker-compose.yml
  - .env.example
  - .gitignore
  - .dockerignore
autonomous: false
requirements: [INFRA-01, INFRA-02, INFRA-04, INFRA-05, INFRA-06]
user_setup:
  - service: local-env
    why: "Compose needs concrete passwords/secrets at runtime; .env is gitignored and created from .env.example"
    env_vars:
      - name: POSTGRES_PASSWORD
        source: "Choose a local password; set in .env (copied from .env.example)"
      - name: NEO4J_PASSWORD
        source: "Choose a local password; set in .env"
      - name: JWT_SECRET
        source: "Generate a random 32+ char string for local dev"

must_haves:
  truths:
    - "A single `docker compose up` starts all 6 services: neo4j, postgres, redis, backend, worker, frontend"
    - "The backend service reports healthy only after neo4j, postgres, and redis pass their own health checks (depends_on service_healthy)"
    - "Neo4j container runs with heap max 2G and pagecache 1G — not the 512MB default"
    - "PostgreSQL uses the pgvector/pgvector:pg16 image and reports the vector extension active after backend startup runs alembic upgrade head"
    - ".env.example documents every required key with comments; no .env or secret value is committed to the repo"
  artifacts:
    - docker-compose.yml
    - .env.example
    - .gitignore
    - .dockerignore
  key_links:
    - "backend and worker services use the same build context (./backend) and image; worker overrides command to `arq app.workers.ingestion.WorkerSettings`"
    - "backend command runs `alembic upgrade head` then launches uvicorn, so pgvector is enabled before the API serves"
    - "depends_on with condition service_healthy chains backend/worker startup behind neo4j+postgres+redis health"
    - "docker-compose.yml references all secrets via ${VAR} interpolation sourced from .env, never literals"
---

<objective>
Author docker-compose.yml wiring all six services with health checks and ordered startup, plus .env.example, .gitignore, and root .dockerignore — then bring the full stack up and verify every Phase 1 success criterion against real running containers.

Purpose: This plan delivers the headline phase goal (single `docker compose up`), the Neo4j memory tuning, the separate ARQ worker service, the service-health gating, and the secrets hygiene. It also runs the mandatory supply-chain review before the first image build.
Output: A working compose file, committed env template, and a verified running 6-service stack.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.planning/ROADMAP.md
@./.claude/CLAUDE.md
@backend/Dockerfile
@backend/app/main.py
@backend/app/workers/ingestion.py
@frontend/Dockerfile
@backend/alembic/versions/0001_enable_pgvector.py
</context>

<artifacts_this_phase_produces>
## Artifacts this phase produces (aggregate — full Phase 1 surface)

Docker services (all started by `docker compose up`):
- neo4j (neo4j:5-community, ports 7474/7687, heap 2G, pagecache 1G)
- postgres (pgvector/pgvector:pg16, port 5432)
- redis (redis:7-alpine, port 6379)
- backend (FastAPI/uvicorn, port 8000, runs `alembic upgrade head` then uvicorn)
- worker (same image as backend, command `arq app.workers.ingestion.WorkerSettings`)
- frontend (node:20-alpine vite dev server, port 5173)

Backend (Plan 01): backend/requirements.txt, backend/app/config.py (get_settings/Settings), backend/app/db/{postgres,neo4j,redis}.py, backend/app/main.py (GET /health), backend/app/workers/ingestion.py (WorkerSettings), backend/Dockerfile, backend/.dockerignore
Frontend (Plan 02): frontend/ Vite+React+TS+Tailwind app, frontend/Dockerfile, dev server bound 0.0.0.0:5173
Migrations (Plan 03): backend/alembic.ini, backend/alembic/env.py, backend/alembic/versions/0001_enable_pgvector.py
Orchestration (this plan): docker-compose.yml, .env.example, .gitignore, .dockerignore

Endpoints: GET /health (200 when all backing stores healthy)
Config keys (documented in .env.example): DATABASE_URL, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB, NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_AUTH, REDIS_URL, JWT_SECRET, ANTHROPIC_API_KEY, VOYAGE_API_KEY, VITE_API_URL
CLI: `docker compose up`, `alembic upgrade head`, `arq app.workers.ingestion.WorkerSettings`
</artifacts_this_phase_produces>

<tasks>

<task type="auto">
  <name>Task 1: docker-compose.yml with 6 services, health checks, and ordered startup</name>
  <read_first>
    - ./.claude/CLAUDE.md (Docker Compose Services table — exact images, ports, and the Neo4j OOM / heap env-var compatibility flag)
    - backend/Dockerfile (build context and default uvicorn CMD)
    - frontend/Dockerfile (dev server CMD and port)
    - backend/app/main.py (/health contract used by the backend healthcheck)
    - backend/app/workers/ingestion.py (worker dotted-path command)
  </read_first>
  <files>docker-compose.yml</files>
  <action>
    Create docker-compose.yml defining six services. Reference every secret as ${VAR} interpolation from .env — never inline a literal password.
    neo4j: image neo4j:5-community; ports 7474:7474 and 7687:7687; environment must include NEO4J_AUTH=${NEO4J_AUTH}, NEO4J_server_memory_heap_initial__size=2G, NEO4J_server_memory_heap_max__size=2G, NEO4J_server_memory_pagecache_size=1G, and the APOC plugin enablement (NEO4J_PLUGINS containing apoc). Add a healthcheck using cypher-shell (or wget on 7474) that confirms the DB answers, with interval/timeout/retries and a start_period generous enough for Neo4j boot. Named volume for data.
    postgres: image pgvector/pgvector:pg16; port 5432:5432; environment POSTGRES_USER/POSTGRES_PASSWORD/POSTGRES_DB from ${...}; healthcheck using pg_isready -U ${POSTGRES_USER}; named volume.
    redis: image redis:7-alpine; port 6379:6379; healthcheck redis-cli ping expecting PONG; named volume for persistence.
    backend: build ./backend; ports 8000:8000; env_file .env; depends_on neo4j/postgres/redis each with condition service_healthy; command runs a shell that first executes `alembic upgrade head` then `uvicorn app.main:app --host 0.0.0.0 --port 8000`; healthcheck curling http://localhost:8000/health expecting success.
    worker: build ./backend (same image as backend); env_file .env; depends_on neo4j/postgres/redis service_healthy AND backend (so migrations have run); command `arq app.workers.ingestion.WorkerSettings`. No published ports.
    frontend: build ./frontend; ports 5173:5173; environment VITE_API_URL=${VITE_API_URL}; depends_on backend. (Dev server, HMR.)
    Define named volumes for neo4j, postgres, redis. Do not set a top-level version key (Compose v2 ignores it).
  </action>
  <verify>
    <automated>docker compose -f docker-compose.yml config >/dev/null 2>&1 && grep -q "pgvector/pgvector:pg16" docker-compose.yml && grep -q "NEO4J_server_memory_heap_max__size=2G" docker-compose.yml && grep -q "NEO4J_server_memory_pagecache_size=1G" docker-compose.yml && grep -q "arq app.workers.ingestion.WorkerSettings" docker-compose.yml && grep -q "service_healthy" docker-compose.yml && grep -q "alembic upgrade head" docker-compose.yml</automated>
  </verify>
  <acceptance_criteria>
    - `docker compose config` parses docker-compose.yml without error
    - docker-compose.yml defines exactly six services: neo4j, postgres, redis, backend, worker, frontend
    - Neo4j env sets NEO4J_server_memory_heap_max__size=2G and NEO4J_server_memory_pagecache_size=1G (assert both via grep) — INFRA-02
    - postgres service uses image pgvector/pgvector:pg16 — INFRA-03
    - worker service command is `arq app.workers.ingestion.WorkerSettings` and shares the ./backend build — INFRA-04
    - backend depends_on neo4j/postgres/redis with condition service_healthy — INFRA-05
    - backend command runs `alembic upgrade head` before uvicorn
    - No literal password appears: `grep -nE "PASSWORD=[^$\n]" docker-compose.yml` returns no lines
  </acceptance_criteria>
  <done>Compose file validates, declares all 6 services with health gating, Neo4j memory tuning, pgvector image, and the worker service.</done>
</task>

<task type="auto">
  <name>Task 2: .env.example, .gitignore, and root .dockerignore (secrets hygiene)</name>
  <read_first>
    - backend/app/config.py (the exact env var names the app reads)
    - docker-compose.yml (the ${VAR} names referenced by Compose — Task 1)
    - ./.claude/CLAUDE.md (Auth/AI sections — JWT_SECRET, ANTHROPIC_API_KEY, VOYAGE_API_KEY purposes)
  </read_first>
  <files>.env.example, .gitignore, .dockerignore</files>
  <action>
    Create .env.example listing every key Compose and the app consume, each with a descriptive comment and a non-secret placeholder value: POSTGRES_USER, POSTGRES_PASSWORD (placeholder like change_me_local), POSTGRES_DB, DATABASE_URL (postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/${POSTGRES_DB} form, using the compose service hostname postgres), NEO4J_USER, NEO4J_PASSWORD, NEO4J_AUTH (neo4j/password form), NEO4J_URI (bolt://neo4j:7687), REDIS_URL (redis://redis:6379/0), JWT_SECRET (placeholder, comment: generate a random 32+ char string), ANTHROPIC_API_KEY (comment: required from Phase 5; placeholder OK for Phase 1), VOYAGE_API_KEY (comment: required from Phase 2; placeholder OK for Phase 1), VITE_API_URL (http://localhost:8000). Internal service URLs must use docker network hostnames (postgres, neo4j, redis) so containers reach each other. Every value is a placeholder — no real secret.
    Create .gitignore that ignores .env, .env.local, __pycache__/, *.pyc, .pytest_cache/, node_modules/, frontend/dist/, .venv/, and editor/OS cruft. The literal .env must be ignored so secrets never get committed (INFRA-06).
    Create a root .dockerignore excluding .git, .planning, node_modules, __pycache__, .env.
  </action>
  <verify>
    <automated>grep -q "POSTGRES_PASSWORD" .env.example && grep -q "VOYAGE_API_KEY" .env.example && grep -q "JWT_SECRET" .env.example && grep -q "bolt://neo4j:7687" .env.example && grep -q "redis://redis:6379" .env.example && grep -Eq "^\.env$" .gitignore</automated>
  </verify>
  <acceptance_criteria>
    - .env.example contains all keys: POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB, DATABASE_URL, NEO4J_USER, NEO4J_PASSWORD, NEO4J_AUTH, NEO4J_URI, REDIS_URL, JWT_SECRET, ANTHROPIC_API_KEY, VOYAGE_API_KEY, VITE_API_URL (assert each via grep)
    - Internal connection values use docker service hostnames (assert: `grep -c "bolt://neo4j:7687" .env.example` >= 1 and `grep -c "@postgres:5432" .env.example` >= 1)
    - .gitignore ignores the literal .env (assert: `grep -cE "^\.env$" .gitignore` >= 1) — INFRA-06
    - No real-looking secret token appears in .env.example: `grep -nE "(sk-|secret_[A-Za-z0-9]{16,})" .env.example` returns no lines
    - Each key in .env.example has an explanatory comment line
  </acceptance_criteria>
  <done>.env.example documents every key with comments and placeholders; .gitignore prevents .env from ever being committed.</done>
</task>

<task type="checkpoint:human-verify" gate="blocking-human">
  <name>Task 3: Supply-chain review and full-stack bring-up verification</name>
  <action>Pause for human review of pinned dependency manifests against the vetted CLAUDE.md stack tables, then have the human create .env from .env.example, run `docker compose up -d --build`, and confirm the Phase 1 success criteria against the running stack (steps in how-to-verify). This is a blocking-human gate and is not auto-approvable per the security supply-chain policy.</action>
  <what-built>
    The full 6-service stack is defined: backend app + ARQ worker (Plan 01), frontend (Plan 02), pgvector migration (Plan 03), and docker-compose.yml + .env.example (Tasks 1-2). Before building images, the pinned dependency manifests (backend/requirements.txt and frontend/package.json) must be reviewed for supply-chain legitimacy, since RESEARCH.md was skipped and no automated Package Legitimacy Audit table exists for this phase. All packages were taken from the project owner's vetted CLAUDE.md stack tables (each with an official source link), so they are treated as the legitimacy reference of record.
  </what-built>
  <how-to-verify>
    1. Supply-chain review (do this BEFORE building): open backend/requirements.txt and frontend/package.json. Confirm every package matches the CLAUDE.md stack tables (fastapi, uvicorn, sqlalchemy, asyncpg, alembic, pgvector, neo4j, redis[hiredis], arq, anthropic, voyageai, PyJWT, passlib, python-multipart; react, react-dom, vite, @vitejs/plugin-react, typescript, tailwindcss, postcss, autoprefixer). Flag any package not in CLAUDE.md or any suspicious/typosquatted name. If anything looks off, stop and report it rather than approving.
    2. Create your local env: copy .env.example to .env and set POSTGRES_PASSWORD, NEO4J_PASSWORD/NEO4J_AUTH, and JWT_SECRET to real local values. (ANTHROPIC_API_KEY / VOYAGE_API_KEY may stay as placeholders for Phase 1.)
    3. Bring the stack up: run `docker compose up -d --build` from the repo root. Wait for builds and health checks to settle (Neo4j takes longest).
    4. Confirm all services healthy: `docker compose ps` should show 6 services with neo4j/postgres/redis/backend reporting healthy.
    5. Verify the readiness gate: `curl http://localhost:8000/health` returns HTTP 200 with {"status":"healthy", ...} (INFRA-05).
    6. Verify pgvector active: `docker compose exec postgres psql -U $POSTGRES_USER -d $POSTGRES_DB -c "SELECT * FROM pg_extension WHERE extname='vector';"` returns one row (INFRA-03).
    7. Verify Neo4j heap: `docker compose exec neo4j env | grep NEO4J_server_memory_heap_max__size` shows 2G (INFRA-02).
    8. Verify worker is a separate running service: `docker compose ps worker` shows it up; `docker compose logs worker` shows ARQ started (INFRA-04).
    9. Verify frontend reachable: open http://localhost:5173 — the shell renders real backend health status (not a blank page).
    10. Secrets hygiene: confirm `git status` does not list .env as a tracked/added file (INFRA-06).
  </how-to-verify>
  <resume-signal>Type "approved" once all 6 services are healthy and steps 5-10 pass, or describe which check failed.</resume-signal>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| .env (untracked) → containers | All runtime secrets enter the stack via env interpolation |
| host network → published ports | 7474/7687/5432/6379/8000/5173 are bound to the host |
| package registries → image builds | pip and npm pull dependencies during `docker compose build` |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-01-10 | Information Disclosure | committed secrets | high | mitigate | .gitignore blocks .env; docker-compose.yml and .env.example use only ${VAR} interpolation and placeholders (grep gates in Tasks 1-2) — INFRA-06 |
| T-01-11 | Spoofing/Tampering | exposed DB ports with default creds | medium | mitigate | Passwords required from .env (no defaults baked in); local-demo binding only; documented as developer-supplied |
| T-01-12 | Denial of Service | Neo4j OOM on real repos | high | mitigate | heap 2G + pagecache 1G set at container creation per INFRA-02 (grep gate Task 1) |
| T-01-SC | Tampering | pip/npm installs during image build | high | mitigate | Blocking-human supply-chain checkpoint (Task 3) reviews pinned manifests against vetted CLAUDE.md tables before any build; not auto-approvable |
</threat_model>

<verification>
- `docker compose config` validates the compose file
- All grep gates in Tasks 1-2 pass (memory tuning, pgvector image, worker command, service_healthy, secrets hygiene)
- Human-verify checkpoint confirms: 6 services healthy, /health 200, pgvector row present, Neo4j heap 2G, worker running, frontend reachable, .env untracked
- Maps to all five Phase 1 ROADMAP success criteria
</verification>

<success_criteria>
- INFRA-01: single `docker compose up` starts all 6 services
- INFRA-02: Neo4j heap 2G + pagecache 1G confirmed in container config
- INFRA-03: pgvector image + vector extension active after `alembic upgrade head`
- INFRA-04: ARQ worker runs as a separate Compose service from the same image
- INFRA-05: every service has a health check; backend gated behind neo4j/postgres/redis service_healthy; /health returns 200 only when all pass
- INFRA-06: .env.example committed with all keys; .env gitignored; no secrets in the repo
</success_criteria>

<output>
Create `.planning/phases/01-infrastructure-foundation/01-04-SUMMARY.md` when done
</output>
