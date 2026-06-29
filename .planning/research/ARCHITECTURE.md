# Architecture Patterns

**Domain:** Codebase Intelligence Platform
**Researched:** 2026-06-29
**Confidence:** MEDIUM (cross-verified across official docs, production guides, and multiple implementation examples)

---

## Recommended Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         CLIENT LAYER                                │
│  React + TypeScript + D3.js + Framer Motion                        │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────────────────┐   │
│  │ D3 Graph Viz │ │ SSE Log Panel│ │ Semantic Search UI        │   │
│  └──────────────┘ └──────────────┘ └──────────────────────────┘   │
└─────────────────────────────┬───────────────────────────────────────┘
                              │ HTTP / SSE / JWT
┌─────────────────────────────▼───────────────────────────────────────┐
│                         API LAYER (FastAPI)                         │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────┐  │
│  │  /ingest     │ │ /graph/*     │ │ /agents/review│ │ /search  │  │
│  │  SSE stream  │ │ Redis-cached │ │ SSE stream    │ │ hybrid   │  │
│  └──────┬───────┘ └──────┬───────┘ └──────┬───────┘ └────┬─────┘  │
└─────────┼────────────────┼────────────────┼──────────────┼─────────┘
          │                │                │              │
┌─────────▼───────┐ ┌──────▼───────┐ ┌─────▼──────┐ ┌───▼──────────┐
│  INGESTION      │ │    Redis     │ │  LangGraph  │ │  pgvector    │
│  PIPELINE       │ │  (cache +    │ │  3-Agent    │ │  Semantic    │
│  clone → parse  │ │   pub/sub)   │ │  Pipeline   │ │  Search      │
│  → graph →      │ └──────┬───────┘ └─────┬───────┘ └───┬──────────┘
│    embed        │        │                │              │
└─────────┬───────┘        │                │              │
          │           ┌────▼────────────────▼──────────────▼──────────┐
          │           │           DATA LAYER                           │
          │           │  ┌─────────────┐  ┌──────────────────────┐   │
          └──────────►│  │    Neo4j    │  │     PostgreSQL        │   │
                      │  │ (code graph)│  │ (jobs + users +       │   │
                      │  └─────────────┘  │  embeddings/pgvector) │   │
                      │                   └──────────────────────┘   │
                      └────────────────────────────────────────────────┘
```

---

## Component Boundaries

| Component | Responsibility | Communicates With |
|-----------|---------------|-------------------|
| Ingestion Pipeline | Clone repo, run AST parsers, write nodes/edges to Neo4j, generate embeddings | Neo4j, PostgreSQL (job state), Redis (pub/sub progress) |
| AST Parser Layer | Parse Python/JS/TS/Java source into normalized node/edge dicts | Ingestion Pipeline only |
| Neo4j Store | Store and query the code property graph | FastAPI graph endpoints, LangGraph agents |
| PostgreSQL | Store job state, user accounts, code embeddings (pgvector) | Ingestion Pipeline, FastAPI auth + search endpoints |
| Redis | Query result cache (5-min TTL) + ingestion progress pub/sub | FastAPI graph endpoints, SSE endpoints |
| LangGraph Pipeline | Orchestrate 3 agents over PR diffs, stream reasoning steps | FastAPI SSE endpoint, Neo4j (dependency queries), Claude API |
| FastAPI API | Route all HTTP + SSE traffic, enforce JWT, cache graph responses | All data stores |
| React Frontend | Render D3 graph, consume SSE streams, display search results | FastAPI only |

---

## 1. AST Parsing Pipeline

### Library Choice: tree-sitter via tree-sitter-language-pack

**Use `tree-sitter` (0.23+) with `tree-sitter-language-pack`** — not `py-tree-sitter-languages` (unmaintained as of 2025). The language-pack provides pre-compiled binary wheels for Python, JavaScript, TypeScript, and Java with no manual grammar compilation.

```
pip install tree-sitter tree-sitter-language-pack
```

tree-sitter is the right choice over language-specific libs (ast module, javalang, esprima) because:
- Uniform API across all four languages — one traversal pattern, four grammars
- S-expression query system for declarative pattern matching (no ad-hoc recursion)
- Incremental parsing built-in (useful for future diff-based updates)
- Produces concrete syntax trees with byte-precise positions

**Do not use `ast` (Python stdlib), `javalang`, or `esprima`** — they are language-specific, require separate handling logic, and give no cross-language uniformity.

### Extraction Queries (S-expression patterns per language)

Each language gets a `Parser` instance from its grammar. Queries capture named nodes:

```python
# Python grammar query
PYTHON_QUERIES = {
    "functions": """
        (function_definition
          name: (identifier) @name
          parameters: (parameters) @params
          body: (block) @body) @func
    """,
    "classes": """
        (class_definition
          name: (identifier) @name
          superclasses: (argument_list)? @bases
          body: (block) @body) @class
    """,
    "imports": """
        [(import_statement name: (dotted_name) @module)
         (import_from_statement
           module_name: (dotted_name) @module
           name: (dotted_name) @name)]
    """,
    "calls": """
        (call function: [
          (identifier) @callee
          (attribute attribute: (identifier) @callee)
        ])
    """
}

# TypeScript / JavaScript share most query patterns — adjust node types:
# function_declaration, method_definition, arrow_function, import_declaration, call_expression

# Java: method_declaration, class_declaration, import_declaration, method_invocation
```

### Normalized Extraction Output

The parser layer returns a language-agnostic dict — the graph writer consumes this and has no language knowledge:

```python
@dataclass
class ParsedFile:
    path: str              # relative to repo root
    language: str          # "python" | "javascript" | "typescript" | "java"
    functions: list[FunctionNode]
    classes: list[ClassNode]
    imports: list[ImportNode]
    calls: list[CallEdge]   # (caller_fqn, callee_name, line)

@dataclass
class FunctionNode:
    fqn: str               # fully-qualified: "module.ClassName.method_name"
    name: str
    file_path: str
    start_line: int
    end_line: int
    params: list[str]
    source: str            # full source text (for embedding)
    parent_class: str | None

@dataclass
class ClassNode:
    fqn: str
    name: str
    file_path: str
    start_line: int
    end_line: int
    bases: list[str]       # parent class names (not yet resolved to FQNs)

@dataclass
class ImportNode:
    file_path: str
    module: str            # "os.path", "react", "java.util.List"
    alias: str | None

@dataclass
class CallEdge:
    caller_fqn: str        # the function containing this call site
    callee_name: str       # raw name as it appears in source
    line: int
```

### Cross-File Call Resolution Strategy

tree-sitter only sees one file at a time — cross-file CALLS edges require a second pass:

1. **Pass 1**: Parse all files → collect FunctionNode FQNs into a global symbol table: `{name → fqn}`
2. **Pass 2**: For each CallEdge, resolve `callee_name` against the symbol table and the file's imports. If resolved → create a CALLS relationship. If unresolved (external library) → skip or create an EXTERNAL node.

This two-pass approach correctly handles Python `from module import func`, TypeScript named imports, and Java static method calls. Method calls on objects (`obj.method()`) are best-effort — only match if the receiver type can be inferred from the import context.

### Pipeline Stages

```
clone_repo(url) 
  → discover_files(root, extensions=[.py, .js, .ts, .tsx, .java])
  → for each file: parse_file(path, language) → ParsedFile
  → build_symbol_table(all ParsedFiles)
  → resolve_calls(all ParsedFiles, symbol_table)
  → write_to_neo4j(resolved ParsedFiles)
  → generate_embeddings(functions + classes)
  → write_embeddings_to_pgvector()
```

---

## 2. Neo4j Graph Schema

### Node Types and Properties

#### Repository
```cypher
(:Repository {
  id: UUID,              -- internal PK
  name: STRING,          -- "org/repo-name"
  url: STRING,           -- GitHub clone URL
  default_branch: STRING,
  ingested_at: DATETIME,
  file_count: INTEGER,
  function_count: INTEGER,
  class_count: INTEGER
})
```

#### File
```cypher
(:File {
  id: UUID,
  path: STRING,          -- "src/auth/jwt.py" (relative to repo root)
  language: STRING,      -- "python" | "javascript" | "typescript" | "java"
  line_count: INTEGER,
  function_count: INTEGER,
  class_count: INTEGER
})
```

#### Class
```cypher
(:Class {
  id: UUID,
  fqn: STRING,           -- "auth.jwt.JWTHandler" (fully-qualified, unique per repo)
  name: STRING,          -- "JWTHandler"
  file_path: STRING,
  start_line: INTEGER,
  end_line: INTEGER,
  bases: [STRING]        -- raw base class names
})
```

#### Function
```cypher
(:Function {
  id: UUID,
  fqn: STRING,           -- "auth.jwt.JWTHandler.encode" (unique per repo)
  name: STRING,          -- "encode"
  file_path: STRING,
  start_line: INTEGER,
  end_line: INTEGER,
  params: [STRING],
  source: STRING,        -- full source (used for embedding generation)
  embedding_id: UUID     -- FK to PostgreSQL code_embeddings table
})
```

#### Import
```cypher
(:Import {
  id: UUID,
  module: STRING,        -- "os.path", "react", "java.util.List"
  alias: STRING          -- import alias if any
})
```

### Relationship Types and Properties

```cypher
(:Repository)-[:CONTAINS]->(:File)
-- no additional properties

(:File)-[:CONTAINS]->(:Function)
(:File)-[:CONTAINS]->(:Class)
-- no additional properties

(:Class)-[:CONTAINS]->(:Function)
-- captures method membership; Function.parent_class cross-references this

(:Function)-[:CALLS {line: INTEGER}]->(:Function)
-- line: the call site line number in the caller

(:File)-[:IMPORTS]->(:Import)
-- connects a file to what it imports

(:Class)-[:EXTENDS]->(:Class)
-- resolved from Class.bases after Pass 2

(:Class)-[:IMPLEMENTS]->(:Class)
-- Java interfaces; omit for Python/JS/TS if not applicable
```

### Indexes

```cypher
-- Lookup indexes (created before any ingestion)
CREATE CONSTRAINT repo_id IF NOT EXISTS FOR (r:Repository) REQUIRE r.id IS UNIQUE;
CREATE CONSTRAINT file_id IF NOT EXISTS FOR (f:File) REQUIRE f.id IS UNIQUE;
CREATE CONSTRAINT class_fqn IF NOT EXISTS FOR (c:Class) REQUIRE c.fqn IS UNIQUE;
CREATE CONSTRAINT function_fqn IF NOT EXISTS FOR (fn:Function) REQUIRE fn.fqn IS UNIQUE;

-- Property indexes for common filters
CREATE INDEX file_path IF NOT EXISTS FOR (f:File) ON (f.path);
CREATE INDEX function_name IF NOT EXISTS FOR (fn:Function) ON (fn.name);
CREATE INDEX class_name IF NOT EXISTS FOR (c:Class) ON (c.name);
CREATE INDEX function_file IF NOT EXISTS FOR (fn:Function) ON (fn.file_path);

-- Full-text index for name search (used by D3 search filter)
CREATE FULLTEXT INDEX code_name_search IF NOT EXISTS
  FOR (n:Function|Class|File)
  ON EACH [n.name, n.fqn];
```

### Key Cypher Queries

**Hotspots** — functions called most often (high in-degree on CALLS):
```cypher
MATCH (fn:Function)<-[c:CALLS]-()
WHERE fn.file_path STARTS WITH $repo_root
RETURN fn.fqn, fn.file_path, fn.start_line, count(c) AS call_count
ORDER BY call_count DESC LIMIT 20
```

**Orphans** — functions with no callers (dead code candidates):
```cypher
MATCH (fn:Function)
WHERE fn.file_path STARTS WITH $repo_root
  AND NOT EXISTS { MATCH ()-[:CALLS]->(fn) }
  AND NOT fn.name IN ['main', '__init__', '__main__']
RETURN fn.fqn, fn.file_path, fn.start_line
ORDER BY fn.name
```

**Dependency chain** — what does a function transitively depend on:
```cypher
MATCH path = (fn:Function {fqn: $fqn})-[:CALLS*1..5]->(dep:Function)
RETURN dep.fqn, dep.file_path, length(path) AS depth
ORDER BY depth
```

**Callers** — who calls a given function (reverse CALLS):
```cypher
MATCH (caller:Function)-[:CALLS]->(fn:Function {fqn: $fqn})
RETURN caller.fqn, caller.file_path, caller.start_line
```

**File dependency graph** — which files import which:
```cypher
MATCH (f1:File)-[:CONTAINS]->(:Function)-[:CALLS]->(fn:Function)<-[:CONTAINS]-(f2:File)
WHERE f1.path <> f2.path AND f1.path STARTS WITH $repo_root
RETURN f1.path, f2.path, count(*) AS coupling_score
ORDER BY coupling_score DESC
```

**D3 graph payload** — full graph for visualization (scoped to one repo):
```cypher
MATCH (r:Repository {id: $repo_id})-[:CONTAINS]->(f:File)-[:CONTAINS]->(fn:Function)
OPTIONAL MATCH (fn)-[c:CALLS]->(callee:Function)
RETURN fn.fqn AS source, fn.file_path, fn.start_line,
       collect({fqn: callee.fqn, line: c.line}) AS calls
```

---

## 3. LangGraph SSE Streaming Architecture

### Data Flow

```
React (fetch POST /agents/review)
  → FastAPI SSE endpoint (StreamingResponse)
    → async generator wraps compiled_graph.astream()
      → LangGraph StateGraph runs 3 agents in parallel
        → each agent node uses get_stream_writer() to emit typed events
        → Synthesis node aggregates and emits final risk score
      → events yielded as "data: {...}\n\n" SSE frames
  → React ReadableStream reader parses lines, updates terminal log
```

### FastAPI Endpoint Pattern

```python
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from langgraph.config import get_stream_writer
import json

router = APIRouter()

@router.post("/agents/review")
async def review_pr(payload: PRReviewRequest, current_user=Depends(get_current_user)):
    async def event_generator():
        try:
            async for event in compiled_graph.astream(
                {"pr_diff": payload.diff, "repo_id": payload.repo_id},
                config={"configurable": {"thread_id": payload.pr_id}},
                stream_mode=["custom", "updates"]
            ):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
        finally:
            yield "data: {\"type\": \"done\"}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"    # critical for nginx
        }
    )
```

### LangGraph Node Emission Pattern

Nodes emit structured events that the frontend renders in the terminal log:

```python
from langgraph.config import get_stream_writer

def security_agent_node(state: PRReviewState) -> PRReviewState:
    writer = get_stream_writer()
    writer({"type": "agent_start", "agent": "security", "message": "Scanning for security issues..."})
    
    # ... run analysis ...
    
    writer({"type": "agent_finding", "agent": "security", 
            "severity": "HIGH", "finding": "SQL injection risk in query builder"})
    writer({"type": "agent_complete", "agent": "security", 
            "finding_count": len(findings)})
    
    return {**state, "security_findings": findings}
```

### Stream Modes

Use `stream_mode=["custom", "updates"]`:
- `"custom"`: Events emitted via `get_stream_writer()` — typed step events you control
- `"updates"`: State delta after each node completes — useful for debugging, can omit in prod
- Do NOT use `"messages"` unless you want raw LLM token streaming (noisy for a review pipeline)

### React Consumption (no EventSource — use fetch + ReadableStream)

`EventSource` API only supports GET requests. Since PR review requires a POST body, use `fetch()` directly:

```typescript
const response = await fetch('/api/agents/review', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
  body: JSON.stringify({ pr_diff, repo_id })
});

const reader = response.body!.getReader();
const decoder = new TextDecoder();

while (true) {
  const { done, value } = await reader.read();
  if (done) break;
  const lines = decoder.decode(value).split('\n');
  for (const line of lines) {
    if (!line.startsWith('data: ')) continue;
    const event = JSON.parse(line.slice(6));
    if (event.type === 'done') break;
    appendToLog(event);  // React state update
  }
}
```

### 3-Agent Parallel Structure

```python
from langgraph.graph import StateGraph, START, END
from langgraph.constants import Send

def route_to_agents(state):
    return [
        Send("security_agent", state),
        Send("dependency_agent", state),
        Send("quality_agent", state),
    ]

graph = StateGraph(PRReviewState)
graph.add_node("security_agent", security_agent_node)
graph.add_node("dependency_agent", dependency_agent_node)
graph.add_node("quality_agent", quality_agent_node)
graph.add_node("synthesis_agent", synthesis_agent_node)

graph.add_conditional_edges(START, route_to_agents)
graph.add_edge("security_agent", "synthesis_agent")
graph.add_edge("dependency_agent", "synthesis_agent")
graph.add_edge("quality_agent", "synthesis_agent")
graph.add_edge("synthesis_agent", END)
```

Use `Send` (LangGraph fan-out) to run the three agents in parallel rather than sequentially. The synthesis node waits for all three before computing the risk score.

---

## 4. Background Job Architecture

### PostgreSQL Jobs Table (State Machine)

```sql
CREATE TABLE ingestion_jobs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    repo_url    TEXT NOT NULL,
    repo_id     UUID,                -- populated after Neo4j repo node created
    user_id     UUID NOT NULL REFERENCES users(id),
    status      TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending','cloning','parsing','graphing',
                                      'embedding','complete','failed')),
    stage_pct   INTEGER DEFAULT 0,   -- 0-100 within current stage
    error_msg   TEXT,
    created_at  TIMESTAMPTZ DEFAULT now(),
    updated_at  TIMESTAMPTZ DEFAULT now(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX ON ingestion_jobs (user_id, status);
CREATE INDEX ON ingestion_jobs (status) WHERE status NOT IN ('complete','failed');
```

### State Transition Sequence

```
pending → cloning (0%) → parsing (20%) → graphing (50%) → embedding (80%) → complete (100%)
                ↓ at any stage
              failed
```

### Redis Pub/Sub Progress Broadcast

The ingestion worker publishes progress updates to a job-specific channel:

```python
import redis.asyncio as aioredis
import json

async def publish_progress(redis: Redis, job_id: str, stage: str, pct: int, msg: str = ""):
    await redis.publish(
        f"job:{job_id}:progress",
        json.dumps({"stage": stage, "pct": pct, "message": msg, "ts": time.time()})
    )
```

The worker calls this after each significant action (every N files parsed, every N nodes written).

### FastAPI SSE Progress Endpoint

```python
@router.get("/ingest/{job_id}/stream")
async def stream_job_progress(
    job_id: str,
    redis: Redis = Depends(get_redis),
    current_user = Depends(get_current_user)
):
    async def event_generator():
        pubsub = redis.pubsub()
        await pubsub.subscribe(f"job:{job_id}:progress")
        try:
            async for message in pubsub.listen():
                if message["type"] == "message":
                    yield f"data: {message['data'].decode()}\n\n"
                    data = json.loads(message["data"])
                    if data["stage"] in ("complete", "failed"):
                        break
        finally:
            await pubsub.unsubscribe(f"job:{job_id}:progress")

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
```

**Critical edge case**: Redis pub/sub is fire-and-forget. If the SSE client connects after the job completes, it receives nothing. Handle by: (1) checking PostgreSQL job status first on SSE connect, (2) immediately sending a synthetic "complete" event if job is already done.

### Job Worker Design

The ingestion worker runs as a separate FastAPI background task (or a dedicated worker process). Use `asyncio.create_task()` for the portfolio scope — a dedicated worker process (Celery, ARQ) is not needed.

```python
@router.post("/ingest")
async def start_ingestion(request: IngestRequest, background_tasks: BackgroundTasks, ...):
    job = create_job_record(db, request.repo_url, user_id)
    background_tasks.add_task(run_ingestion_pipeline, job.id, request.repo_url)
    return {"job_id": job.id}
```

---

## 5. Semantic Search Architecture

### What to Embed

Embed at the **function level** (not file level, not class level). Each embedding unit is:

```
{function signature} {docstring if present} {function body}
```

Truncate to 512 tokens. If the function exceeds 512 tokens, embed the signature + first 400 tokens of body. Store the full source in Neo4j; only the embedding lives in pgvector.

Also embed class-level docstrings separately (`{class name} {class docstring}`) to support "find the class that does X" queries.

**Do not embed at file level** — too coarse for retrieval precision.

### Embedding Model

Use **`text-embedding-3-small`** (OpenAI, 1536 dimensions) — already in the stack via the Claude/OpenAI API relationship. It outperforms older models on code retrieval and is significantly cheaper than `text-embedding-3-large`. If you want code-specialized quality, `voyage-code-2` (1024-dim) is the alternative, but requires an extra API dependency.

### pgvector Schema

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE code_embeddings (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    repo_id         UUID NOT NULL,
    node_type       TEXT NOT NULL CHECK (node_type IN ('function', 'class')),
    fqn             TEXT NOT NULL,        -- matches Neo4j Function.fqn or Class.fqn
    file_path       TEXT NOT NULL,
    start_line      INTEGER,
    source_preview  TEXT,                 -- first 200 chars (for result display)
    embedding       vector(1536) NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT now()
);

-- HNSW index — use cosine distance for normalized embeddings
CREATE INDEX ON code_embeddings
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX ON code_embeddings (repo_id);
CREATE INDEX ON code_embeddings (fqn);
```

### Why HNSW over IVFFlat

Use **HNSW** for this system. Rationale:
- IVFFlat requires knowing `lists` count at index creation time (scales with dataset size) and degrades if dataset grows past the initial estimate
- HNSW supports online inserts without reindexing — critical because repos are ingested incrementally
- HNSW query latency is ~40% lower than IVFFlat at equivalent recall
- At portfolio scale (< 100K embeddings), HNSW build time (seconds) is negligible

IVFFlat would only be preferable if you were pre-loading millions of embeddings in a batch — not the case here.

Default parameters (`m=16, ef_construction=64`) are correct for this scale. Tune `ef_search` at query time if recall needs improvement.

### Hybrid Re-ranking with Neo4j Graph Proximity

Vector search gives the top-K semantically similar functions. The graph proximity score boosts results that are structurally related to the query context:

```python
async def hybrid_search(query: str, repo_id: str, context_fqn: str | None, k: int = 10):
    # Step 1: Vector search — top 30 candidates
    query_embedding = await embed(query)
    candidates = await pgvector_search(query_embedding, repo_id, limit=30)
    
    # Step 2: Graph proximity boost (if caller context known)
    if context_fqn:
        nearby = await neo4j_get_neighbors(context_fqn, depth=2)
        nearby_fqns = {n["fqn"] for n in nearby}
    else:
        nearby_fqns = set()
    
    # Step 3: Re-rank with combined score
    def combined_score(candidate):
        vector_score = candidate["similarity"]         # 0.0–1.0 (cosine)
        graph_bonus = 0.2 if candidate["fqn"] in nearby_fqns else 0.0
        return vector_score + graph_bonus
    
    reranked = sorted(candidates, key=combined_score, reverse=True)
    return reranked[:k]
```

pgvector query:
```sql
SELECT fqn, file_path, start_line, source_preview,
       1 - (embedding <=> $1::vector) AS similarity
FROM code_embeddings
WHERE repo_id = $2
ORDER BY embedding <=> $1::vector
LIMIT 30;
```

The `<=>` operator is cosine distance (lower = more similar). `1 - distance` converts to similarity score for display.

---

## Recommended Build Order (Dependency Graph)

Build in this exact order — each phase is a hard dependency for the next:

```
1. Docker Compose
   ├── 2. PostgreSQL schema + migrations (Alembic)
   ├── 3. Neo4j schema (indexes + constraints via Cypher)
   └── 4. Redis connection (no schema needed)
        │
        ├── 5. AST Parsing Layer (standalone, unit-testable)
        │   └── 6. Ingestion Pipeline (clone → parse → graph → embed)
        │       └── 7. Job State Machine (Postgres jobs table + Redis pub/sub)
        │           └── 8. Ingestion SSE endpoint (/ingest + /ingest/{id}/stream)
        │
        ├── 9. Graph Query API (/dependencies, /callers, /hotspots, /orphans)
        │   └── Redis cache layer (5-min TTL wrapping each endpoint)
        │
        ├── 10. JWT Auth (register, login, /me — protects all routes above)
        │
        ├── 11. D3.js Visualizer (consumes graph API from step 9)
        │
        ├── 12. LangGraph 3-Agent Pipeline + SSE stream endpoint
        │
        └── 13. Semantic Search (pgvector + hybrid reranking)
            └── 14. Search UI (consumes step 13)
```

Steps 9, 10, 12, and 13 can be parallelized once step 8 is complete (they all depend on Neo4j data existing but not on each other).

---

## Key Architectural Decisions and Tradeoffs

| Decision | Chosen | Alternative | Tradeoff |
|----------|--------|-------------|----------|
| AST library | tree-sitter (uniform) | per-language libs (ast, javalang) | tree-sitter: one pattern, four languages, but weaker type inference than language-native |
| Language pack | tree-sitter-language-pack | py-tree-sitter-languages | language-pack is maintained; py-tree-sitter-languages is abandoned |
| Call graph cross-file resolution | Two-pass symbol table | LSP-based type resolution | Symbol table: fast, ~85% accurate; LSP: 99% accurate but requires running a language server |
| Neo4j node dedup | MERGE on fqn (unique constraint) | CREATE + manual check | MERGE is atomic and idempotent — safe for re-ingestion |
| CALLS relationship direction | (caller)-[:CALLS]->(callee) | reverse | Forward direction: "find what this calls" is a natural MATCH; reverse lookup uses incoming edge traversal |
| Job progress delivery | Redis pub/sub → SSE | WebSocket | SSE is unidirectional and sufficient; WebSocket adds reconnection complexity for no gain here |
| SSE consumption in React | fetch + ReadableStream | EventSource API | EventSource only supports GET — PR review needs POST with body |
| pgvector index type | HNSW | IVFFlat | HNSW: online inserts, lower query latency; IVFFlat: faster initial build, but needs reindex on growth |
| Embedding scope | Function-level | File-level | Function-level gives precise retrieval; file-level embeddings dilute relevance |
| Worker execution | FastAPI BackgroundTasks | Celery / ARQ | Background tasks: simpler for portfolio; Celery needed only for distributed workers |
| Job state persistence | PostgreSQL (durable) + Redis (real-time) | Redis only | PostgreSQL survives restart; Redis pub/sub is ephemeral — both together give durability + low-latency |

---

## Sources

- tree-sitter py-tree-sitter: https://github.com/tree-sitter/py-tree-sitter (MEDIUM — official repo)
- tree-sitter-language-pack: https://github.com/Goldziher/tree-sitter-language-pack (MEDIUM — active maintained alternative)
- LangGraph streaming guide: https://dev.to/kasi_viswanath/streaming-ai-agent-with-fastapi-langgraph-2025-26-guide-1nkn (MEDIUM — cross-verified with LangGraph docs)
- FastAPI SSE + Redis pub/sub: https://medium.com/deepdesk/server-sent-events-in-fastapi-using-redis-pub-sub-eba1dbfe8031 (MEDIUM — cross-verified)
- pgvector HNSW vs IVFFlat: https://aws.amazon.com/blogs/database/optimize-generative-ai-applications-with-pgvector-indexing-a-deep-dive-into-ivfflat-and-hnsw-techniques/ (MEDIUM — AWS official blog)
- pgvector HNSW recommendation: https://dev.to/philip_mcclarence_2ef9475/ivfflat-vs-hnsw-in-pgvector-which-index-should-you-use-305p (MEDIUM — cross-verified)
- Neo4j code graph: https://www.dotzlaw.com/insights/copilot-03/ (LOW — single source, but schema patterns validated against Neo4j docs)
- Neo4j indexes/constraints: https://neo4j.com/docs/cypher-manual/current/indexes/syntax/ (MEDIUM — official Neo4j documentation)
- tree-sitter call graph: https://volito.digital/using-the-tree-sitter-library-in-python-to-build-a-custom-tool-for-parsing-source-code-and-extracting-call-graphs/ (LOW — single source)
- Hybrid search Neo4j + pgvector: https://neo4j.com/blog/developer/enhancing-hybrid-retrieval-graphrag-python-package/ (MEDIUM — official Neo4j blog)
