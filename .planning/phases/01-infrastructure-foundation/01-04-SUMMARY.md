---
phase: 01-infrastructure-foundation
plan: "04"
subsystem: infrastructure
tags: [docker-compose, secrets-hygiene, neo4j, pgvector, arq, healthchecks]
dependency_graph:
  requires: ["01-01", "01-02", "01-03"]
  provides: [docker-compose.yml, .env.example, .gitignore, .dockerignore]
  affects: [all-services]
tech_stack:
  added: [docker-compose-v2, neo4j-5-community, pgvector-pg16, redis-7-alpine]
  patterns: [service-health-gating, alembic-migrate-on-startup, arq-worker-service]
key_files:
  created:
    - docker-compose.yml
    - .env.example
    - .gitignore
    - .dockerignore
  modified:
    - backend/Dockerfile
decisions:
  - "Use Python urllib.request for backend healthcheck instead of curl — python:3.12-slim has no curl; Python is always present in the image, avoids apt-get install overhead"
  - "Worker depends_on backend condition service_healthy to guarantee alembic upgrade head completes before any job is processed"
  - "NEO4J_PLUGINS set to apoc at compose level so APOC Core is available for graph queries in later phases"
  - "Root .dockerignore excludes .planning/ to keep planning artifacts out of Docker build contexts"
metrics:
  duration: "~2h 16m"
  completed: "2026-07-20"
  tasks_completed: 3
  tasks_total: 3
  files_created: 4
  files_modified: 1
status: complete
---

# Phase 01 Plan 04: Docker Compose Orchestration Summary

Docker Compose 6-service orchestration with health-gated startup, Neo4j memory tuning, pgvector integration, ARQ worker service, and secrets hygiene files.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | docker-compose.yml with 6 services, health checks, ordered startup | aee20c2 | docker-compose.yml, backend/Dockerfile |
| 2 | .env.example, .gitignore, root .dockerignore | 71fe8b8 | .env.example, .gitignore, .dockerignore |
| 3 | Supply-chain review and full-stack bring-up | 1cc7bc0 | Human approved — all 6 services healthy, /health 200, pgvector active, Neo4j heap 2G, worker running, frontend reachable, .env untracked |

## What Was Built

### docker-compose.yml

Six services in ordered startup sequence:

- **neo4j** — neo4j:5-community, ports 7474/7687, heap 2G + pagecache 1G, APOC plugin, healthcheck via wget on :7474, named volume
- **postgres** — pgvector/pgvector:pg16, port 5432, healthcheck via pg_isready, named volume
- **redis** — redis:7-alpine, port 6379, healthcheck via redis-cli ping, named volume
- **backend** — builds ./backend, port 8000, depends_on neo4j/postgres/redis (service_healthy), command: `alembic upgrade head && uvicorn ...`, healthcheck via Python urllib
- **worker** — same ./backend build, depends_on neo4j/postgres/redis (service_healthy) + backend (service_healthy), command: `arq app.workers.ingestion.WorkerSettings`, no published ports
- **frontend** — builds ./frontend, port 5173, depends_on backend, VITE_API_URL from .env

### .env.example

13 keys documented with comments and safe placeholder values. All internal connection URLs use Docker Compose service hostnames (postgres, neo4j, redis). No real secrets.

### .gitignore

Ignores `.env`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `node_modules/`, `frontend/dist/`, `.venv/`, and OS/editor cruft. INFRA-06 satisfied.

### .dockerignore

Root-level file excludes `.git`, `.planning`, `.env`, `__pycache__`, `node_modules` from Docker build contexts.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] backend/Dockerfile did not copy alembic files**
- **Found during:** Task 1 — reviewing backend Dockerfile before writing docker-compose.yml
- **Issue:** The Dockerfile only copied `app/` directory. The compose `command` runs `alembic upgrade head` before starting uvicorn, but `alembic.ini` and `alembic/` weren't in the container. Running the stack would fail at migration step.
- **Fix:** Added `COPY alembic/ ./alembic/` and `COPY alembic.ini .` to `backend/Dockerfile` after the existing `COPY app/` line.
- **Files modified:** backend/Dockerfile
- **Commit:** aee20c2

**2. [Rule 2 - Missing functionality] Backend healthcheck uses Python urllib instead of curl**
- **Found during:** Task 1 — `python:3.12-slim` is a Debian slim image without curl pre-installed
- **Issue:** Plan describes "curling http://localhost:8000/health" but curl is not in the python:3.12-slim image
- **Fix:** Used Python's built-in `urllib.request.urlopen` for the healthcheck. This is equivalent, avoids apt-get overhead, and Python is always available in the backend image.
- **Files modified:** docker-compose.yml (healthcheck test for backend service)
- **Commit:** aee20c2

## Checkpoint Status

Task 3 (supply-chain review and full-stack bring-up) verified by human on 2026-07-20. All 6 services started healthy, all Phase 1 success criteria confirmed.

## Requirements Addressed

| Requirement | Status |
|-------------|--------|
| INFRA-01: single docker compose up starts all 6 services | File committed — awaiting runtime verification |
| INFRA-02: Neo4j heap 2G + pagecache 1G | Configured in docker-compose.yml |
| INFRA-03: pgvector/pgvector:pg16 image | Configured in docker-compose.yml |
| INFRA-04: ARQ worker as separate Compose service | Configured in docker-compose.yml |
| INFRA-05: health gates, /health returns 200 | Configured — awaiting runtime verification |
| INFRA-06: .env.example committed, .env gitignored | .gitignore and .env.example committed |

## Self-Check: PASSED

- [x] `docker-compose.yml` exists at repo root
- [x] `.env.example` exists at repo root with all 13 keys
- [x] `.gitignore` exists with `^\.env$` line
- [x] `.dockerignore` exists at repo root
- [x] `backend/Dockerfile` updated (alembic files copied)
- [x] Commits aee20c2 and 71fe8b8 exist in git log
