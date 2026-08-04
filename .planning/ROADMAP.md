# Roadmap: Codebase Intelligence Platform (CodeIntelli)

**Created:** 2026-06-29
**Granularity:** Standard (7 phases — hard technical dependency order)
**Coverage:** 78/78 requirements mapped

> Note: The build order is fixed by hard technical dependencies. No phase can begin until its
> predecessor delivers a verified, working system. Standard granularity applied by merging the
> Graph Query API and JWT Auth phases (both unblock the D3 frontend together).

---

## Phases

- [x] **Phase 1: Infrastructure Foundation** - Single `docker compose up` starts all services healthy
- [x] **Phase 2: Ingestion Pipeline** - Real GitHub repo parsed into Neo4j graph with live progress
- [x] **Phase 3: Graph Query API + Auth** - All graph endpoints return real data; all routes JWT-protected
- [x] **Phase 4: D3.js Graph Visualizer** - Interactive force-directed graph with full navigation and filtering
- [x] **Phase 5: LangGraph PR Review Pipeline** - Streamed multi-agent PR review with risk score
- [x] **Phase 6: Semantic Code Search** - Natural language code search with hybrid RRF reranking
- [x] **Phase 7: Testing + Documentation** - 50+ Pytest tests pass; README enables cold-start setup

---

## Phase Details

### Phase 1: Infrastructure Foundation

**Goal**: Single `docker compose up` starts Neo4j, PostgreSQL (pgvector), Redis, FastAPI, ARQ worker, and React dev server — all healthy and ready to accept connections
**Depends on**: Nothing (first phase)
**Requirements**: INFRA-01, INFRA-02, INFRA-03, INFRA-04, INFRA-05, INFRA-06

**Success Criteria** (what must be TRUE):
  1. `docker compose up` completes without errors and all 6 services are running
  2. FastAPI `/health` endpoint returns 200 only after Neo4j, PostgreSQL, and Redis pass their health checks
  3. PostgreSQL reports `vector` extension active (confirmed via `SELECT * FROM pg_extension WHERE extname='vector'`)
  4. Neo4j `server.memory.heap.max_size=2G` is confirmed in container config — not default 512MB
  5. `.env.example` contains every required key with descriptive comments; no secrets appear anywhere in the repository

**Research flags**: Standard Docker Compose patterns — no research sub-phase needed.
**Plans**: 4 plans
- [x] 01-PLAN.md — Backend FastAPI skeleton, async DB/cache connections, /health, ARQ worker, backend image (Wave 1) — COMPLETE 2026-06-29
- [x] 02-PLAN.md — React + TypeScript + Vite + Tailwind frontend scaffold and dev container (Wave 1) — COMPLETE 2026-06-29
- [x] 03-PLAN.md — Async Alembic environment + first migration enabling pgvector (Wave 2) — COMPLETE 2026-06-29
- [x] 04-PLAN.md — docker-compose.yml (6 services, health gating, Neo4j memory), .env.example, bring-up verification (Wave 3) — COMPLETE 2026-07-20 (human-verified)

---

### Phase 2: Ingestion Pipeline

**Goal**: User submits a real GitHub repository URL; the system clones it, parses AST for Python/JS/TS/Java, writes the full property graph to Neo4j, generates voyage-code-3 embeddings to pgvector, and streams real-time progress to the frontend
**Depends on**: Phase 1
**Requirements**: INGEST-01, INGEST-02, INGEST-03, INGEST-04, INGEST-05, INGEST-06, INGEST-07, INGEST-08, INGEST-09, INGEST-10, INGEST-11

**Success Criteria** (what must be TRUE):
  1. `POST /ingest` with a real GitHub URL triggers an ARQ background job; PostgreSQL job record transitions through all 6 states: `queued → cloning → parsing → graphing → embedding → complete`
  2. Frontend progress bar updates live showing the current step label and real file count — all data sourced from the backend SSE stream
  3. Neo4j contains Repository, File, Class, Function, and Import nodes with `fqn` unique constraints after a successful ingestion
  4. Cross-file CALLS relationships are present in the graph (two-pass resolution confirmed by a cross-file function call appearing as a relationship)
  5. Ingestion time (file count + elapsed ms) is logged for every repo ingestion

**Research flags**:
- Cross-file call resolution accuracy: APOC batch strategy vs Python-loop batching — resolve in planning
- tree-sitter Language(module.language()) API (0.23+ only) — validate `root_node.has_error` pattern
- INGEST-06: Two-pass FQN collection + CALLS resolution must be designed before implementation

**Plans**: 5 plans
- [x] 01-PLAN.md — ARQ job + PostgreSQL state machine + POST /api/ingest + SSRF/size/secret controls (Wave 1) — COMPLETE 2026-08-04
- [x] 02-PLAN.md — tree-sitter multi-language AST parser + two-pass FQN/CALLS resolution (Wave 1) — COMPLETE 2026-08-04
- [x] 03-PLAN.md — Neo4j graph writer: fqn constraints + UNWIND-batched MERGE nodes/relationships (Wave 2) — COMPLETE 2026-08-04
- [x] 04-PLAN.md — voyage-code-3 embeddings + pgvector code_embeddings table + HNSW index (Wave 2) — COMPLETE 2026-08-04
- [x] 05-PLAN.md — FastAPI SSE progress endpoint + React ingestion form/progress component (Wave 3) — COMPLETE 2026-08-04

---

### Phase 3: Graph Query API + Auth

**Goal**: All four graph query endpoints return real Neo4j data with Redis caching and `query_time_ms`; all API routes are JWT-protected; users can register, log in, and stay authenticated across page loads
**Depends on**: Phase 2 (populated Neo4j graph required for endpoint validation)
**Requirements**: GRAPH-01, GRAPH-02, GRAPH-03, GRAPH-04, GRAPH-05, GRAPH-06, GRAPH-07, GRAPH-08, AUTH-01, AUTH-02, AUTH-03, AUTH-04, AUTH-05, UI-01, UI-02, UI-03

**Success Criteria** (what must be TRUE):
  1. `/dependencies`, `/callers`, `/hotspots`, and `/orphans` all return real results from a populated Neo4j graph; each response includes a real `query_time_ms` field
  2. A second call to the same endpoint within 5 minutes returns a shorter `query_time_ms` (Redis cache hit confirmed)
  3. All Cypher queries use parameterized form — no string concatenation (verified by `EXPLAIN` output and code review)
  4. User can register and log in via the login page; JWT is stored in React memory (not localStorage); `GET /api/auth/me` revalidates the session on page load
  5. Any unauthenticated request to any `/api/*` route returns HTTP 401; the login page displays the exact API error message on failure

**Research flags**: Standard FastAPI + JWT + Redis caching patterns — no research sub-phase needed.
**UI hint**: yes
**Plans**: TBD

---

### Phase 4: D3.js Graph Visualizer

**Goal**: Interactive force-directed graph renders real Neo4j data with node sizing, color coding, click-detail panel, real-time search filtering, hotspot highlighting, and a canvas fallback for large graphs — all inside a responsive dark app shell
**Depends on**: Phase 3 (live graph API + JWT auth required)
**Requirements**: VIZ-01, VIZ-02, VIZ-03, VIZ-04, VIZ-05, VIZ-06, VIZ-07, UI-04, UI-05, UI-06, UI-07, UI-09

**Success Criteria** (what must be TRUE):
  1. D3.js SVG force-directed graph renders with real Neo4j nodes sized by connection degree, colored by type (File=indigo, Function=cyan, Class=emerald, Import=amber) — no fake nodes
  2. Clicking any node slides a right panel in with real metadata: file path, function count, dependency list, callers
  3. The search bar filters the graph in real time; non-matching nodes fade to 10% opacity; the graph snaps back on clear
  4. "Hotspots" toggle highlights the top 10 most-connected nodes with a pulsing ring animation
  5. Canvas rendering activates automatically when the graph exceeds 300 nodes (D3 force simulation continues; only the render path changes)

**Research flags**:
- D3.js canvas fallback path with force simulation — spike recommended before implementation
- `@microsoft/fetch-event-source` for ingestion SSE (required for JWT Authorization header on GET SSE)
- SVG performance cliff at ~300 nodes: build canvas path from day one, do not retrofit

**UI hint**: yes
**Plans**: TBD

---

### Phase 5: LangGraph PR Review Pipeline

**Goal**: User submits a real GitHub PR URL; three parallel LangGraph agents review the diff; per-agent reasoning streams live to a terminal-style log panel; a Synthesis Agent produces an animated risk score and collapsible findings with Claude-generated fix suggestions
**Depends on**: Phase 3 (graph API queried by Dependency Impact Agent; SSE endpoint must be JWT-protected from creation)
**Requirements**: PR-01, PR-02, PR-03, PR-04, PR-05, PR-06, PR-07, PR-08, PR-09, PR-10, PR-11, PR-12, PR-13, PR-14, UI-08

**Success Criteria** (what must be TRUE):
  1. A real GitHub PR diff is fetched and processed by Security, Dependency Impact, and Code Quality agents running in parallel via LangGraph `Send` fan-out — all three agent findings appear in the output (not just one, confirming the `Annotated[list, operator.add]` state reducer works)
  2. The terminal-style log panel fills in real-time as each agent step streams; the stream uses `fetch + ReadableStream` (not native EventSource)
  3. The Synthesis Agent produces a risk score 0–100 that animates from 0 to its final value on render, with per-agent attribution showing weighted contribution
  4. Each agent's findings include real severity badges (critical/warning/info) with a Claude-generated fix suggestion for every finding
  5. Pipeline end-to-end time is logged; Claude API calls retry with exponential backoff on 429/529 responses

**Research flags**:
- LangGraph Send fan-out and `astream_events` v2 API — spike recommended before implementation
- `Annotated[list, operator.add]` reducer pattern must be defined on state schema before any agent node
- `X-Accel-Buffering: no` header required on StreamingResponse to prevent proxy buffering
- `fetch + ReadableStream` (not native EventSource) — EventSource cannot send POST bodies or Authorization headers

**Plans**: TBD

---

### Phase 6: Semantic Code Search

**Goal**: Natural language query returns ranked code results combining pgvector HNSW similarity and Neo4j graph proximity via Reciprocal Rank Fusion; CMD+K search accessible from any page; no-results state never blank
**Depends on**: Phase 2 (embeddings written during ingestion) and Phase 3 (Neo4j live for graph proximity)
**Requirements**: SRCH-01, SRCH-02, SRCH-03, SRCH-04, SRCH-05, SRCH-06, SRCH-07, SRCH-08, SRCH-09

**Success Criteria** (what must be TRUE):
  1. `POST /api/search` returns results from the pgvector HNSW index in ranked order; each result includes file path breadcrumb, function/class name, code snippet, and relevance score
  2. Hybrid RRF reranking produces different result ordering than pure vector cosine similarity (confirmed by comparing raw vector results vs final ranked output)
  3. CMD+K focuses the search bar from any page in the application
  4. Code snippets render with syntax highlighting via highlight.js
  5. A query with no matches shows "No matches found in [repo name]" with the exact query reflected — the page is never blank

**Research flags**:
- HNSW index (`m=16, ef_construction=64`) — verify with `EXPLAIN` during implementation
- RRF formula: `1.0 / (60 + rank)` per method; merge ranked lists — never raw score addition
- pgvector column must be `Vector(1024)` to match voyage-code-3 `output_dimension=1024`

**UI hint**: yes
**Plans**: TBD

---

### Phase 7: Testing + Documentation

**Goal**: Pytest suite verifies the complete system with real database connections and real data; README enables a developer with no prior context to run the project cold and see real outputs
**Depends on**: Phase 6 (all features complete)
**Requirements**: TEST-01, TEST-02, TEST-03, TEST-04, TEST-05, DOC-01, DOC-02, DOC-03, DOC-04

**Success Criteria** (what must be TRUE):
  1. `pytest` exits with 50 or more passing tests — no skips counted toward the minimum
  2. Graph ingestion tests use a real Neo4j connection with no mocks on core logic; test cases cover node creation, relationship resolution, and uniqueness constraints
  3. All API endpoints have integration tests against real databases (PostgreSQL + Neo4j + Redis); agent output schema validation tests confirm Synthesis Agent structured output
  4. Auth flow tests cover register, login, protected route rejection, and token revalidation via `/api/auth/me`
  5. README contains: ASCII architecture diagram, `docker compose up` setup steps, and at least 3 real `curl` examples with actual response payloads captured from a live ingested repo

**Research flags**: Standard pytest-asyncio + httpx patterns — no research sub-phase needed.
**Plans**: TBD

---

## Coverage Map

| Requirement | Phase |
|-------------|-------|
| INFRA-01 | Phase 1 |
| INFRA-02 | Phase 1 |
| INFRA-03 | Phase 1 |
| INFRA-04 | Phase 1 |
| INFRA-05 | Phase 1 |
| INFRA-06 | Phase 1 |
| INGEST-01 | Phase 2 |
| INGEST-02 | Phase 2 |
| INGEST-03 | Phase 2 |
| INGEST-04 | Phase 2 |
| INGEST-05 | Phase 2 |
| INGEST-06 | Phase 2 |
| INGEST-07 | Phase 2 |
| INGEST-08 | Phase 2 |
| INGEST-09 | Phase 2 |
| INGEST-10 | Phase 2 |
| INGEST-11 | Phase 2 |
| GRAPH-01 | Phase 3 |
| GRAPH-02 | Phase 3 |
| GRAPH-03 | Phase 3 |
| GRAPH-04 | Phase 3 |
| GRAPH-05 | Phase 3 |
| GRAPH-06 | Phase 3 |
| GRAPH-07 | Phase 3 |
| GRAPH-08 | Phase 3 |
| AUTH-01 | Phase 3 |
| AUTH-02 | Phase 3 |
| AUTH-03 | Phase 3 |
| AUTH-04 | Phase 3 |
| AUTH-05 | Phase 3 |
| UI-01 | Phase 3 |
| UI-02 | Phase 3 |
| UI-03 | Phase 3 |
| VIZ-01 | Phase 4 |
| VIZ-02 | Phase 4 |
| VIZ-03 | Phase 4 |
| VIZ-04 | Phase 4 |
| VIZ-05 | Phase 4 |
| VIZ-06 | Phase 4 |
| VIZ-07 | Phase 4 |
| UI-04 | Phase 4 |
| UI-05 | Phase 4 |
| UI-06 | Phase 4 |
| UI-07 | Phase 4 |
| UI-09 | Phase 4 |
| PR-01 | Phase 5 |
| PR-02 | Phase 5 |
| PR-03 | Phase 5 |
| PR-04 | Phase 5 |
| PR-05 | Phase 5 |
| PR-06 | Phase 5 |
| PR-07 | Phase 5 |
| PR-08 | Phase 5 |
| PR-09 | Phase 5 |
| PR-10 | Phase 5 |
| PR-11 | Phase 5 |
| PR-12 | Phase 5 |
| PR-13 | Phase 5 |
| PR-14 | Phase 5 |
| UI-08 | Phase 5 |
| SRCH-01 | Phase 6 |
| SRCH-02 | Phase 6 |
| SRCH-03 | Phase 6 |
| SRCH-04 | Phase 6 |
| SRCH-05 | Phase 6 |
| SRCH-06 | Phase 6 |
| SRCH-07 | Phase 6 |
| SRCH-08 | Phase 6 |
| SRCH-09 | Phase 6 |
| TEST-01 | Phase 7 |
| TEST-02 | Phase 7 |
| TEST-03 | Phase 7 |
| TEST-04 | Phase 7 |
| TEST-05 | Phase 7 |
| DOC-01 | Phase 7 |
| DOC-02 | Phase 7 |
| DOC-03 | Phase 7 |
| DOC-04 | Phase 7 |

**Total mapped: 78/78**

---

## Progress Table

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Infrastructure Foundation | 4/4 | Complete | 2026-07-20 |
| 2. Ingestion Pipeline | 5/5 | Complete | 2026-08-04 |
| 3. Graph Query API + Auth | 1/1 | Complete | 2026-08-04 |
| 4. D3.js Graph Visualizer | 1/1 | Complete | 2026-08-04 |
| 5. LangGraph PR Review Pipeline | 1/1 | Complete | 2026-08-04 |
| 6. Semantic Code Search | 1/1 | Complete | 2026-08-04 |
| 7. Testing + Documentation | 1/1 | Complete | 2026-08-04 |

---

*Roadmap created: 2026-06-29*
*Last updated: 2026-06-29 after initial creation*
