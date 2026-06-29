# Domain Pitfalls

**Domain:** Codebase Intelligence Platform (Neo4j graph + LangGraph agents + pgvector + AST + Docker)
**Researched:** 2026-06-29
**Overall confidence:** MEDIUM (cross-verified across official docs, GitHub issues, production guides)

---

## Critical Pitfalls

Mistakes that cause rewrites, data loss, or complete feature failures.

---

### Pitfall 1: Neo4j JVM Heap OOM on Unbatched Ingestion

**What goes wrong:** The entire ingestion transaction is held in JVM heap. A repository with 50K+ nodes ingested in a single Cypher session triggers `OutOfMemoryError` and kills the Neo4j process inside Docker.

**Why it happens:** Neo4j loads the full state of an open transaction into heap memory. Without explicit batching, `CREATE` statements for a large repo accumulate in one transaction until commit.

**Consequences:** Neo4j container restarts mid-ingestion; partial graph written with no rollback; job state in PostgreSQL shows running forever.

**Prevention:**
- Use APOC `apoc.periodic.iterate()` with `batchSize: 500` for all bulk node creation
- Alternative: use the official neo4j-driver's `AsyncSession.executeWrite()` in a Python loop with explicit batch slices of 500 records
- Never delete nodes with `DETACH DELETE` in a single call on a large graph — delete relationships first, then nodes, in batches
- Avoid parallel write threads on the same nodes; use serial batches per label to prevent locking conflicts

**Detection:** Neo4j container logs show `java.lang.OutOfMemoryError: Java heap space`. Docker container exits unexpectedly. Job never completes.

**Phase to address:** Phase 1 (Docker Compose setup) — configure heap before writing any ingestion code. Phase 2 (Ingestion pipeline) — implement batch strategy from day one.

---

### Pitfall 2: Neo4j Docker Defaults Are Demo-Grade, Not Repo-Grade

**What goes wrong:** Default Neo4j Docker image ships with `heap.max_size=512MB` and `pagecache.size=512MB`. A medium Python repo (10K nodes, 30K relationships) will thrash pagecache and spill to disk, making every graph query take seconds instead of milliseconds.

**Why it happens:** Defaults are conservative to allow multiple containers on a single host. They are never changed when copy-pasting quickstart configs.

**Consequences:** Every graph query is slow. Hotspot queries time out. Metric instrumentation (`query_time_ms`) shows inflated numbers on every resume bullet.

**Prevention:**
```yaml
# docker-compose.yml — neo4j service
environment:
  NEO4J_server_memory_heap_initial__size: "1G"
  NEO4J_server_memory_heap_max__size: "2G"
  NEO4J_server_memory_pagecache_size: "1G"
```
Combined heap + pagecache + OS overhead must fit inside the Docker `mem_limit`. Set `mem_limit: 4g` on the Neo4j service. Run `neo4j-admin memrec` inside the container to get model-specific recommendations.

**Detection:** `docker stats` shows Neo4j container at memory limit. PROFILE on any query shows `db hits` in the millions for a modest graph. Queries that should return in <50ms take >500ms.

**Phase to address:** Phase 1 (Docker Compose setup) — set these env vars before any data exists.

---

### Pitfall 3: Neo4j Cypher Full-Graph Scans (Missing Indexes)

**What goes wrong:** Queries like `MATCH (f:Function {name: $name})` without an index perform a full label scan — O(N) over every Function node. With 100K functions in a large repo, this destroys performance.

**Why it happens:** Neo4j does not auto-create indexes. Forgetting to add `CREATE INDEX` before ingesting data is the single most common performance mistake.

**Consequences:** The `/callers`, `/dependencies`, and `/hotspots` endpoints — which form the core API — become too slow for interactive use. `query_time_ms` metrics look terrible.

**Prevention:**
- Create all indexes in a migration script that runs at container startup before any ingestion:
```cypher
CREATE INDEX function_name IF NOT EXISTS FOR (f:Function) ON (f.name);
CREATE INDEX file_path IF NOT EXISTS FOR (f:File) ON (f.path);
CREATE INDEX class_name IF NOT EXISTS FOR (c:Class) ON (c.name);
CREATE INDEX repo_url IF NOT EXISTS FOR (r:Repository) ON (r.url);
```
- Use `EXPLAIN` (not `PROFILE`, which executes the query) on every new Cypher query to verify index usage before shipping
- All Cypher queries must use parameterized form (`$param`) — string concatenation defeats query plan caching

**Detection:** `EXPLAIN` shows `NodeByLabelScan` instead of `NodeIndexSeek`. Query takes >100ms on a small test graph. Neo4j browser shows warnings about missing indexes.

**Phase to address:** Phase 1 (Docker Compose) — index creation script. Phase 2 (Ingestion) — EXPLAIN verification for every query written.

---

### Pitfall 4: LangGraph Parallel Agent State — Silent Data Loss from Missing Reducers

**What goes wrong:** Three agents (Security, Dependency Impact, Code Quality) run in parallel and write their findings back to shared graph state. Default LangGraph merge is **last-write-wins**: only one agent's output survives.

**Why it happens:** Without an explicit reducer on a state field, LangGraph replaces the field on each write. The last branch to finish overwrites the others.

**Consequences:** Synthesis Agent receives only one agent's findings. Risk score is computed from partial data. The error is silent — no exception, just wrong output.

**Prevention:**
```python
from typing import Annotated
import operator

class PRReviewState(TypedDict):
    findings: Annotated[list[AgentFinding], operator.add]  # append, not replace
    agent_errors: Annotated[list[str], operator.add]
```
- Every field that parallel branches write to must have an explicit reducer
- Test with a graph that has three branches writing the same key; assert all three values appear in the merged state

**Detection:** Synthesis Agent output always shows findings from exactly one agent. Logs show all three agents completing but merged state has one entry.

**Phase to address:** Phase 5 (LangGraph agents) — define state schema with reducers before writing any agent node.

---

### Pitfall 5: SSE Streaming Blocked by Reverse Proxy Buffering

**What goes wrong:** LangGraph agent reasoning steps stream via SSE. FastAPI emits events correctly, but the client sees nothing until the entire response is buffered by a proxy (nginx, Caddy, or even some Docker networking layers), then gets a flood all at once.

**Why it happens:** HTTP proxies buffer responses by default for efficiency. SSE requires unbuffered, chunked transfer.

**Consequences:** The terminal-style log panel looks broken — nothing appears for 30 seconds, then all agent steps arrive simultaneously. The streaming experience is completely lost.

**Prevention:**
```python
# FastAPI SSE endpoint
async def event_generator():
    async for event in graph.astream_events(input, config):
        yield f"data: {json.dumps(event)}\n\n"

return StreamingResponse(
    event_generator(),
    media_type="text/event-stream",
    headers={
        "X-Accel-Buffering": "no",       # nginx unbuffering
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
    }
)
```
- If agents produce events faster than the client reads them, the server-side async queue grows unbounded → OOM. Cap with `asyncio.Queue(maxsize=100)` and drop or backpressure on overflow.

**Detection:** Client receives all SSE events at once after a long delay. `curl -N http://localhost:8000/stream/...` shows chunks arriving in a burst, not one at a time.

**Phase to address:** Phase 5 (LangGraph agents) — add headers at SSE endpoint creation. Test with curl before wiring to frontend.

---

### Pitfall 6: Native EventSource Cannot Send JWT Bearer Tokens

**What goes wrong:** The browser's native `EventSource` API does not support custom headers. JWT stored in memory (as required by the project) cannot be sent as `Authorization: Bearer <token>` via native EventSource.

**Why it happens:** `EventSource` spec only supports cookies and query parameters for auth — no custom headers.

**Consequences:** Either SSE endpoints are unauthenticated (security hole), or you pass the JWT in the URL query string (a different security hole — tokens appear in server logs), or you use cookies (incompatible with the memory-only JWT requirement).

**Prevention:**
- Use `@microsoft/fetch-event-source` instead of native `EventSource`
- This library wraps `fetch()` (which supports full headers) with auto-reconnection and `Last-Event-ID` resume logic
- Send `Authorization: Bearer ${token}` as a normal fetch header
- On reconnect, send `Last-Event-ID` to resume the agent step stream without re-running agents

**Detection:** Attempting to instantiate `new EventSource(url, { headers: { Authorization: '...' } })` — the headers option is silently ignored by all browsers.

**Phase to address:** Phase 5 (LangGraph agents) and Phase 4 (Auth) — choose `@microsoft/fetch-event-source` from the start; retrofitting is a frontend rewrite.

---

### Pitfall 7: D3.js SVG Rendering Collapses Above ~300 Nodes

**What goes wrong:** Each graph node is a separate SVG element in the DOM. At 500+ nodes with force simulation running, the browser must update 500+ DOM nodes on every tick (60 times/second). Frame rate drops to <15fps; interaction becomes unresponsive.

**Why it happens:** SVG renders each element individually through the browser's layout engine. The force simulation runs every tick and triggers synchronous DOM mutations.

**Consequences:** The D3.js visualizer — a core portfolio piece — is visually broken on any realistic codebase. A small toy repo might work; a real project repo will not.

**Prevention:**
- For node counts the project realistically produces (potentially hundreds of nodes per repo), start with SVG but instrument frame rate via `requestAnimationFrame` delta
- Implement a node count threshold (e.g., >300 nodes): above it, render simulation tick results onto a `<canvas>` element instead of SVG
- Tune simulation: set `alphaDecay(0.05)` and `velocityDecay(0.4)` to converge faster; call `simulation.stop()` after alpha falls below threshold so the simulation does not run forever on an idle graph
- Enable `simulation.tick(300)` pre-computation on data load to skip the visible "settling" animation on large graphs

**Detection:** `requestAnimationFrame` callback delta exceeds 33ms (below 30fps). Browser DevTools Performance tab shows long "Recalculate Style" tasks correlated with simulation ticks.

**Phase to address:** Phase 4 (D3 Visualizer) — build canvas fallback path from the start; do not retrofit after SVG is wired.

---

## Moderate Pitfalls

Mistakes that degrade quality or require significant rework but do not prevent the feature from shipping.

---

### Pitfall 8: Claude API Rate Limits Kill Parallel PR Review Pipeline

**What goes wrong:** Three agents (Security, Dependency Impact, Code Quality) call `claude-sonnet-4-6` in parallel. Combined input tokens across three simultaneous requests can exhaust Input Tokens Per Minute (ITPM) limits, triggering 429 errors for all three agents simultaneously.

**Prevention:**
- Implement exponential backoff with jitter for all Claude API calls: start at 1s, double each retry, cap at 60s, add random jitter (0–1s)
- Read the `retry-after` header from 429 responses and wait exactly that duration
- Distinguish 429 (rate limit) from 529 (capacity overload) — both need backoff but 529 should not count against rate limit retry budget
- For demos, stagger agent launches by 5–10 seconds rather than starting all three simultaneously

**Warning signs:** Multiple agents fail with `anthropic.RateLimitError` at the same time. Agent pipeline times out. Three agents launching simultaneously with large PR diffs.

**Phase to address:** Phase 5 (LangGraph agents) — wire retry decorator before first agent call.

---

### Pitfall 9: pgvector Hybrid Re-Ranking Score Normalization Failure

**What goes wrong:** Developer combines vector cosine distance (lower is better, range 0-2) with a graph proximity score (higher is better, range 0-1) by adding or averaging them. Results are worse than either method alone because the scales are incompatible.

**Prevention:**
- Use Reciprocal Rank Fusion exclusively: `rrf_score = 1.0 / (60 + rank)`
- Each search method (vector ANN, full-text, graph proximity) produces a ranked list independently
- RRF merges ranked lists, not raw scores — scale incompatibility is irrelevant
- Implement in a single SQL CTE:
```sql
WITH vector_ranked AS (
    SELECT id, ROW_NUMBER() OVER (ORDER BY embedding <=> $query_vec) AS rank
    FROM code_chunks ORDER BY embedding <=> $query_vec LIMIT 100
),
graph_ranked AS (
    SELECT id, ROW_NUMBER() OVER (ORDER BY graph_score DESC) AS rank
    FROM code_chunks_with_graph_score LIMIT 100
)
SELECT id, SUM(1.0 / (60 + rank)) AS rrf_score
FROM (SELECT * FROM vector_ranked UNION ALL SELECT * FROM graph_ranked)
GROUP BY id ORDER BY rrf_score DESC LIMIT 10
```

**Warning signs:** Search results for `"authentication middleware"` return unrelated files. Manual inspection of top-10 results shows obvious misses. Adding graph score makes results worse, not better.

**Phase to address:** Phase 6 (Semantic Search) — implement RRF from day one; do not build naive score addition first.

---

### Pitfall 10: pgvector IVFFlat Index Chosen Instead of HNSW

**What goes wrong:** Developer uses `CREATE INDEX ... USING ivfflat` because it appears first in tutorials. IVFFlat requires a training step with existing data — creating the index on an empty table produces a useless index. It also needs periodic `REINDEX` as data grows, and cannot be built incrementally.

**Prevention:**
- Always use HNSW for this project: `CREATE INDEX ON code_embeddings USING hnsw (embedding vector_cosine_ops)`
- HNSW supports incremental inserts without retraining
- HNSW query speed scales logarithmically vs IVFFlat's linear scaling with probe count
- The correct time to create the HNSW index is after the table is created and before first insert (unlike IVFFlat which needs data first)

**Warning signs:** Index created on an empty table with IVFFlat gives a warning about 0 training vectors. Similarity search returns incorrect results (random-looking). Queries do not use the index (EXPLAIN shows SeqScan).

**Phase to address:** Phase 6 (Semantic Search) — use HNSW in the initial migration; never reach for IVFFlat.

---

### Pitfall 11: tree-sitter Grammar Compilation Fails in Docker

**What goes wrong:** Per-language grammar packages (`tree-sitter-python`, `tree-sitter-javascript`, `tree-sitter-java`) require C compilation at install time via Python's `cffi` or node-gyp. On `python:3.11-slim` Docker images, `gcc` and build tools are absent; `pip install` fails or produces a broken binary.

**Prevention:**
- Use `tree-sitter-languages` PyPI package (pre-compiled binary wheels for 48+ languages, no compiler required)
- The package includes Python, JavaScript, TypeScript, and Java grammars — exactly what this project needs
- In Dockerfile: `RUN pip install tree-sitter-languages` with no extra apt packages required
- Do NOT attempt to compile grammars from source in Docker; pin `tree-sitter-languages` to a specific version

**Warning signs:** `docker build` fails at the pip install step with `error: command 'gcc' failed`. `import tree_sitter_languages` raises ImportError at container startup.

**Phase to address:** Phase 1 (Docker Compose) and Phase 2 (Ingestion) — add `tree-sitter-languages` to `requirements.txt` before writing any parser code.

---

### Pitfall 12: tree-sitter ERROR Nodes Propagate Silently into Graph

**What goes wrong:** tree-sitter never throws exceptions on syntax errors — it inserts `ERROR` nodes into the parse tree instead. Code that walks the tree without checking for ERROR nodes extracts malformed function signatures, incorrect call relationships, or phantom imports, which are then written to Neo4j as real data.

**Prevention:**
```python
def parse_file_safe(source_bytes: bytes, parser) -> Optional[Tree]:
    tree = parser.parse(source_bytes)
    if tree.root_node.has_error:
        # Log the file path and continue; do not write ERROR'd data to Neo4j
        logger.warning("Syntax errors detected in %s — skipping graph write", file_path)
        return None
    return tree
```
- Pre-filter binary files, files >1MB, and non-UTF-8 encoded files before passing to parser
- Track parse error rate per repo as a metric; flag repos where >5% of files fail to parse

**Warning signs:** Neo4j Function nodes with `name: None` or empty strings. Import relationships pointing to non-existent modules. Graph looks reasonable but callers/callees don't match the actual source.

**Phase to address:** Phase 2 (Ingestion pipeline) — add `has_error` guard as the first check after every `parser.parse()` call.

---

## Minor Pitfalls

Mistakes that are annoying but fixable without significant rework.

---

### Pitfall 13: Docker Volume Mounts are Slow on Windows (WSL2 Cross-Filesystem)

**What goes wrong:** When the project repo lives on the Windows filesystem (`C:\Users\...`) and Docker Desktop mounts it via WSL2 bridge, file I/O across the `/mnt/c/` boundary is 10-20x slower than native Linux I/O. Hot-reload on Python files can take 30-60 seconds.

**Prevention:**
- Store the project inside WSL2 filesystem: `\\wsl$\Ubuntu\home\user\projects\CodeIntelli`
- Use named volumes for Neo4j data, PostgreSQL data, and Redis data — named volumes live inside WSL2 and are fast
- For development, use VS Code with WSL Remote extension to work natively in WSL2 while editing from Windows

**Warning signs:** FastAPI reload after file save takes >10s. `docker stats` shows high disk I/O consistently. Database writes during ingestion are 10x slower than expected.

**Phase to address:** Phase 1 (Docker Compose setup) — choose the right filesystem location before any dev work begins.

---

### Pitfall 14: Neo4j Health Check False Negatives Block FastAPI Startup

**What goes wrong:** Using `neo4j status` command as the Docker Compose health check returns exit code 1 ("not running") even when Neo4j is fully operational and accepting connections. This keeps the service marked `unhealthy` permanently, so FastAPI (which `depends_on: condition: service_healthy`) never starts.

**Prevention:**
```yaml
healthcheck:
  test: ["CMD", "wget", "-O", "/dev/null", "-q", "http://localhost:7474"]
  interval: 5s
  timeout: 10s
  retries: 20
  start_period: 90s   # Neo4j JVM startup takes 30-90s
```
- Use HTTP check on port 7474 (Neo4j browser) or cypher-shell bolt check — not the `neo4j status` binary
- `start_period: 90s` is essential: without it, the 20 retries exhaust during JVM startup and mark the container as permanently unhealthy

**Warning signs:** FastAPI service shows `dependency failed to start` immediately. `docker compose ps` shows neo4j as `unhealthy` but `docker exec neo4j cypher-shell "RETURN 1"` works fine.

**Phase to address:** Phase 1 (Docker Compose) — use the HTTP health check template from day one.

---

### Pitfall 15: Redis async — Using Deprecated aioredis or Sync Client in Async Routes

**What goes wrong:** Either (a) using the old `aioredis` package (deprecated, merged into redis-py), or (b) instantiating a synchronous `redis.Redis()` client inside an async FastAPI route. The sync client blocks the event loop on every cache read/write, eliminating the concurrency benefit of async.

**Prevention:**
```python
# lifespan.py
from contextlib import asynccontextmanager
import redis.asyncio as redis

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = redis.from_url(
        settings.REDIS_URL,
        encoding="utf-8",
        decode_responses=True,
        max_connections=20,
    )
    yield
    await app.state.redis.aclose()
```
- Never `import aioredis` — it is a dead package
- Never create a new Redis client per request — create one pool at startup, share it via `app.state` or dependency injection
- Always `await` every Redis operation inside async routes

**Warning signs:** Redis operations inside async endpoints show up as blocking tasks in FastAPI profiling. `pip install aioredis` installs a shim that logs deprecation warnings on every import.

**Phase to address:** Phase 1 (Docker Compose) — add `redis[hiredis]` to requirements and set up the lifespan pattern before writing any cache logic.

---

## Phase-Specific Warnings

| Phase Topic | Likely Pitfall | Mitigation |
|---|---|---|
| Phase 1: Docker Compose | Neo4j OOM on default 512MB heap | Set heap + pagecache env vars; set `mem_limit: 4g` |
| Phase 1: Docker Compose | Neo4j health check false negatives | Use HTTP check on 7474, not `neo4j status` binary |
| Phase 1: Docker Compose | Slow filesystem on Windows | Store repo in WSL2, use named volumes for data dirs |
| Phase 2: Ingestion | Full-graph scan on every node lookup | Create all 4 indexes before first `CREATE` statement |
| Phase 2: Ingestion | JVM OOM from unbatched transactions | Batch 500 nodes/relationships per transaction with APOC |
| Phase 2: Ingestion | tree-sitter grammar compile failure | Use `tree-sitter-languages` PyPI package, not per-language packages |
| Phase 2: Ingestion | ERROR nodes written to graph as real data | Check `root_node.has_error` after every `parser.parse()` call |
| Phase 4: D3 Visualizer | SVG performance cliff at 300+ nodes | Build canvas rendering fallback; tune alpha/velocity decay |
| Phase 5: LangGraph agents | Parallel state merge overwrites findings | Use `Annotated[list, operator.add]` reducer on all shared fields |
| Phase 5: LangGraph agents | SSE buffered by proxy | Add `X-Accel-Buffering: no` header on StreamingResponse |
| Phase 5: LangGraph agents | JWT auth incompatible with native EventSource | Use `@microsoft/fetch-event-source` on frontend |
| Phase 5: LangGraph agents | Three agents hit Claude rate limits simultaneously | Add exponential backoff + retry-after header reading |
| Phase 6: Semantic Search | IVFFlat chosen over HNSW | Use HNSW index; IVFFlat cannot be built on empty table |
| Phase 6: Semantic Search | Naive score addition for hybrid re-ranking | Use RRF exclusively; never add raw similarity scores |

---

## Sources

- [Neo4j Memory Configuration — Operations Manual](https://neo4j.com/docs/operations-manual/current/performance/memory-configuration/)
- [Batching Transactions in Neo4j — Tomaz Bratanic, Towards Data Science](https://towardsdatascience.com/batching-transactions-in-neo4j-1001d12c9a4a)
- [Neo4j Docker Configuration](https://neo4j.com/docs/operations-manual/current/docker/configuration/)
- [Cypher Index Usage — Neo4j Docs](https://neo4j.com/docs/cypher-manual/current/indexes/search-performance-indexes/using-indexes/)
- [Slow Cypher Statements and How to Fix Them — Neo4j Developer Blog](https://medium.com/neo4j/slow-cypher-statements-and-how-to-fix-them-0596e380d964)
- [Streaming LangGraph Agents: Real-Time Progress — Focused.io](https://focused.io/lab/streaming-agent-state-with-langgraph)
- [Streaming AI Agent with FastAPI and LangGraph — DEV Community](https://dev.to/kasi_viswanath/streaming-ai-agent-with-fastapi-langgraph-2025-26-guide-1nkn)
- [Parallel Nodes in LangGraph — Giuseppe Murro, Medium](https://medium.com/@gmurro/parallel-nodes-in-langgraph-managing-concurrent-branches-with-the-deferred-execution-d7e94d03ef78)
- [Mastering LangGraph State Management 2025 — SparkCo](https://sparkco.ai/blog/mastering-langgraph-state-management-in-2025)
- [Anthropic API Rate Limits + 429/529 Handling Guide](https://www.respan.ai/articles/anthropic-api-rate-limits)
- [Claude API Rate Limits — Anthropic Docs](https://platform.claude.com/docs/en/api/rate-limits)
- [IVFFlat vs HNSW in pgvector — DEV Community](https://dev.to/philip_mcclarence_2ef9475/ivfflat-vs-hnsw-in-pgvector-which-index-should-you-use-305p)
- [Optimize GenAI Applications with pgvector Indexing — AWS Blog](https://aws.amazon.com/blogs/database/optimize-generative-ai-applications-with-pgvector-indexing-a-deep-dive-into-ivfflat-and-hnsw-techniques/)
- [Hybrid Search in PostgreSQL — ParadeDB](https://www.paradedb.com/blog/hybrid-search-in-postgresql-the-missing-manual)
- [Hybrid Search with RRF: pgvector + knowledge graph — Micelclaw Blog](https://micelclaw.com/blog/hybrid-search-rrf/)
- [tree-sitter — Official GitHub](https://github.com/tree-sitter/tree-sitter)
- [py-tree-sitter-languages — PyPI](https://pypi.org/project/tree-sitter-languages/)
- [Docker Compose Health Checks — Last9](https://last9.io/blog/docker-compose-health-checks/)
- [Neo4j Docker health check issue — GitHub](https://github.com/neo4j/docker-neo4j/issues/114)
- [Setting Up Async Redis Client in FastAPI — Medium](https://medium.com/@geetansh2k1/setting-up-and-using-an-async-redis-client-in-fastapi-the-right-way-0409ad3812e6)
- [Scale Up D3 Graph Visualization with PIXI.js — GraphAware](https://graphaware.com/blog/scale-up-your-d3-graph-visualisation-webgl-canvas-with-pixi-js/)
- [Scale up D3 graph visualisation part 2 — Neo4j Developer Blog](https://medium.com/neo4j/scale-up-your-d3-graph-visualisation-part-2-2726a57301ec)
- [SSE EventSource reconnection — mpetazzoni/sse.js](https://github.com/mpetazzoni/sse.js/)
- [Increase WSL2 and Docker Performance on Windows — Medium](https://medium.com/@suyashsingh.stem/increase-docker-performance-on-windows-by-20x-6d2318256b9a)
