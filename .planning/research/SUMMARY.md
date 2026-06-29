# Project Research Summary

**Project:** CodeIntelli - Codebase Intelligence Platform
**Domain:** Graph-native code analysis + multi-agent AI PR review
**Researched:** 2026-06-29
**Confidence:** MEDIUM

## Executive Summary

CodeIntelli is a portfolio-grade codebase intelligence platform that ingests GitHub repositories, models their structure as a Neo4j property graph, and exposes that intelligence through a React/TypeScript frontend with D3.js visualization, a LangGraph multi-agent PR review pipeline, and semantic code search powered by pgvector. The platform differentiates from Sourcegraph (no graph DB), CodeScene (implicit git-history graph only), and GitHub Copilot Review (opaque black box) by making the code graph explicit and queryable, showing per-agent reasoning over real diffs, and combining vector similarity with graph proximity re-ranking. The recommended build approach is strict dependency-order construction: infrastructure first, then ingestion pipeline, then graph query API, then AI and search layers. Nothing in the AI or search tiers can be demonstrated without a populated Neo4j graph.

The recommended technology decisions are well-established with one critical correction: **Claude API has no embeddings endpoint**. Anthropic's official partner is Voyage AI -- use `voyage-code-3` (December 2024), SOTA on 32 code retrieval benchmarks, 32K context, 1024-dimensional output matching the `Vector(1024)` pgvector column. Every other mandated technology (FastAPI, LangGraph, Neo4j, PostgreSQL/pgvector, Redis, React, D3.js) is the correct choice with specific version constraints and dead packages documented in STACK.md.

The top implementation risks are: (1) silent data loss from missing LangGraph state reducers -- last-write-wins silently discards 2 of 3 agents findings; (2) Neo4j OOM from default 512MB Docker heap; (3) broken SSE in PR review if native EventSource is used instead of fetch + ReadableStream (EventSource cannot send POST bodies or Authorization headers); (4) tree-sitter API break at 0.23 that invalidates all pre-0.23 tutorials. All four are preventable with correct initial setup and will cause rewrites if discovered late.

---

## Key Findings

### Recommended Stack

The backend runs Python 3.12 + FastAPI >=0.136.1 (built-in SSE, Pydantic v2) + uvicorn[standard]. Databases: Neo4j 5.x Community (graph), PostgreSQL 16 with pgvector 0.7+ (relational + vector), Redis 7 with redis[hiredis] via redis.asyncio namespace. Background jobs: ARQ (async-native, Redis-backed); Celery excluded. LangGraph >=1.2.6 orchestrates the 3-agent pipeline; anthropic >=0.40 calls claude-sonnet-4-6; voyageai calls voyage-code-3 for embeddings. AST parsing: tree-sitter >=0.25 with individual language packages. Auth: PyJWT >=2.8.0. Frontend: React 18 + TypeScript 5 + Vite 5 + Tailwind v3.4 + raw D3.js v7 + Framer Motion v11 + TanStack Query v5.

**Dead packages -- never install:**
- `aioredis` -- use `redis.asyncio` (part of `redis[hiredis] >=5.0`)
- `python-jose` -- use `PyJWT >=2.8.0`
- `py-tree-sitter-languages` -- abandoned; use individual `tree-sitter-*` packages

**Core technologies:**
- `FastAPI >=0.136.1`: HTTP + SSE -- built-in EventSourceResponse, Pydantic v2
- `neo4j >=5.28` (AsyncGraphDatabase): graph store -- never share AsyncSession across tasks
- `pgvector/pgvector:pg16` Docker image: vector search -- pre-installed extension, no custom Dockerfile
- `voyageai` / `voyage-code-3`: embeddings -- Anthropic official partner; SOTA code retrieval; 1024-dim
- `langgraph >=1.2.6`: agent orchestration -- parallel fan-out with Send, astream_events for SSE
- `tree-sitter >=0.25` + language packages: AST parsing -- Language(module.language()) API (0.23+ only)
- `arq >=0.28.0`: background jobs -- async-native; Redis-backed; persistence + retries
- `redis[hiredis] >=5.0` (redis.asyncio): cache + pub/sub -- 10x faster via hiredis
- `PyJWT >=2.8.0`: JWT auth -- FastAPI official recommendation as of 2024
- `D3.js v7` (raw): graph viz -- full DOM control for click panel + search overlay

### Expected Features

**Must have (table stakes):**
- GitHub repo ingestion (clone, AST parse, Neo4j graph)
- Interactive D3.js dependency graph (static image unacceptable)
- Graph query API: /dependencies, /callers, /hotspots, /orphans
- Multi-agent PR review with structured output
- JWT-protected API with token in memory (not localStorage)
- Real-time ingestion progress via SSE (polling unacceptable)
- query_time_ms on every API response
- Docker Compose single-command startup
- Empty states with icon + headline + CTA (no blank screens)

**Should have (differentiators):**
- Hybrid semantic search: vector similarity + graph proximity re-ranking via Reciprocal Rank Fusion
- Blast radius API: parameterized Cypher traversal returning risk-weighted caller chain
- SSE streaming of per-agent reasoning steps (terminal-style log panel)
- Structured risk score 0-100 with per-agent attribution
- Orphan detection: zero in-degree function nodes (dead code candidates)
- Ingestion pipeline metrics: files ingested, AST nodes, time elapsed (real numbers)
- Hotspot analysis: high call frequency AND high complexity

**Defer (v2+):**
- Git churn analysis for hotspots (requires git log parsing)
- Change coupling visualization (co-evolved files, CodeScene-style)
- Multi-repo cross-repository analysis

### Architecture Approach

Strict layered architecture: React frontend communicates exclusively with FastAPI via HTTP and SSE; FastAPI routes to Neo4j (graph queries), PostgreSQL (job state + embeddings), and Redis (cache + pub/sub); ARQ worker runs ingestion and publishes progress via Redis pub/sub. Ingestion is a two-pass process: Pass 1 builds a global symbol table of all FQNs; Pass 2 resolves cross-file CALLS edges. Embeddings at function level (not file level) stored in pgvector with HNSW index. LangGraph uses Send for true parallel fan-out and astream_events for SSE. Hybrid search uses Reciprocal Rank Fusion -- never raw score addition.

**Major components:**
1. **Ingestion Pipeline** (ARQ worker) -- clone, AST parse, two-pass call resolution, Neo4j write (<=500 nodes/tx), voyage-code-3 embeddings, pgvector write
2. **Neo4j Graph Store** -- Repository/File/Class/Function nodes; CALLS, CONTAINS, IMPORTS, EXTENDS; full-text index + uniqueness constraints
3. **FastAPI API Layer** -- Redis-cached graph endpoints (5-min TTL); SSE for ingestion and agents; JWT middleware all routes
4. **LangGraph 3-Agent Pipeline** -- Security + Dependency Impact + Code Quality via Send fan-out; Synthesis Agent with Annotated[list, operator.add] reducer
5. **Semantic Search** -- pgvector HNSW + Neo4j 2-hop proximity; Reciprocal Rank Fusion re-ranking
6. **React Frontend** -- D3.js SVG graph (canvas fallback >300 nodes); fetch + ReadableStream for PR review SSE; @microsoft/fetch-event-source for ingestion SSE

### Critical Pitfalls

1. **LangGraph parallel state reducer missing** -- without `Annotated[list, operator.add]` on every field parallel agents write, last-write-wins silently overwrites 2 of 3 agents findings. Synthesis Agent computes risk from 1 agent. Define state schema with reducers before writing any agent node.

2. **Neo4j Docker OOM** -- default heap.max_size=512MB OOMs on real repositories. Set `NEO4J_server_memory_heap_max__size=2G` and `NEO4J_server_memory_pagecache_size=1G` in docker-compose.yml before any data is written. Batch all writes at <=500 nodes/tx.

3. **tree-sitter API break at 0.23** -- `Language.build_library()` removed; all pre-0.23 tutorials wrong. Use `Language(tspython.language())` pattern. Check `root_node.has_error` after every parse -- ERROR nodes propagate silently into Neo4j.

4. **Wrong SSE client pattern** -- Native EventSource cannot send Authorization headers and only supports GET. PR review is POST. Use `fetch + ReadableStream` for PR review; `@microsoft/fetch-event-source` for ingestion progress (JWT header required). Retrofitting the frontend is expensive.

5. **Claude API has no embeddings endpoint** -- Use `voyageai.AsyncClient` with `voyage-code-3` and `output_dimension=1024`. pgvector column must be `Vector(1024)`. Any reference to Claude embeddings will fail at runtime.

6. **pgvector hybrid scoring** -- never add raw cosine similarity (range 0-2) to graph proximity score (range 0-1). Use Reciprocal Rank Fusion: `1.0 / (60 + rank)` per method, merge ranked lists.

7. **D3.js SVG performance cliff** -- SVG collapses at ~300+ nodes (force tick triggers 300+ synchronous DOM mutations). Build canvas fallback path from day one; do not retrofit.

---

## Implications for Roadmap

### Phase 1: Infrastructure Foundation
**Rationale:** Neo4j heap must be configured at container creation -- changing it later requires destroying the volume. All services must be healthy before any connecting code runs. Dead package pitfalls must be avoided from the first requirements.txt.
**Delivers:** Docker Compose (Neo4j 2G heap, PostgreSQL + pgvector extension, Redis, backend, ARQ worker, frontend dev server). Alembic initial migration with CREATE EXTENSION IF NOT EXISTS vector. Neo4j index + constraint creation script. Service health checks (HTTP 7474 for Neo4j -- not neo4j status binary). VOYAGE_API_KEY in env.
**Avoids:** Neo4j OOM, Neo4j health check false negatives, slow WSL2 filesystem, aioredis dead package
**Research flag:** Standard patterns -- skip research phase.

### Phase 2: Ingestion Pipeline
**Rationale:** Critical path. Graph API, D3 visualizer, semantic search, and PR review are all blocked until at least one real repository is successfully ingested.
**Delivers:** tree-sitter AST parser (Python/JS/TS/Java with Language(module.language()) pattern), two-pass cross-file call resolution, Neo4j batched writer (<=500 nodes/tx), voyage-code-3 embedding generation, pgvector HNSW write, ARQ job state machine, Redis pub/sub progress broadcast, GET /ingest/{job_id}/stream SSE endpoint, POST /ingest trigger.
**Avoids:** tree-sitter API break, ERROR node propagation (has_error check), unbatched Neo4j transactions, IVFFlat index (use HNSW from first migration)
**Research flag:** Cross-file call resolution tradeoffs; APOC vs Python-loop batching. Consider research sub-phase.

### Phase 3: Graph Query API
**Rationale:** With Neo4j populated, endpoints can be built and tested against real data. Redis caching applied here -- query_time_ms depends on instrumenting cache hit vs miss timing.
**Delivers:** /dependencies, /callers, /hotspots, /orphans, /blast-radius endpoints. Redis 5-min TTL cache. query_time_ms in every response via middleware. Parameterized Cypher only.
**Avoids:** Cypher full-graph scans -- verify every query with EXPLAIN before shipping.
**Research flag:** Standard patterns -- skip research phase.

### Phase 4: JWT Auth
**Rationale:** Cross-cutting concern. Must protect graph query endpoints before the D3 frontend connects.
**Delivers:** POST /auth/register, POST /auth/login, GET /auth/me. FastAPI Depends JWT middleware. Token in React memory (not localStorage). GET /auth/me called on page load to revalidate.
**Avoids:** python-jose dead package; localStorage token storage
**Research flag:** Standard patterns -- skip research phase.

### Phase 5: D3.js Graph Visualizer
**Rationale:** With graph API + auth live, the frontend consumes real data. D3 must be built against the actual API response shape.
**Delivers:** Force-directed SVG graph (nodes sized by degree, colored by type), canvas fallback >300 nodes, click panel, search filter overlay, hotspot toggle. All data from live graph API.
**Avoids:** SVG performance cliff -- build canvas fallback from day one; react-force-graph wrapper (cannot support required DOM interactions)
**Research flag:** Canvas rendering fallback with D3 force simulation is non-trivial. Recommend spike before full implementation.

### Phase 6: LangGraph PR Review Pipeline
**Rationale:** Most complex feature. Requires graph API live (agents query Neo4j for dependency context). Must be built after auth so SSE endpoint is protected from creation.
**Delivers:** 3-agent parallel graph (Security, Dependency Impact, Code Quality) via Send fan-out. Synthesis Agent with risk score 0-100 and per-agent attribution. SSE via fetch + ReadableStream (POST body -- NOT EventSource). X-Accel-Buffering: no on StreamingResponse. Exponential backoff on Claude 429/529.
**Avoids:** Missing state reducers (Annotated[list, operator.add]), SSE proxy buffering (X-Accel-Buffering: no), native EventSource for POST SSE, simultaneous Claude rate limit exhaustion
**Research flag:** LangGraph Send fan-out, astream_events v2, checkpoint + SSE integration. Recommend research sub-spike.

### Phase 7: Semantic Code Search
**Rationale:** Depends on embeddings written to pgvector during Phase 2. Hybrid re-ranking requires both pgvector and Neo4j live.
**Delivers:** POST /search endpoint. pgvector HNSW index (cosine ops). Hybrid RRF re-ranking (vector ANN top-30 + Neo4j 2-hop neighborhood). Search results UI with source preview.
**Avoids:** IVFFlat index (HNSW only), naive score addition (RRF only -- 1.0 / (60 + rank))
**Research flag:** RRF tuning and HNSW performance -- verify with EXPLAIN during implementation.

### Phase 8: Tests + README
**Rationale:** Test suite verifies the complete system with real data. 50+ Pytest tests required.
**Delivers:** Pytest suite (graph ingestion, API endpoints, agent output schema validation). README with ASCII architecture diagram, setup steps, real curl examples with real output.
**Research flag:** Standard patterns -- skip research phase.

### Phase Ordering Rationale

- Infrastructure before everything: Neo4j heap set at container creation; changing later destroys the volume
- Ingestion before graph API: endpoints return empty results without data; real data catches schema mismatches early
- Graph API before frontend: D3 must be built against actual API response shape; mocked data creates late integration bugs
- Auth before LangGraph: SSE endpoint for PR review must be JWT-protected from creation
- LangGraph before semantic search: higher complexity and risk; complete while momentum is fresh
- Inline unit tests for AST parsing and graph schema should be written alongside Phases 2-3

### Research Flags

Needs research phase during planning:
- **Phase 2 (Ingestion):** Cross-file call resolution accuracy; APOC batch strategy vs Python-loop batching
- **Phase 5 (D3 Visualizer):** Canvas rendering fallback with D3 force simulation -- spike recommended
- **Phase 6 (LangGraph Agents):** Send fan-out, astream_events v2, checkpoint + SSE integration

Standard patterns (skip research phase):
- **Phase 1 (Infrastructure):** Docker Compose well-documented
- **Phase 3 (Graph Query API):** Cypher + Redis caching standard
- **Phase 4 (Auth):** JWT + FastAPI Depends standard
- **Phase 8 (Tests + README):** pytest-asyncio + httpx standard

---

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | MEDIUM | All packages verified against PyPI and official docs. Dead packages confirmed abandoned. Voyage AI confirmed against Anthropic docs. |
| Features | MEDIUM | Competitive landscape cross-checked against Sourcegraph, CodeScene, GitHub Copilot, SonarQube, Nx. Embedding model resolved to voyage-code-3. |
| Architecture | MEDIUM | Patterns cross-verified across official docs and production guides. Two-pass call resolution ~85% accuracy is an estimate. Canvas fallback threshold from D3 community benchmarks. |
| Pitfalls | MEDIUM | Critical pitfalls verified against official Neo4j, LangGraph, tree-sitter, Anthropic, and pgvector docs. |

**Overall confidence:** MEDIUM

### Gaps to Address

- **Embedding model**: FEATURES.md initially suggested sentence-transformers; STACK.md resolves to voyage-code-3. Add VOYAGE_API_KEY to docker-compose env and .env.example in Phase 1.

- **tree-sitter package strategy**: ARCHITECTURE.md references tree-sitter-language-pack; STACK.md recommends individual packages. Use individual packages for explicit version pinning. Resolve in Phase 2 planning.

- **ARQ vs BackgroundTasks**: ARCHITECTURE.md uses BackgroundTasks in examples; use ARQ (persistence, retries, cross-restart survival). Resolve in Phase 2 planning.

- **Neo4j heap size**: STACK.md sets 1G; PITFALLS.md recommends 2G based on real-repo OOM analysis. Use 2G in Phase 1 docker-compose.yml.

- **D3.js canvas fallback**: Research flags performance cliff at ~300 nodes but does not provide complete canvas rendering path. Spike needed in Phase 5 planning.

---

## Sources

### Primary (official docs)
- https://docs.anthropic.com/en/docs/build-with-claude/embeddings -- no Claude embeddings endpoint; Voyage AI recommended
- https://blog.voyageai.com/2024/12/04/voyage-code-3/ -- model specs, benchmarks, dimension options
- https://github.com/tree-sitter/py-tree-sitter/releases -- API changes at 0.23; Language.build_library() removal
- https://neo4j.com/docs/api/python-driver/current/async_api.html -- AsyncGraphDatabase, AsyncSession thread-safety
- https://neo4j.com/docs/operations-manual/current/performance/memory-configuration/ -- heap + pagecache settings
- https://neo4j.com/docs/cypher-manual/current/indexes/syntax/ -- index syntax, EXPLAIN usage
- https://fastapi.tiangolo.com/release-notes/ -- 0.135+ built-in SSE
- https://github.com/fastapi/fastapi/discussions/11345 -- PyJWT replacing python-jose
- https://redis.readthedocs.io/en/stable/examples/asyncio_examples.html -- aioredis deprecation
- https://platform.claude.ai/docs/en/api/rate-limits -- 429 vs 529, retry-after header

### Secondary (community, cross-verified)
- https://dev.to/kasi_viswanath/streaming-ai-agent-with-fastapi-langgraph-2025-26-guide-1nkn -- astream_events v2
- Parallel Nodes in LangGraph (Medium) -- Send fan-out, reducer behavior
- https://aws.amazon.com/blogs/database/optimize-generative-ai-applications-with-pgvector-indexing-a-deep-dive-into-ivfflat-and-hnsw-techniques/ -- HNSW vs IVFFlat
- https://micelclaw.com/blog/hybrid-search-rrf/ -- RRF implementation
- https://neo4j.com/blog/developer/enhancing-hybrid-retrieval-graphrag-python-package/ -- Neo4j + pgvector hybrid
- https://graphaware.com/blog/scale-up-your-d3-graph-visualisation-webgl-canvas-with-pixi-js/ -- SVG cliff, canvas fallback

### Competitive Analysis
- https://sourcegraph.com/blog/code-search-to-code-intelligence -- feature benchmarking
- https://codescene.com/product/behavioral-code-analysis -- hotspot/coupling features
- https://github.blog/changelog/2026-06-25-copilot-code-review-analysis-depth-and-efficiency-updates/ -- AI PR review baseline

---
*Research completed: 2026-06-29*
*Ready for roadmap: yes*
