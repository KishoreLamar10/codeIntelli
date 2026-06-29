# Requirements: Codebase Intelligence Platform

**Defined:** 2026-06-29
**Core Value:** Real codebase intelligence — the graph IS the codebase, every agent operates on real diffs, every metric is computed from actual data

## v1 Requirements

### Infrastructure

- [ ] **INFRA-01**: Single `docker compose up` starts all services: Neo4j, PostgreSQL (pgvector), Redis, FastAPI, ARQ worker, React dev server
- [ ] **INFRA-02**: Neo4j configured with `heap_max=2G`, `pagecache=1G` to prevent OOM on real repos
- [ ] **INFRA-03**: PostgreSQL uses `pgvector/pgvector:pg16` image with `vector` extension enabled via first Alembic migration
- [ ] **INFRA-04**: ARQ worker runs as a separate Compose service (same image, `arq worker` command)
- [ ] **INFRA-05**: All services have health checks; FastAPI waits for Neo4j/PostgreSQL/Redis before accepting requests
- [ ] **INFRA-06**: `.env.example` committed; no secrets hardcoded anywhere

### Authentication

- [ ] **AUTH-01**: User can register with email and password
- [ ] **AUTH-02**: User can log in and receive a JWT access token
- [ ] **AUTH-03**: JWT token stored in memory (not localStorage); refreshed via `GET /api/auth/me` on page load
- [ ] **AUTH-04**: All API routes are protected; unauthenticated requests return 401
- [ ] **AUTH-05**: Login page shows real error messages from the API (not generic "something went wrong")

### Ingestion Pipeline

- [ ] **INGEST-01**: User pastes a real GitHub repo URL; system clones it to a temp directory
- [ ] **INGEST-02**: AST parsing covers Python, JavaScript, TypeScript, and Java using tree-sitter 0.23+ API (no regex)
- [ ] **INGEST-03**: Extraction captures: files, functions, classes, imports, call relationships, dependency chains
- [ ] **INGEST-04**: Neo4j graph nodes created: Repository, File, Class, Function, Import — all with fqn unique constraint
- [ ] **INGEST-05**: Neo4j graph relationships: CONTAINS, CALLS, IMPORTS, DEPENDS_ON, EXTENDS, IMPLEMENTS
- [ ] **INGEST-06**: Call resolution uses two-pass approach: collect all FQNs first, then resolve CALLS relationships
- [ ] **INGEST-07**: All 4 Cypher indexes created before first write; APOC batch transactions (500 records/tx)
- [ ] **INGEST-08**: Ingestion runs as an ARQ background job; PostgreSQL tracks state: `queued → cloning → parsing → graphing → embedding → complete | failed`
- [ ] **INGEST-09**: Redis pub/sub publishes real-time progress events per job channel
- [ ] **INGEST-10**: Frontend shows live progress bar with current step label and real file count — all from backend
- [ ] **INGEST-11**: Ingestion time (file count + ms) is logged for every repo

### Graph Query API

- [ ] **GRAPH-01**: `GET /api/graph/dependencies?file=x` — returns full dependency chain for a file
- [ ] **GRAPH-02**: `GET /api/graph/callers?function=x` — returns all callers of a function
- [ ] **GRAPH-03**: `GET /api/graph/hotspots` — returns most connected nodes ranked by degree
- [ ] **GRAPH-04**: `GET /api/graph/orphans` — returns files with no dependents (dead code candidates)
- [ ] **GRAPH-05**: All graph query responses include real `query_time_ms` field
- [ ] **GRAPH-06**: All graph endpoints are Redis-cached with 5-minute TTL
- [ ] **GRAPH-07**: All Cypher queries are parameterized — no string concatenation
- [ ] **GRAPH-08**: Every endpoint has Pydantic request/response models

### Graph Visualizer

- [ ] **VIZ-01**: D3.js force-directed graph rendered from real Neo4j data (no fake nodes)
- [ ] **VIZ-02**: Nodes sized by connection degree; color-coded by type (File=indigo, Function=cyan, Class=emerald, Import=amber)
- [ ] **VIZ-03**: Click a node: right panel slides in with real metadata (file path, function count, dependency list, callers)
- [ ] **VIZ-04**: Search bar filters graph in real time; non-matching nodes fade to 10% opacity
- [ ] **VIZ-05**: Zoom, pan, and drag all work smoothly
- [ ] **VIZ-06**: "Hotspots" toggle highlights top 10 most connected nodes with pulsing ring
- [ ] **VIZ-07**: Canvas rendering fallback for graphs with >300 nodes (built alongside SVG, not retrofitted)

### PR Review Pipeline

- [ ] **PR-01**: User pastes a real GitHub PR URL; system fetches the real diff
- [ ] **PR-02**: LangGraph spawns 3 parallel agents via `Send` fan-out: Security Agent, Dependency Impact Agent, Code Quality Agent
- [ ] **PR-03**: Security Agent scans diff for hardcoded secrets, SQL injection patterns, insecure dependency versions
- [ ] **PR-04**: Dependency Impact Agent queries Neo4j to find what existing code is affected by changed files
- [ ] **PR-05**: Code Quality Agent detects real code smells: long functions, duplicated logic, high cyclomatic complexity
- [ ] **PR-06**: LangGraph state uses `Annotated[list, operator.add]` reducer on all shared fields (prevents silent overwrite)
- [ ] **PR-07**: Synthesis Agent aggregates all 3 agents into structured report with risk score 0–100 (weighted findings)
- [ ] **PR-08**: Per-agent findings include real severity: critical/warning/info with suggested fix from Claude
- [ ] **PR-09**: Every agent reasoning step streams via SSE to frontend as it arrives
- [ ] **PR-10**: Frontend renders a terminal-style log panel (dark bg, monospace, color-coded by agent) that fills in real-time
- [ ] **PR-11**: Final report renders below stream with severity badges, collapsible findings, copy-to-clipboard on each suggestion
- [ ] **PR-12**: Risk score animates from 0 to final value on render
- [ ] **PR-13**: PR review pipeline end-to-end time is logged
- [ ] **PR-14**: LangGraph agents have retry logic and timeout handling; Claude API calls use exponential backoff

### Semantic Search

- [ ] **SRCH-01**: All functions and classes embedded using `voyage-code-3` (Voyage AI) — not Claude API
- [ ] **SRCH-02**: Vectors stored in PostgreSQL with pgvector HNSW index (`m=16, ef_construction=64`)
- [ ] **SRCH-03**: `POST /api/search` accepts natural language query; returns ranked results
- [ ] **SRCH-04**: Hybrid reranking: vector cosine similarity + Neo4j graph proximity bonus via RRF
- [ ] **SRCH-05**: Each result includes: file path breadcrumb, function/class name, code snippet, relevance score
- [ ] **SRCH-06**: Code snippets have syntax highlighting via highlight.js
- [ ] **SRCH-07**: CMD+K shortcut focuses search bar from any page
- [ ] **SRCH-08**: No-results state shows query back with "No matches found in [repo name]" — never blank
- [ ] **SRCH-09**: Search query + top result logged for relevance review

### Frontend Design System

- [ ] **UI-01**: Dark theme throughout: bg `#0A0A0F`, surface `#13131A`, border `#1E1E2E`
- [ ] **UI-02**: Accent colors: electric indigo `#6366F1` primary, cyan `#06B6D4` secondary
- [ ] **UI-03**: Typography: Inter for UI text, JetBrains Mono for all code and metrics
- [ ] **UI-04**: Sidebar navigation: fixed left 240px, collapsible to 64px icon-only
- [ ] **UI-05**: All pages fully responsive down to 768px
- [ ] **UI-06**: Loading states use skeleton shimmer (no spinners alone); real progress bars for long jobs
- [ ] **UI-07**: Empty states: icon + headline + CTA button — never blank space or fake data
- [ ] **UI-08**: Severity badges: red `#EF4444` critical, amber `#F59E0B` warning, emerald `#10B981` info
- [ ] **UI-09**: Page transitions use Framer Motion; hover transitions 150ms; panel slides 300ms

### Testing

- [ ] **TEST-01**: Pytest suite with minimum 50 tests
- [ ] **TEST-02**: Graph ingestion tests (real Neo4j connection, no mocks on core logic)
- [ ] **TEST-03**: All API endpoints tested with real database
- [ ] **TEST-04**: Agent output schema validation tests
- [ ] **TEST-05**: Auth flow tests (register, login, protected routes)

### Documentation

- [ ] **DOC-01**: README with ASCII architecture diagram
- [ ] **DOC-02**: README setup steps: prerequisites, `docker compose up`, how to ingest a repo
- [ ] **DOC-03**: README real example API calls run against a real repo (with actual response payloads)
- [ ] **DOC-04**: `.env.example` with all required env vars and descriptions

## v2 Requirements

### Future Enhancements

- Multi-repo federation (query across multiple ingested repos)
- CI/CD webhook integration (auto-trigger PR review on new PRs)
- IDE plugin (VS Code extension surfacing graph data inline)
- Incremental re-ingestion (only re-parse changed files)
- Export graph as JSON/CSV
- User workspace with saved repos and search history

## Out of Scope

| Feature | Reason |
|---------|--------|
| OAuth / social login | JWT email/password sufficient for portfolio demo |
| Mobile app | Web-first, responsive to 768px only |
| Multi-tenant / team workspaces | Single-user for portfolio scope |
| Static analysis rule engine | Not the thesis — thesis is graph-based intelligence |
| License compliance scanning | Scope creep, separate domain |
| Real-time collaborative editing | High complexity, not core to value |
| Production cloud deployment | Docker Compose local demo is the target |
| LSP implementation | Would require full language server — out of scope |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| INFRA-01 | Phase 1 | Pending |
| INFRA-02 | Phase 1 | Pending |
| INFRA-03 | Phase 1 | Pending |
| INFRA-04 | Phase 1 | Pending |
| INFRA-05 | Phase 1 | Pending |
| INFRA-06 | Phase 1 | Pending |
| INGEST-01 | Phase 2 | Pending |
| INGEST-02 | Phase 2 | Pending |
| INGEST-03 | Phase 2 | Pending |
| INGEST-04 | Phase 2 | Pending |
| INGEST-05 | Phase 2 | Pending |
| INGEST-06 | Phase 2 | Pending |
| INGEST-07 | Phase 2 | Pending |
| INGEST-08 | Phase 2 | Pending |
| INGEST-09 | Phase 2 | Pending |
| INGEST-10 | Phase 2 | Pending |
| INGEST-11 | Phase 2 | Pending |
| GRAPH-01 | Phase 3 | Pending |
| GRAPH-02 | Phase 3 | Pending |
| GRAPH-03 | Phase 3 | Pending |
| GRAPH-04 | Phase 3 | Pending |
| GRAPH-05 | Phase 3 | Pending |
| GRAPH-06 | Phase 3 | Pending |
| GRAPH-07 | Phase 3 | Pending |
| GRAPH-08 | Phase 3 | Pending |
| AUTH-01 | Phase 3 | Pending |
| AUTH-02 | Phase 3 | Pending |
| AUTH-03 | Phase 3 | Pending |
| AUTH-04 | Phase 3 | Pending |
| AUTH-05 | Phase 3 | Pending |
| UI-01 | Phase 3 | Pending |
| UI-02 | Phase 3 | Pending |
| UI-03 | Phase 3 | Pending |
| VIZ-01 | Phase 4 | Pending |
| VIZ-02 | Phase 4 | Pending |
| VIZ-03 | Phase 4 | Pending |
| VIZ-04 | Phase 4 | Pending |
| VIZ-05 | Phase 4 | Pending |
| VIZ-06 | Phase 4 | Pending |
| VIZ-07 | Phase 4 | Pending |
| UI-04 | Phase 4 | Pending |
| UI-05 | Phase 4 | Pending |
| UI-06 | Phase 4 | Pending |
| UI-07 | Phase 4 | Pending |
| UI-09 | Phase 4 | Pending |
| PR-01 | Phase 5 | Pending |
| PR-02 | Phase 5 | Pending |
| PR-03 | Phase 5 | Pending |
| PR-04 | Phase 5 | Pending |
| PR-05 | Phase 5 | Pending |
| PR-06 | Phase 5 | Pending |
| PR-07 | Phase 5 | Pending |
| PR-08 | Phase 5 | Pending |
| PR-09 | Phase 5 | Pending |
| PR-10 | Phase 5 | Pending |
| PR-11 | Phase 5 | Pending |
| PR-12 | Phase 5 | Pending |
| PR-13 | Phase 5 | Pending |
| PR-14 | Phase 5 | Pending |
| UI-08 | Phase 5 | Pending |
| SRCH-01 | Phase 6 | Pending |
| SRCH-02 | Phase 6 | Pending |
| SRCH-03 | Phase 6 | Pending |
| SRCH-04 | Phase 6 | Pending |
| SRCH-05 | Phase 6 | Pending |
| SRCH-06 | Phase 6 | Pending |
| SRCH-07 | Phase 6 | Pending |
| SRCH-08 | Phase 6 | Pending |
| SRCH-09 | Phase 6 | Pending |
| TEST-01 | Phase 7 | Pending |
| TEST-02 | Phase 7 | Pending |
| TEST-03 | Phase 7 | Pending |
| TEST-04 | Phase 7 | Pending |
| TEST-05 | Phase 7 | Pending |
| DOC-01 | Phase 7 | Pending |
| DOC-02 | Phase 7 | Pending |
| DOC-03 | Phase 7 | Pending |
| DOC-04 | Phase 7 | Pending |

**Coverage:**
- v1 requirements: 78 total (INFRA×6, AUTH×5, INGEST×11, GRAPH×8, VIZ×7, PR×14, SRCH×9, UI×9, TEST×5, DOC×4)
- Mapped to phases: 78
- Unmapped: 0 ✓

**UI requirement phase assignments:**
- UI-01, UI-02, UI-03 → Phase 3 (design tokens established with first login page)
- UI-04, UI-05, UI-06, UI-07, UI-09 → Phase 4 (app shell built with D3 visualizer)
- UI-08 → Phase 5 (severity badges first used in PR Review Pipeline)

---
*Requirements defined: 2026-06-29*
*Last updated: 2026-06-29 — traceability updated with explicit per-requirement phase mapping; UI requirements assigned to specific phases; count corrected from 63 to 78*
