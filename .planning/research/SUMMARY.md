# Project Research Summary — Codebase Intelligence Platform

**Date:** 2026-06-29
**Sources:** STACK.md, FEATURES.md, ARCHITECTURE.md, PITFALLS.md

---

## Key Findings

### 1. Critical Spec Corrections (must address before implementation)

| Issue | Original Spec | Correct Approach |
|-------|--------------|------------------|
| Embeddings | "Claude API" | Claude has **no embeddings endpoint**. Use `voyage-code-3` (Voyage AI — Anthropic's official partner, SOTA on 32 code benchmarks, 32K context, 1024-dim) |
| Redis client | `aioredis` | `aioredis` is dead/merged. Use `redis.asyncio` from `redis[hiredis]>=4.2` |
| JWT library | `python-jose` | Abandoned ~3 years. Use `PyJWT>=2.8.0` (FastAPI docs migrated in 2024) |
| tree-sitter API | `Language.build_library()` | Broke at 0.23. New: `Language(tspython.language())` with `tree-sitter-python`, `tree-sitter-javascript`, `tree-sitter-typescript`, `tree-sitter-java` as PyPI packages |
| SSE for PR review | `EventSource` | EventSource is GET-only, can't send JWT headers. Use `fetch + ReadableStream` for POST SSE. Use `@microsoft/fetch-event-source` for GET SSE with auth headers |
| Ingestion jobs | `FastAPI BackgroundTasks` | No persistence, no retries, dies on crash. Use ARQ (async, Redis-backed, simpler than Celery) |
| PostgreSQL Docker image | `postgres:16` | Use `pgvector/pgvector:pg16` — extension pre-installed |

### 2. Stack (pinned versions, 2025-current)

**Backend:**
- FastAPI 0.115+ with `asyncio` throughout
- SQLAlchemy 2.0 async + asyncpg
- PyJWT 2.8+
- neo4j 5.x Python driver (connection pooling built-in)
- ARQ 0.25+ for background ingestion jobs
- redis[hiredis] 5.x — `import redis.asyncio as aioredis`
- voyageai 0.3+ (for `voyage-code-3` embeddings)
- tree-sitter 0.23+ with `tree-sitter-python`, `tree-sitter-javascript`, `tree-sitter-typescript`, `tree-sitter-java`
- LangGraph 1.2.6 with `astream_events(input, version="v2")`

**Frontend:**
- React 18 + TypeScript 5
- Tailwind CSS 3.4
- D3.js 7 (SVG for <300 nodes, canvas fallback for larger graphs)
- Framer Motion 11
- `@microsoft/fetch-event-source` for SSE with auth headers
- highlight.js for code syntax highlighting

**Infrastructure:**
- Neo4j 5.x — `neo4j:5` Docker image, **must set** `NEO4J_server_memory_heap_max__size=2G` and `NEO4J_server_memory_pagecache_size=1G`
- PostgreSQL 16 — `pgvector/pgvector:pg16` image (not bare postgres)
- Redis 7.x
- ARQ worker as separate Compose service (same image, different CMD)

### 3. Neo4j Graph Schema

**Nodes:**
- `Repository` — {name, url, language, file_count, ingested_at}
- `File` — {path, language, line_count, fqn}
- `Class` — {name, fqn, line_start, line_end, file_path}
- `Function` — {name, fqn, line_start, line_end, params, cyclomatic_complexity}
- `Import` — {name, source, alias}

**Relationships:**
- `(:Repository)-[:CONTAINS]->(:File)`
- `(:File)-[:CONTAINS]->(:Class|:Function|:Import)`
- `(:Class)-[:CONTAINS]->(:Function)`
- `(:Function)-[:CALLS]->(:Function)` — resolved via two-pass FQN symbol table
- `(:File)-[:IMPORTS]->(:Import)`
- `(:Class)-[:EXTENDS]->(:Class)`
- `(:Class)-[:IMPLEMENTS]->(:Class)`

**Indexes (must create before ingestion):**
```cypher
CREATE CONSTRAINT repo_url IF NOT EXISTS FOR (r:Repository) REQUIRE r.url IS UNIQUE;
CREATE CONSTRAINT file_fqn IF NOT EXISTS FOR (f:File) REQUIRE f.fqn IS UNIQUE;
CREATE CONSTRAINT func_fqn IF NOT EXISTS FOR (f:Function) REQUIRE f.fqn IS UNIQUE;
CREATE CONSTRAINT class_fqn IF NOT EXISTS FOR (c:Class) REQUIRE c.fqn IS UNIQUE;
CREATE INDEX file_path IF NOT EXISTS FOR (f:File) ON (f.path);
```

**Write pattern:** Always use `MERGE` on `fqn` for idempotent ingestion.

### 4. LangGraph Architecture

- `StateGraph` with parallel fan-out via `Send` API
- 3 parallel agent nodes (Security, DependencyImpact, CodeQuality) fan out from `analyze` node
- `Annotated[list, operator.add]` on ALL shared state list fields — without this, last agent to finish silently overwrites others
- Synthesis node runs after all 3 complete via `add_edge`
- Streaming: `graph.astream_events(input, version="v2")` in FastAPI async generator → `StreamingResponse`
- Frontend: `fetch + ReadableStream` (POST) — parse SSE chunks manually

### 5. pgvector / Semantic Search

- Index type: **HNSW** (not IVFFlat) — supports online inserts for incremental ingestion, ~40% lower latency
- Default params: `m=16, ef_construction=64`
- Embed at function level: signature + docstring + first 512 tokens of body
- Hybrid reranking: cosine similarity score + graph proximity bonus from Neo4j neighbor traversal → RRF (Reciprocal Rank Fusion), not raw score addition
- Must run `CREATE EXTENSION IF NOT EXISTS vector` as first Alembic migration
- Register async handler: `register_vector_async` in asyncpg event listener

### 6. Job Progress Architecture

- PostgreSQL `jobs` table: state machine `queued → cloning → parsing → graphing → embedding → complete | failed`
- Redis pub/sub: per-job channel `job:{job_id}:progress` for real-time events
- SSE endpoint: subscribe to Redis channel; check PostgreSQL status on connect to handle late-joining clients
- ARQ worker picks up jobs from Redis queue, updates both PostgreSQL and publishes to Redis channel

### 7. Critical Pitfalls

| Pitfall | Prevention |
|---------|-----------|
| Neo4j Docker OOM | Set `heap_max=2G`, `pagecache=1G` in Phase 1 docker-compose.yml |
| LangGraph parallel state overwrite | `Annotated[list, operator.add]` on every shared state field |
| EventSource can't send JWT headers | Use `@microsoft/fetch-event-source` for GET SSE; `fetch + ReadableStream` for POST SSE |
| tree-sitter Docker build failure | Use pre-compiled `tree-sitter-*` PyPI packages, not per-language grammar compilation |
| D3.js SVG cliff at ~300 nodes | Build canvas fallback in Phase 4 alongside SVG, not after |
| Cross-file call resolution | Two-pass: collect all FQNs first, then resolve calls (Phase 2) |
| pgvector extension missing | `pgvector/pgvector:pg16` image + first Alembic migration |
| ARQ worker not in Compose | ARQ runs as separate `worker` service in docker-compose.yml |

---

## Implications for Roadmap

### Phase 1 — Infrastructure (Docker Compose)
Must include: Neo4j memory env vars, `pgvector/pgvector:pg16` image, ARQ worker service, health checks for all services (Neo4j is slow to start), named volumes for data persistence, Redis connection pool via `lifespan` hook in FastAPI.

### Phase 2 — Ingestion Pipeline
Must include: Create all 4 Cypher indexes before first write, two-pass AST parsing (FQNs first, call resolution second), APOC batch transactions (500 records/tx), tree-sitter 0.23 API pattern, graceful handling of parse errors (`root_node.has_error`), ARQ job with PostgreSQL state machine + Redis pub/sub.

### Phase 3 — Graph Query API
Redis caching decorator, parameterized Cypher (no string concat), `query_time_ms` in every response.

### Phase 4 — Auth + D3 Visualizer
JWT with PyJWT (not python-jose). D3.js force simulation with canvas fallback built from the start (not retrofitted). `@microsoft/fetch-event-source` for SSE endpoints that need auth headers.

### Phase 5 — LangGraph PR Review Pipeline
`Annotated[list, operator.add]` state reducer defined before any agent node. `fetch + ReadableStream` on frontend (POST endpoint). Exponential backoff on Claude API calls. Risk score computed in synthesis node from all 3 agents' findings.

### Phase 6 — Semantic Search
`voyage-code-3` for embeddings (not Claude API). HNSW index created in Alembic. RRF hybrid reranking. CMD+K search shortcut, progressive result rendering.

### Phase 7 — Tests + Docs
50+ Pytest tests. README ASCII diagram. `.env.example`. Real API call examples against a real repo.

---

## Sources

- STACK.md — PyPI docs, FastAPI migration guides, LangGraph 1.2.6 release notes, Neo4j Python driver docs
- FEATURES.md — Sourcegraph, CodeScene, GitHub Copilot Code Review analysis
- ARCHITECTURE.md — LangGraph streaming patterns, Neo4j schema conventions, pgvector HNSW benchmarks
- PITFALLS.md — Neo4j GitHub issues, LangGraph state reducer docs, tree-sitter 0.23 release notes
