---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
current_phase: 2
current_plan: 1
status: in_progress
last_updated: "2026-07-20T00:00:00.000Z"
progress:
  total_phases: 7
  completed_phases: 1
  total_plans: 4
  completed_plans: 4
  percent: 14
---

# Project State: Codebase Intelligence Platform (CodeIntelli)

**Last updated:** 2026-07-20
**Project:** CodeIntelli — Codebase Intelligence Platform
**Core value:** Real codebase intelligence — the graph IS the codebase, every agent operates on real diffs, every metric is computed from actual data

---

## Project Reference

| Field | Value |
|-------|-------|
| Core value | Graph-native code intelligence with no fake data anywhere |
| Tech stack | FastAPI + Neo4j + PostgreSQL/pgvector + Redis + ARQ + LangGraph + React/D3.js |
| AI models | claude-sonnet-4-6 (agents), voyage-code-3 (embeddings) |
| Infra target | Docker Compose local demo (single `docker compose up`) |
| Auth | JWT in memory — never localStorage |
| Testing floor | 50+ Pytest tests, no mocks on core logic |

---

## Current Position

| Field | Value |
|-------|-------|
| Current phase | 2 |
| Current plan | 1 |
| Phase status | Planning needed |
| Overall progress | 1/7 phases complete |

```
Progress: [###                 ] 14%
Phase 1 [✓✓] Phase 2 [--] Phase 3 [--] Phase 4 [--] Phase 5 [--] Phase 6 [--] Phase 7 [--]
```

---

## Performance Metrics

| Metric | Target | Actual |
|--------|--------|--------|
| Ingestion time (ms) | TBD — real repos | Not yet measured |
| Graph query response (ms) | <100ms (cached) | Not yet measured |
| PR review end-to-end (ms) | TBD — real PRs | Not yet measured |
| Search relevance | Hybrid RRF > pure vector | Not yet measured |
| Pytest pass count | 50+ | 0 |

---

## Accumulated Context

### Key Decisions

| Decision | Rationale | Status |
|----------|-----------|--------|
| voyage-code-3 for embeddings | Claude API has no embeddings endpoint; Voyage AI is Anthropic's official partner; SOTA on 32 code benchmarks | Confirmed |
| ARQ (not Celery) for background jobs | Async-native, Redis-backed, persists across restarts | Confirmed |
| PyJWT (not python-jose) | python-jose abandoned; PyJWT is FastAPI's 2024 recommendation | Confirmed |
| redis.asyncio (not aioredis) | aioredis deprecated; redis[hiredis] >=5.0 includes asyncio namespace | Confirmed |
| Individual tree-sitter language packages | tree-sitter-language-pack abandoned; explicit version pinning per language | Confirmed |
| fetch + ReadableStream for PR SSE | EventSource cannot send POST bodies or Authorization headers | Confirmed |
| @microsoft/fetch-event-source for ingestion SSE | JWT Authorization header required on GET SSE stream | Confirmed |
| Neo4j heap 2G (not default 512MB) | Default OOMs on real repositories; must be set at container creation | Confirmed |
| HNSW index (not IVFFlat) for pgvector | Better recall at lower ef_search; set from first migration, not retrofitted | Confirmed |
| Canvas fallback at >300 nodes | D3 SVG force tick triggers 300+ synchronous DOM mutations — performance cliff | Confirmed |
| Annotated[list, operator.add] reducer | Without reducer, last-write-wins silently drops 2 of 3 agent findings | Confirmed |
| RRF reranking (not raw score addition) | Raw cosine (0-2) + proximity (0-1) = meaningless blended score; RRF normalizes ranks | Confirmed |

### Critical Pitfalls (from research)

1. **LangGraph reducer missing** — define `Annotated[list, operator.add]` on ALL shared fields before writing any agent node
2. **Neo4j Docker OOM** — `NEO4J_server_memory_heap_max__size=2G` and pagecache 1G must be in docker-compose.yml from Phase 1
3. **tree-sitter 0.23 API break** — use `Language(tsmodule.language())` pattern; check `root_node.has_error` after every parse
4. **SSE client wrong pattern** — PR review uses `fetch + ReadableStream`; ingestion uses `@microsoft/fetch-event-source`; never native EventSource
5. **Claude has no embeddings** — use `voyageai.AsyncClient` with `voyage-code-3`, `output_dimension=1024`, pgvector `Vector(1024)`
6. **pgvector hybrid scoring** — never add raw scores; use RRF: `1.0 / (60 + rank)` per method
7. **D3 SVG performance cliff** — build canvas fallback from Phase 4 day one; do not retrofit after shipping

### Unresolved Questions

- Phase 2: APOC batch strategy vs Python-loop batching for Neo4j writes — resolve in Phase 2 planning
- Phase 2: Cross-file call resolution accuracy estimate (~85%) — verify against real repos
- Phase 5: LangGraph checkpoint + SSE integration pattern — spike in Phase 5 planning

### Todos

- [ ] Resolve ARQ vs BackgroundTasks before Phase 2 (decision: use ARQ)
- [ ] Confirm VOYAGE_API_KEY in .env.example from Phase 1
- [ ] Spike D3 canvas fallback path before Phase 4 implementation
- [ ] Spike LangGraph astream_events v2 before Phase 5 implementation

### Blockers

None currently.

---

## Session Continuity

### Completed Phases

| Phase | Name | Completed | Plans |
|-------|------|-----------|-------|
| 1 | Infrastructure Foundation | 2026-07-20 | 4/4 |

### Phase Transition Log

| Date | Event |
|------|-------|
| 2026-06-29 | Project initialized; ROADMAP.md, STATE.md, REQUIREMENTS.md created |
| 2026-06-29 | Phase 1 plans created and execution began |
| 2026-07-20 | Phase 1 human-verify checkpoint approved — all 6 services healthy; Phase 1 complete |

### Next Action

Run `/gsd-plan-phase 2` to create the execution plan for Phase 2: Ingestion Pipeline.

---

*State initialized: 2026-06-29*
