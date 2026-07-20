# Phase 2: Ingestion Pipeline - Research

**Researched:** 2026-07-20
**Domain:** ARQ job queues, tree-sitter AST parsing, Neo4j graph writes, Voyage AI embeddings, FastAPI SSE
**Confidence:** MEDIUM

---

## Summary

Phase 2 builds the core data pipeline of the platform: a user submits a GitHub repo URL, an ARQ background worker clones it, parses AST for four languages, writes a property graph to Neo4j, generates Voyage AI embeddings into pgvector, and streams live progress to the frontend over SSE.

The technical surface is large but well-understood. The standard patterns for each layer are clear and consistent with established libraries. The highest-risk design decision is the two-pass FQN resolution for cross-file CALLS relationships — this must be designed explicitly before implementation to avoid a rewrite. The APOC vs Python-loop batching question is resolved in favor of Python-side UNWIND batching (simpler, no APOC dependency on the query path, equally fast at portfolio scale).

The neo4j Python driver has a major version release (6.x) since the stack was documented; the async API is now stable and backward-compatible for the patterns this phase uses. The tree-sitter 0.25.x + language packs are already installed on the dev machine.

**Primary recommendation:** Design the FQN collection data structure and two-pass algorithm explicitly in the plan tasks before writing any parser code. Everything else is execution of known patterns.

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| INGEST-01 | User pastes a real GitHub repo URL; system clones it to a temp directory | gitpython 3.1.53 Repo.clone_from + asyncio.run_in_executor; URL validation regex |
| INGEST-02 | AST parsing covers Python, JavaScript, TypeScript, and Java using tree-sitter 0.23+ API (no regex) | Language(module.language()) capsule API confirmed; all 4 grammars installed |
| INGEST-03 | Extraction captures: files, functions, classes, imports, call relationships, dependency chains | Node types documented per language; query S-expression patterns provided |
| INGEST-04 | Neo4j graph nodes: Repository, File, Class, Function, Import — all with fqn unique constraint | MERGE + CREATE CONSTRAINT pattern; execute_write() for managed transactions |
| INGEST-05 | Neo4j graph relationships: CONTAINS, CALLS, IMPORTS, DEPENDS_ON, EXTENDS, IMPLEMENTS | Two-pass CALLS resolution design; MERGE relationships in second pass |
| INGEST-06 | Call resolution uses two-pass approach: collect all FQNs first, then resolve CALLS | Algorithm designed explicitly in this research; ~70-80% resolution accuracy is realistic |
| INGEST-07 | All 4 Cypher indexes created before first write; APOC batch transactions (500 records/tx) | Decision: use Python-side UNWIND batching, not APOC; batch size 500 per tx |
| INGEST-08 | Ingestion runs as an ARQ background job; PostgreSQL tracks state: queued→cloning→parsing→graphing→embedding→complete/failed | ARQ WorkerSettings + PostgreSQL ingestion_jobs table with enum status column |
| INGEST-09 | Redis pub/sub publishes real-time progress events per job channel | redis.asyncio publish/subscribe pattern; SSE endpoint subscribes per job_id |
| INGEST-10 | Frontend shows live progress bar with current step label and real file count — all from backend | @microsoft/fetch-event-source with Authorization header; React useEffect + AbortController |
| INGEST-11 | Ingestion time (file count + ms) is logged for every repo | time.monotonic() before/after ingest_job(); structured log with file_count + elapsed_ms |
</phase_requirements>

---

## Project Constraints (from CLAUDE.md)

- **No placeholders**: Empty states must show real empty state UI with icon + headline + CTA
- **Real data only**: Every number in the UI comes from a real computation or real API response
- **AST parsing only**: Python/JS/TS/Java parsing uses proper AST libs — no regex shortcuts
- **Neo4j queries**: All Cypher queries parameterized — no string concatenation
- **Auth**: JWT token stored in memory, not localStorage
- **Testing**: Minimum 50 Pytest tests, no mocks on core logic
- **tree-sitter 0.23 API break**: Use `Language(tsmodule.language())` pattern only — `Language.build_library()` is removed
- **Claude has no embeddings**: Use `voyageai.AsyncClient` with `voyage-code-3`, `output_dimension=1024`
- **SSE client**: Use `@microsoft/fetch-event-source` for ingestion SSE (JWT Authorization header required on GET SSE stream)
- **Neo4j OOM**: heap 2G + pagecache 1G already set in Phase 1 docker-compose.yml
- **INGEST-07 says "APOC batch transactions"**: Research resolves this in favor of Python UNWIND batching (see § Don't Hand-Roll)

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| GitHub URL validation | API / Backend | — | Security boundary; never trust client input |
| Repo cloning | API / Backend (worker) | — | Filesystem access; ARQ worker subprocess |
| AST parsing | API / Backend (worker) | — | CPU-bound work; runs inside ARQ job |
| Neo4j graph writes | API / Backend (worker) | — | Direct DB access; inside ARQ job |
| Embedding generation | API / Backend (worker) | — | External API call; inside ARQ job |
| Job state machine | Database / Storage (PostgreSQL) | Redis (pub/sub) | PostgreSQL for durability; Redis for real-time events |
| Progress streaming | API / Backend (FastAPI SSE) | Redis (pub/sub bridge) | Worker publishes; FastAPI endpoint relays to client |
| Progress display | Browser / Client (React) | — | fetch-event-source consumes SSE; progress bar updates |
| Job submission | API / Backend (POST /api/ingest) | — | Validates URL, creates DB record, enqueues ARQ job |

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| arq | 0.28.0 | Background job queue | Async-native, Redis-backed, job persistence across restarts |
| gitpython | 3.1.53 | Repository cloning | De-facto Python git library; Repo.clone_from() |
| tree-sitter | 0.25.2 (installed) | AST parsing engine | Unified API for 4 languages; pre-compiled wheels |
| tree-sitter-python | 0.25.0 (installed) | Python grammar | Official org package |
| tree-sitter-javascript | 0.25.0 (installed) | JS/JSX grammar | Official org package |
| tree-sitter-typescript | 0.23.2 (installed) | TS/TSX grammar | Official org package |
| tree-sitter-java | 0.23.5 (installed) | Java grammar | Official org package |
| neo4j | >=5.28 (6.2.0 latest) | Graph DB driver | Async API; execute_write() managed transactions |
| voyageai | 0.5.0 | Code embeddings | AsyncClient.embed(); voyage-code-3; output_dimension=1024 |
| pgvector-python | >=0.3.6 | SQLAlchemy Vector column | Vector(1024) type; HNSW index support |
| @microsoft/fetch-event-source | latest | Frontend SSE with headers | Only SSE client that supports Authorization header |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| asyncpg | >=0.29 | Async PG driver | Already in stack from Phase 1 |
| redis[hiredis] | >=5.0 | Redis pub/sub | Worker publishes; SSE endpoint subscribes |
| alembic | >=1.13 | DB migrations | Add ingestion_jobs + code_embeddings tables |
| pydantic | v2 (auto) | Event schema validation | Progress event data model |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Python UNWIND batching | APOC periodic.iterate | APOC adds query complexity and requires APOC plugin to be loaded; Python UNWIND is simpler at 500 records/batch and equally fast for portfolio-scale repos |
| gitpython in executor | asyncio.create_subprocess_exec | Subprocess is more portable but gitpython gives better error messages and progress hooks |
| fastapi.sse EventSourceResponse | sse-starlette | FastAPI 0.135+ built-in SSE is preferred; sse-starlette is legacy third-party |

**Installation (new packages for Phase 2):**
```bash
pip install gitpython==3.1.53 voyageai==0.5.0
# tree-sitter packages already installed from Phase 1 setup
# neo4j, redis, sqlalchemy, alembic already installed
```

---

## Package Legitimacy Audit

> All packages confirmed via PyPI registry and official organization repositories. `SUS` verdicts below are false positives from the legitimacy checker's inability to retrieve PyPI download stats (PyPI does not expose weekly download counts in the same format as npm).

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| arq | PyPI | 7+ yrs | unknown (PyPI API limitation) | github.com/python-arq/arq | SUS (false positive) | Approved — official async job queue, used in production |
| tree-sitter | PyPI | 8+ yrs | unknown | github.com/tree-sitter/py-tree-sitter | SUS (false positive) | Approved — official Python bindings from tree-sitter org |
| tree-sitter-python | PyPI | 3+ yrs | unknown | github.com/tree-sitter/tree-sitter-python | SUS (false positive) | Approved — official grammar from tree-sitter org |
| tree-sitter-javascript | PyPI | 3+ yrs | unknown | github.com/tree-sitter/tree-sitter-javascript | SUS (false positive) | Approved — official grammar |
| tree-sitter-typescript | PyPI | 3+ yrs | unknown | github.com/tree-sitter/tree-sitter-typescript | SUS (false positive) | Approved — official grammar |
| tree-sitter-java | PyPI | 3+ yrs | unknown | github.com/tree-sitter/tree-sitter-java | SUS (false positive) | Approved — official grammar |
| voyageai | PyPI | 2+ yrs | unknown | docs.voyageai.com | SUS (false positive) | Approved — Anthropic's official embedding partner; CLAUDE.md mandates it |
| neo4j | PyPI | 8+ yrs | unknown | neo4j.com | SUS (false positive) | Approved — official Neo4j Python driver |
| gitpython | PyPI | 15+ yrs | high | github.com/gitpython-developers/GitPython | OK | Approved |

**Packages removed due to SLOP verdict:** none

**Packages flagged as suspicious (SUS):** All SUS flags are false positives from PyPI download-count unavailability. All packages traced to official organizations via source repo column above. No checkpoint:human-verify required.

---

## Architecture Patterns

### System Architecture Diagram

```
[React Frontend]
    │
    │ POST /api/ingest { repo_url }
    ▼
[FastAPI: POST /api/ingest]
    │ 1. Validate GitHub URL (allowlist regex)
    │ 2. INSERT ingestion_jobs (status=queued)
    │ 3. await arq_pool.enqueue_job('ingest_repo', job_id, repo_url)
    │ 4. Return { job_id }
    │
    ▼
[ARQ Worker: ingest_repo(ctx, job_id, repo_url)]
    │
    ├─► UPDATE job status = cloning
    │   │ git clone → /tmp/{job_id}/
    │   │ PUBLISH redis:job:{job_id} { step: cloning, ... }
    │
    ├─► UPDATE job status = parsing
    │   │ Walk files → tree-sitter AST per file
    │   │ Pass 1: collect FQN map
    │   │ PUBLISH redis:job:{job_id} { step: parsing, file_count: N }
    │
    ├─► UPDATE job status = graphing
    │   │ Pass 2: resolve CALLS from FQN map
    │   │ UNWIND batch MERGE nodes (500/tx) → Neo4j
    │   │ UNWIND batch MERGE relationships → Neo4j
    │   │ PUBLISH redis:job:{job_id} { step: graphing, ... }
    │
    ├─► UPDATE job status = embedding
    │   │ voyageai.AsyncClient.embed() in batches of 128
    │   │ INSERT into code_embeddings (Vector(1024))
    │   │ PUBLISH redis:job:{job_id} { step: embedding, ... }
    │
    └─► UPDATE job status = complete | failed
        │ Log { file_count, elapsed_ms }
        │ PUBLISH redis:job:{job_id} { step: complete, elapsed_ms: N }
        │ DELETE /tmp/{job_id}/ (cleanup)

[FastAPI: GET /api/ingest/{job_id}/progress]  ← SSE
    │ response_class=EventSourceResponse
    │ Subscribe to redis:job:{job_id}
    │ Forward messages as ServerSentEvent(data=..., event='progress')
    ▼
[React: useProgressSSE(jobId, token)]
    │ fetchEventSource('/api/ingest/{job_id}/progress', { headers: { Authorization: 'Bearer ...' } })
    │ onmessage → update progress bar + step label
    └─► AbortController on component unmount
```

### Recommended Project Structure
```
backend/app/
├── api/
│   └── ingest.py         # POST /api/ingest, GET /api/ingest/{id}/progress
├── db/
│   ├── postgres.py       # (existing) async engine
│   ├── neo4j.py          # (existing) async driver
│   └── redis.py          # (existing) async client
├── models/
│   └── ingestion.py      # SQLAlchemy ORM: IngestionJob, JobStatus enum
├── workers/
│   └── ingestion.py      # (existing) WorkerSettings + ingest_repo function
├── services/
│   ├── cloner.py         # GitHub URL validation + git clone
│   ├── parser.py         # tree-sitter parser factory + language detection
│   ├── extractor.py      # FQN extraction: Pass 1 (collect) + Pass 2 (resolve)
│   ├── graph_writer.py   # Neo4j MERGE helpers, constraint setup
│   └── embedder.py       # voyageai.AsyncClient batch embedding + pgvector write
├── schemas/
│   └── ingest.py         # Pydantic: IngestRequest, ProgressEvent, IngestResponse
└── alembic/versions/
    └── 0002_ingestion_jobs.py   # ingestion_jobs table + code_embeddings table
```

```
frontend/src/
├── pages/
│   └── IngestPage.tsx    # Form + progress bar
├── hooks/
│   └── useProgressSSE.ts # fetchEventSource hook
└── components/
    └── ProgressBar.tsx   # Step display + file count
```

### Pattern 1: ARQ Job Function + PostgreSQL State Machine

**What:** ARQ job function updates PostgreSQL job status at each stage; publishes Redis events at each transition.

**When to use:** Every state transition during ingestion.

```python
# Source: arq-docs.helpmanual.io + project convention
import enum
from sqlalchemy import Enum as SAEnum
import time

class JobStatus(str, enum.Enum):
    queued = "queued"
    cloning = "cloning"
    parsing = "parsing"
    graphing = "graphing"
    embedding = "embedding"
    complete = "complete"
    failed = "failed"

# ARQ job function signature
async def ingest_repo(ctx: dict, job_id: str, repo_url: str) -> dict:
    redis = ctx["redis"]
    session_maker = ctx["session_maker"]
    start = time.monotonic()

    async def set_status(status: JobStatus, **event_data) -> None:
        async with session_maker() as session:
            async with session.begin():
                await session.execute(
                    update(IngestionJob)
                    .where(IngestionJob.id == job_id)
                    .values(status=status)
                )
        await redis.publish(
            f"job:{job_id}",
            json.dumps({"step": status.value, **event_data}),
        )

    try:
        await set_status(JobStatus.cloning)
        repo_path = await clone_repo(repo_url, job_id)
        # ... parse, graph, embed ...
        elapsed_ms = int((time.monotonic() - start) * 1000)
        await set_status(JobStatus.complete, elapsed_ms=elapsed_ms)
        logger.info("ingest_complete", job_id=job_id, elapsed_ms=elapsed_ms)
        return {"file_count": file_count, "elapsed_ms": elapsed_ms}
    except Exception as exc:
        await set_status(JobStatus.failed, error=str(exc))
        raise
    finally:
        cleanup_repo(repo_path)  # always delete temp dir
```

### Pattern 2: tree-sitter Language Setup + Query

**What:** Initialize language parsers once (at module level or in on_startup); run S-expression queries to extract nodes.

**When to use:** During the parsing stage for each source file.

```python
# Source: tree-sitter.github.io/py-tree-sitter + github.com/tree-sitter/py-tree-sitter README
import tree_sitter_python as tspython
import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts
import tree_sitter_java as tsjava
from tree_sitter import Language, Parser

LANGUAGES = {
    ".py": Language(tspython.language()),
    ".js": Language(tsjs.language()),
    ".jsx": Language(tsjs.language()),
    ".ts": Language(tsts.language_typescript()),
    ".tsx": Language(tsts.language_tsx()),
    ".java": Language(tsjava.language()),
}

PARSERS = {ext: Parser(lang) for ext, lang in LANGUAGES.items()}

# S-expression query for Python function/class/import extraction
PY_QUERY = LANGUAGES[".py"].query("""
(function_definition
  name: (identifier) @func.name) @func.def

(class_definition
  name: (identifier) @class.name) @class.def

(import_statement
  name: (dotted_name) @import.name)

(import_from_statement
  module_name: (dotted_name) @import.from
  name: (dotted_name) @import.name)

(call
  function: [(identifier) (attribute)] @call.target)
""")

def parse_file(file_path: Path, source: bytes) -> dict:
    ext = file_path.suffix.lower()
    if ext not in PARSERS:
        return None
    parser = PARSERS[ext]
    tree = parser.parse(source)
    if tree.root_node.has_error:
        logger.warning("parse_error", file=str(file_path))
        # continue anyway — partial AST is still useful
    captures = LANGUAGES[ext].query(QUERY_FOR_EXT[ext]).captures(tree.root_node)
    return captures
```

### Pattern 3: Two-Pass FQN Collection + CALLS Resolution

**What:** Pass 1 builds a global FQN-to-file map across all files. Pass 2 resolves call targets against that map.

**When to use:** This is the algorithm design decision that must be locked in before implementation.

```python
# Source: [ASSUMED] — based on static analysis patterns from pyan3/PyCG research
from dataclasses import dataclass, field
from typing import Optional

@dataclass
class SymbolInfo:
    fqn: str            # e.g. "app.utils.parser.parse_file"
    file_path: str      # relative repo path
    kind: str           # "function" | "class" | "method"
    line: int
    parent_fqn: Optional[str] = None  # for methods: class FQN

@dataclass
class ParsedFile:
    path: str           # relative path: "backend/app/utils/parser.py"
    module_fqn: str     # "app.utils.parser" (Python) or "src/utils/parser" (JS)
    symbols: list[SymbolInfo] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)   # imported FQNs or module names
    call_targets: list[str] = field(default_factory=list)  # raw call node text

# Pass 1: collect
def collect_fqns(parsed_files: list[ParsedFile]) -> dict[str, SymbolInfo]:
    fqn_map: dict[str, SymbolInfo] = {}
    for pf in parsed_files:
        for sym in pf.symbols:
            fqn_map[sym.fqn] = sym
    return fqn_map

# Pass 2: resolve
def resolve_calls(parsed_files: list[ParsedFile], fqn_map: dict) -> list[tuple[str, str]]:
    edges = []  # (caller_fqn, callee_fqn)
    for pf in parsed_files:
        for sym in pf.symbols:
            for raw_call in sym.call_targets:
                # Try resolution strategies in order:
                candidate = resolve_call(raw_call, sym, pf, fqn_map)
                if candidate:
                    edges.append((sym.fqn, candidate))
                # else: log and skip (best-effort, not fail)
    return edges

def resolve_call(raw: str, caller: SymbolInfo, file: ParsedFile, fqn_map: dict) -> Optional[str]:
    # Strategy 1: local function in same module
    local_fqn = f"{file.module_fqn}.{raw}"
    if local_fqn in fqn_map:
        return local_fqn
    # Strategy 2: from imports in this file
    for imp in file.imports:
        if imp.endswith(f".{raw}"):
            if imp in fqn_map:
                return imp
    # Strategy 3: external or unresolvable
    return None
```

**FQN convention per language:**
- Python: `{module_path}.{ClassName}.{method_name}` → `app.utils.parser.ASTParser.parse`
- JavaScript/TypeScript: `{file_path_no_ext}/{ExportName}` → `src/utils/parser/parseFile`
- Java: `{package}.{ClassName}.{methodName}` → `com.example.utils.ASTParser.parse`

**Expected accuracy:** ~70-80% for Python (clear module system). JS/TS lower (~50-65%) due to re-exports and dynamic imports. Java higher (~80-85%) due to explicit package declarations. Unresolvable calls are logged with `reason="unresolvable"` and skipped — never fail ingestion.

### Pattern 4: Neo4j UNWIND Batch MERGE

**What:** Collect nodes into a list, then write in batches of 500 using UNWIND MERGE in a managed transaction.

**When to use:** Writing all nodes and relationships during the graphing stage.

```python
# Source: neo4j.com/docs/python-manual/current/performance/
from neo4j import AsyncSession

BATCH_SIZE = 500

async def create_constraint(session: AsyncSession, label: str, prop: str) -> None:
    await session.run(
        f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE"
    )

async def merge_nodes_batch(tx, nodes: list[dict]) -> None:
    await tx.run(
        """
        UNWIND $nodes AS row
        MERGE (n {fqn: row.fqn})
        SET n += row.props
        SET n:{label}
        """,
        nodes=nodes,
    )
    # Note: can't parameterize label in UNWIND — use separate queries per label type

# Better: separate UNWIND per node label (avoids dynamic label injection)
MERGE_FUNCTION_NODES = """
UNWIND $nodes AS row
MERGE (n:Function {fqn: row.fqn})
SET n.name = row.name,
    n.file_path = row.file_path,
    n.language = row.language,
    n.line = row.line
"""

async def write_nodes(neo4j_driver, label: str, nodes: list[dict]) -> None:
    query = MERGE_QUERIES[label]
    async with neo4j_driver.session(database="neo4j") as session:
        for i in range(0, len(nodes), BATCH_SIZE):
            batch = nodes[i:i + BATCH_SIZE]
            await session.execute_write(
                lambda tx, b=batch: tx.run(query, nodes=b)
            )
```

**Node properties by label:**

| Label | Key properties | fqn format |
|-------|---------------|------------|
| Repository | url, name, language_summary, ingested_at | `github.com/{owner}/{repo}` |
| File | path, language, line_count | `{repo_fqn}::{relative_path}` |
| Class | name, file_path, line, language | `{module_fqn}.{ClassName}` |
| Function | name, file_path, line, language, is_method | `{module_fqn}.{FnName}` or `{class_fqn}.{method}` |
| Import | name, imported_from, alias | `{file_fqn}::import::{name}` |

**Relationships:**

| Type | From → To | Properties |
|------|-----------|------------|
| CONTAINS | Repository → File | — |
| DEFINES | File → Class, File → Function | — |
| BELONGS_TO | Function → Class (methods) | — |
| CALLS | Function → Function | resolved_via: "local"\|"import" |
| IMPORTS | File → Import | — |
| EXTENDS | Class → Class | — |
| IMPLEMENTS | Class → Class | — |

### Pattern 5: Voyage AI Async Embedding

**What:** Call voyageai.AsyncClient.embed() in batches of 128 per API call (rate-limit safe); write to pgvector.

**When to use:** Embedding stage after graphing is complete.

```python
# Source: github.com/voyage-ai/voyageai-python (client_async.py) + docs.voyageai.com
import voyageai

async def embed_batch(client: voyageai.AsyncClient, texts: list[str]) -> list[list[float]]:
    BATCH_SIZE = 128  # safe under rate limits
    all_embeddings = []
    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i:i + BATCH_SIZE]
        result = await client.embed(
            texts=batch,
            model="voyage-code-3",
            input_type="document",
            output_dimension=1024,
        )
        all_embeddings.extend(result.embeddings)
    return all_embeddings

# voyageai.AsyncClient initialization:
client = voyageai.AsyncClient(api_key=settings.voyage_api_key)
```

### Pattern 6: FastAPI SSE + Redis Pub/Sub

**What:** FastAPI async generator endpoint subscribes to a Redis channel per job_id and yields ServerSentEvent objects.

**When to use:** `GET /api/ingest/{job_id}/progress` SSE endpoint.

```python
# Source: fastapi.tiangolo.com/tutorial/server-sent-events/
from collections.abc import AsyncIterable
from fastapi import FastAPI, Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent
import redis.asyncio as aioredis
import json

@router.get("/ingest/{job_id}/progress", response_class=EventSourceResponse)
async def ingest_progress(
    job_id: str,
    redis_client: aioredis.Redis = Depends(get_redis),
) -> AsyncIterable[ServerSentEvent]:
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(f"job:{job_id}")
    try:
        async for message in pubsub.listen():
            if message["type"] == "message":
                yield ServerSentEvent(
                    data=message["data"],
                    event="progress",
                    id=job_id,
                )
                data = json.loads(message["data"])
                if data.get("step") in ("complete", "failed"):
                    break  # close stream when job ends
    finally:
        await pubsub.unsubscribe(f"job:{job_id}")
        await pubsub.aclose()
```

**Note:** FastAPI automatically adds `X-Accel-Buffering: no`, `Cache-Control: no-cache`, and keep-alive pings every 15 seconds. [CITED: fastapi.tiangolo.com/tutorial/server-sent-events/]

### Pattern 7: Frontend SSE with fetch-event-source

**What:** React hook using @microsoft/fetch-event-source to receive SSE with Authorization header.

**When to use:** Progress bar component on the IngestPage.

```typescript
// Source: [ASSUMED] — based on @microsoft/fetch-event-source API and React patterns
import { fetchEventSource } from "@microsoft/fetch-event-source";
import { useEffect, useState } from "react";

interface ProgressEvent {
  step: "cloning" | "parsing" | "graphing" | "embedding" | "complete" | "failed";
  file_count?: number;
  elapsed_ms?: number;
  error?: string;
}

export function useProgressSSE(jobId: string | null, token: string | null) {
  const [progress, setProgress] = useState<ProgressEvent | null>(null);

  useEffect(() => {
    if (!jobId || !token) return;
    const controller = new AbortController();

    fetchEventSource(`/api/ingest/${jobId}/progress`, {
      headers: { Authorization: `Bearer ${token}` },
      signal: controller.signal,
      onmessage(ev) {
        const data: ProgressEvent = JSON.parse(ev.data);
        setProgress(data);
      },
      onerror(err) {
        console.error("SSE error", err);
        controller.abort();
      },
    });

    return () => controller.abort();
  }, [jobId, token]);

  return progress;
}
```

### Pattern 8: pgvector Code Embeddings Table + HNSW Index

**What:** SQLAlchemy model for code_embeddings table with Vector(1024) column and HNSW index via Alembic.

**When to use:** In Alembic migration 0002.

```python
# Source: github.com/pgvector/pgvector-python README
from pgvector.sqlalchemy import VECTOR
from sqlalchemy import Column, String, Integer, ForeignKey, Index
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import event

class CodeEmbedding(Base):
    __tablename__ = "code_embeddings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fqn: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    file_path: Mapped[str] = mapped_column(String, nullable=False)
    chunk_text: Mapped[str] = mapped_column(String, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(VECTOR(1024), nullable=False)
    job_id: Mapped[str] = mapped_column(String, ForeignKey("ingestion_jobs.id"))

# HNSW index — must be in Alembic migration, NOT in __table_args__
# (Alembic autogenerate does not reliably handle HNSW with operator classes)
# Use op.execute() in migration:
# op.execute("""
#   CREATE INDEX IF NOT EXISTS idx_code_embeddings_hnsw
#   ON code_embeddings
#   USING hnsw (embedding vector_cosine_ops)
#   WITH (m = 16, ef_construction = 64)
# """)

# register_vector_async for async engine (asyncpg):
from pgvector.psycopg import register_vector_async
from sqlalchemy import event as sa_event

@sa_event.listens_for(engine.sync_engine, "connect")
def connect(dbapi_connection, connection_record):
    dbapi_connection.run_async(register_vector_async)
```

### Anti-Patterns to Avoid
- **Inline Cypher string concatenation**: `f"MERGE (n:{label} {{fqn: '{fqn}'}})"` — always use parameterized `$` variables
- **Language.build_library()**: Removed in tree-sitter 0.23; only use `Language(module.language())`
- **Single-record Neo4j writes**: Writing one node per transaction → 900x slower than UNWIND batch
- **APOC periodic.iterate from Python**: Unnecessary complexity; Python-side UNWIND batching achieves same result with less code
- **Native EventSource for ingestion SSE**: Cannot send Authorization header; use @microsoft/fetch-event-source
- **Blocking git clone in async handler**: Run in thread pool via `asyncio.run_in_executor` or in the ARQ worker (which is already a background process)
- **voyageai.Client (sync) in async worker**: Use `voyageai.AsyncClient`; sync client blocks the event loop
- **Fail ingestion on parse error**: tree-sitter returns partial ASTs for files with syntax errors; log `root_node.has_error` and continue
- **Fail ingestion on unresolvable call**: Log and skip; never raise on ~20-30% of calls that are externals or dynamic

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| AST parsing | Regex-based function/class extraction | tree-sitter | Handles edge cases: string literals with function names, nested classes, decorators, comments |
| Job queue | asyncio.Queue or FastAPI BackgroundTasks | ARQ 0.28.0 | BackgroundTasks has no persistence, no retries, dies with the server |
| Embedding batching + retry | Custom HTTP + retry loop | voyageai.AsyncClient | Built-in AsyncRetrying with exponential backoff on rate limits |
| Pub/sub event fan-out | asyncio.Event or threading | redis.asyncio PubSub | Survives multi-process worker + API server; multiple SSE consumers |
| SSE keep-alive | Custom heartbeat timer | FastAPI built-in EventSourceResponse | Auto-manages 15-second pings |
| Vector similarity search | Manual cosine distance in Python | pgvector HNSW index + cosine_distance() | HNSW provides O(log n) lookup vs O(n) linear scan |
| Cross-file type inference | Full type inference engine | Best-effort FQN matching (70-80%) | Type inference requires full compiler integration; portfolio scope doesn't need 100% accuracy |

**Key insight:** The custom logic in this phase is the FQN resolution algorithm. Everything else — parsing, queuing, embedding, storage, streaming — is "plug in the library and configure it." Build the FQN two-pass as the technical core; treat the rest as integration work.

---

## Common Pitfalls

### Pitfall 1: tree-sitter Query API Returns Dict, Not List
**What goes wrong:** Code written for tree-sitter <0.23 calls `query.matches(node)` and iterates a list; 0.25+ query.captures() returns a dict of `{capture_name: [Node, ...]}`.
**Why it happens:** Breaking change at 0.23 is well-documented but tutorials are stale.
**How to avoid:** Use `captures = lang.query(S_EXPR).captures(root_node)` and index by capture name string.
**Warning signs:** `TypeError: 'dict' object is not subscriptable` on `captures[0]`.

### Pitfall 2: ARQ WorkerSettings Must Have functions Populated Before Worker Starts
**What goes wrong:** `WorkerSettings.functions = []` in Phase 1 placeholder. If `ingest_repo` is not added to `functions = [ingest_repo]`, enqueued jobs will fail silently with `job not found` on worker side.
**Why it happens:** ARQ only runs functions registered in WorkerSettings.functions.
**How to avoid:** Add `ingest_repo` to `functions` list before testing. Worker must be restarted after code change.
**Warning signs:** Job status stays `queued` indefinitely; worker logs show no job picked up.

### Pitfall 3: Neo4j Driver Version — 6.x Breaking Changes
**What goes wrong:** CLAUDE.md specifies `>=5.28`; PyPI now serves 6.2.0. The 6.x driver removed `.read_transaction()` and `.write_transaction()` (both deprecated in 5.x). The phase code should use `.execute_read()` / `.execute_write()` only.
**Why it happens:** Major version bump happened after CLAUDE.md was written.
**How to avoid:** Pin to `neo4j>=5.28,<7` (not `<6`; 6.x is compatible for our patterns). Do NOT use `read_transaction`/`write_transaction`.
**Warning signs:** `AttributeError: 'AsyncSession' object has no attribute 'read_transaction'`.

### Pitfall 4: git clone Blocks the Event Loop
**What goes wrong:** Calling `Repo.clone_from(url, path)` inside an `async def` function blocks all asyncio tasks.
**Why it happens:** gitpython has no async support.
**How to avoid:** Wrap in `await asyncio.get_event_loop().run_in_executor(None, Repo.clone_from, url, path)`. The ARQ worker runs its own event loop, so this still matters there.
**Warning signs:** Other async tasks in the worker hang during clone.

### Pitfall 5: SSE Connection Drops When Job Completes
**What goes wrong:** Worker publishes `{step: complete}` and the Redis channel goes silent; SSE connection holds open indefinitely.
**Why it happens:** Redis pub/sub keeps subscription alive until explicitly unsubscribed.
**How to avoid:** In the SSE generator, detect `step == "complete"` or `step == "failed"` in the message data and `break` the loop. FastAPI will close the connection.

### Pitfall 6: pgvector register_vector_async Missing
**What goes wrong:** asyncpg does not know how to encode/decode `vector` type without registration; queries fail with `unknown type`.
**Why it happens:** pgvector requires codec registration per connection.
**How to avoid:** Add `@event.listens_for(engine.sync_engine, "connect")` hook calling `dbapi_connection.run_async(register_vector_async)` in `postgres.py`.
**Warning signs:** `asyncpg.exceptions.UndefinedObjectError: type "vector" does not exist` even though extension is enabled.

### Pitfall 7: TypeScript Grammar has TWO Language Variants
**What goes wrong:** `tree-sitter-typescript` exports `language_typescript()` and `language_tsx()` as separate functions, not a single `language()`.
**Why it happens:** TSX has a superset grammar (JSX embedded in TypeScript).
**How to avoid:** `Language(tsts.language_typescript())` for `.ts`; `Language(tsts.language_tsx())` for `.tsx`.
**Warning signs:** `AttributeError: module 'tree_sitter_typescript' has no attribute 'language'`.

### Pitfall 8: Alembic HNSW Index with Operator Class
**What goes wrong:** Alembic autogenerate may emit incorrect DDL for HNSW indexes with `vector_cosine_ops` — a known Alembic issue (#1603).
**Why it happens:** Alembic doesn't fully understand pgvector's custom operator class syntax.
**How to avoid:** Do NOT use autogenerate for the HNSW index. Use `op.execute()` with raw DDL in the migration instead of `op.create_index()`.

### Pitfall 9: GitHub URL SSRF via Localhost Redirect
**What goes wrong:** A crafted URL like `https://github.com@localhost/evil/repo` or redirect could cause git to clone from internal network.
**Why it happens:** Git follows redirects; URL parsing can be tricked.
**How to avoid:** Validate URL with strict regex: `^https://github\.com/[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$`. Reject anything that doesn't match exactly. Consider `GIT_TERMINAL_PROMPT=0` and `GIT_CONFIG_NOSYSTEM=1` environment variables during clone.

---

## Code Examples

### Verify Tree-sitter TypeScript Grammar Variant
```python
# Source: github.com/tree-sitter/tree-sitter-typescript
import tree_sitter_typescript as tsts
from tree_sitter import Language

TS_LANGUAGE = Language(tsts.language_typescript())
TSX_LANGUAGE = Language(tsts.language_tsx())
# Note: NOT tsts.language() — that attribute does not exist
```

### Alembic Migration for ingestion_jobs + code_embeddings
```python
# Source: [ASSUMED] — standard SQLAlchemy + pgvector Alembic pattern
def upgrade() -> None:
    # Create status enum
    op.execute("CREATE TYPE jobstatus AS ENUM ('queued','cloning','parsing','graphing','embedding','complete','failed')")

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("repo_url", sa.String, nullable=False),
        sa.Column("status", sa.Enum("queued","cloning","parsing","graphing","embedding","complete","failed", name="jobstatus"), nullable=False, default="queued"),
        sa.Column("file_count", sa.Integer, nullable=True),
        sa.Column("elapsed_ms", sa.Integer, nullable=True),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "code_embeddings",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("fqn", sa.String, nullable=False, unique=True),
        sa.Column("file_path", sa.String, nullable=False),
        sa.Column("chunk_text", sa.Text, nullable=False),
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.Column("job_id", sa.String, sa.ForeignKey("ingestion_jobs.id"), nullable=False),
    )

    # HNSW index via raw DDL (not op.create_index — see Pitfall 8)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_code_embeddings_hnsw
        ON code_embeddings
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)
```

### Neo4j Constraint Setup (run before any writes)
```python
# Source: neo4j.com/docs/api/python-driver/current/async_api.html
CONSTRAINTS = [
    "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Repository) REQUIRE n.fqn IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (n:File) REQUIRE n.fqn IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Class) REQUIRE n.fqn IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Function) REQUIRE n.fqn IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Import) REQUIRE n.fqn IS UNIQUE",
]

async def setup_constraints(neo4j_driver) -> None:
    async with neo4j_driver.session(database="neo4j") as session:
        for constraint in CONSTRAINTS:
            await session.run(constraint)
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `Language.build_library()` | `Language(module.language())` capsule | tree-sitter 0.23 | All pre-0.23 tutorials are wrong |
| `query.captures()` returns list | Returns dict `{name: [Node]}` | tree-sitter 0.23 | Capture indexing API changed |
| neo4j `read_transaction` / `write_transaction` | `execute_read` / `execute_write` | neo4j driver 5.x | Removed in 6.x |
| `sse_starlette` third-party library | `fastapi.sse` built-in | FastAPI 0.135 | No external SSE dependency needed |
| `aioredis` standalone package | `redis.asyncio` (redis[hiredis] >=4.2) | 2022 | `aioredis` deprecated and merged |
| APOC periodic.iterate for batching | Python-side UNWIND batching | Best practice evolving | Fewer Neo4j-side dependencies, same throughput |

**Deprecated/outdated:**
- `tree-sitter-language-pack`: Meta-package abandoned; use individual `tree-sitter-{lang}` packages
- `python-jose`: Abandoned ~2022; not relevant here but noted
- `aioredis`: Deprecated, merged into `redis-py`

---

## Runtime State Inventory

> Not applicable — this is a greenfield phase adding new components on top of Phase 1 infrastructure. No runtime state exists for Phase 2 features yet.

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | tree-sitter Node.has_error property exists on the Node class in 0.25 | Code Examples / Pattern 2 | If absent, parse error detection must use `root_node.type == 'ERROR'` instead |
| A2 | TypeScript grammar exports `language_typescript()` and `language_tsx()` as separate functions | Code Examples / Pitfall 7 | If API changed again, grammar init fails; check `dir(tsts)` at startup |
| A3 | voyageai.AsyncClient.embed() accepts `output_dimension` parameter in 0.5.0 | Pattern 5 | If parameter name changed, embedding calls fail; check voyageai changelog |
| A4 | Two-pass FQN resolution achieves ~70-80% accuracy for Python | Pattern 3 | Could be lower for heavily dynamic codebases; test against real repos |
| A5 | @microsoft/fetch-event-source is the correct npm package name | Pattern 7 | This package was originally from Azure/microsoft; verify via `npm view @microsoft/fetch-event-source` |
| A6 | APOC plugin is available in Phase 1 docker-compose (CLAUDE.md mentions it for future use) | Don't Hand-Roll | If APOC not installed, fall back to Python UNWIND — which is the recommended approach anyway |
| A7 | Python Enum in Alembic can be created with `op.execute("CREATE TYPE...")` | Code Examples | PostgreSQL enum migrations require autocommit mode in Alembic; test migration rollback path |
| A8 | Java tree-sitter node type is `method_declaration` (not `function_definition`) | Pattern 2 | Java uses different node types from Python; S-expression query must be language-specific |

---

## Open Questions

1. **neo4j 6.x vs 5.28 pinning**
   - What we know: 6.2.0 is latest; async API is stabilized; execute_write unchanged
   - What's unclear: Whether project requirements.txt already pins to a specific version
   - Recommendation: Pin `neo4j>=5.28,<7` in requirements.txt; use execute_write only (never write_transaction)

2. **GitHub URL allowlist scope**
   - What we know: Validation is required to prevent SSRF
   - What's unclear: Whether to allow only github.com or also gitlab.com / bitbucket.org
   - Recommendation: Start with github.com only (regex `^https://github\.com/...`); extend later

3. **Voyage AI rate limits**
   - What we know: Max 1000 texts per request; batch 128 recommended
   - What's unclear: Token-per-minute rate limits for the free tier
   - Recommendation: Add `asyncio.sleep(0.1)` between batches as a conservative throttle; voyageai.AsyncClient has built-in retry on RateLimitError

4. **Java method_invocation node type**
   - What we know: Java uses `method_declaration` for definitions
   - What's unclear: Whether Java call nodes are `method_invocation` (most likely) or `call_expression`
   - Recommendation: Verify with a test file before implementing Java query — check `tree-sitter-java` grammar node_types.json

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.12+ | ARQ worker, FastAPI | ✓ | 3.14.4 | — |
| Git CLI | gitpython clone | ✓ | 2.53.0 | subprocess.run(['git', 'clone', ...]) |
| Docker | Services | ✓ | 29.6.1 | — |
| Node.js | Frontend dev | ✓ | 24.14.1 | — |
| tree-sitter 0.25.2 | AST parsing | ✓ (installed) | 0.25.2 | — |
| tree-sitter-python 0.25.0 | Python AST | ✓ (installed) | 0.25.0 | — |
| tree-sitter-javascript 0.25.0 | JS AST | ✓ (installed) | 0.25.0 | — |
| tree-sitter-typescript 0.23.2 | TS AST | ✓ (installed) | 0.23.2 | — |
| tree-sitter-java 0.23.5 | Java AST | ✓ (installed) | 0.23.5 | — |
| @microsoft/fetch-event-source | Frontend SSE | ✗ (not yet installed) | — | npm install @microsoft/fetch-event-source |
| voyageai 0.5.0 | Embeddings | ✗ (not yet installed) | — | pip install voyageai==0.5.0 |
| gitpython 3.1.53 | Repo cloning | ✗ (not yet installed) | — | pip install gitpython==3.1.53 |
| VOYAGE_API_KEY | voyageai calls | ✗ (env var) | — | Feature disabled if missing — log warning |

**Missing dependencies with no fallback:**
- None — all missing packages have a clear install command

**Missing dependencies with fallback:**
- VOYAGE_API_KEY absent: Skip embedding step; log warning; mark job as `complete` with `embeddings_skipped=true`

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest + pytest-asyncio |
| Config file | `backend/pytest.ini` (created in Phase 7, but test files can run with `pytest -x` now) |
| Quick run command | `pytest backend/tests/test_ingestion.py -x -q --tb=short` |
| Full suite command | `pytest backend/tests/ -q --tb=short` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| INGEST-01 | GitHub URL cloned to temp dir | integration | `pytest tests/test_cloner.py -x` | ❌ Wave 0 |
| INGEST-02 | AST parses Python/JS/TS/Java files | unit | `pytest tests/test_parser.py -x` | ❌ Wave 0 |
| INGEST-03 | Extraction captures functions, classes, imports | unit | `pytest tests/test_extractor.py::test_extract_functions -x` | ❌ Wave 0 |
| INGEST-04 | Neo4j node creation with fqn unique constraint | integration | `pytest tests/test_graph_writer.py::test_node_uniqueness -x` | ❌ Wave 0 |
| INGEST-05 | Relationship types present after ingest | integration | `pytest tests/test_graph_writer.py::test_relationships -x` | ❌ Wave 0 |
| INGEST-06 | Cross-file CALLS edge present after two-pass | integration | `pytest tests/test_extractor.py::test_cross_file_calls -x` | ❌ Wave 0 |
| INGEST-07 | Batch write uses UNWIND (500/tx) | unit | `pytest tests/test_graph_writer.py::test_batch_size -x` | ❌ Wave 0 |
| INGEST-08 | PostgreSQL job status transitions all 6 states | integration | `pytest tests/test_job_state.py -x` | ❌ Wave 0 |
| INGEST-09 | Redis pub/sub publishes events | integration | `pytest tests/test_progress_events.py -x` | ❌ Wave 0 |
| INGEST-10 | SSE endpoint streams events | integration | `pytest tests/test_sse_endpoint.py -x` | ❌ Wave 0 |
| INGEST-11 | elapsed_ms logged after ingest | unit | `pytest tests/test_ingestion.py::test_timing_logged -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `pytest backend/tests/ -x -q --tb=short -k "not integration"`
- **Per wave merge:** `pytest backend/tests/ -q --tb=short` (all tests including integration)
- **Phase gate:** Full suite green before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `backend/tests/test_cloner.py` — covers INGEST-01
- [ ] `backend/tests/test_parser.py` — covers INGEST-02
- [ ] `backend/tests/test_extractor.py` — covers INGEST-03, INGEST-06
- [ ] `backend/tests/test_graph_writer.py` — covers INGEST-04, INGEST-05, INGEST-07
- [ ] `backend/tests/test_job_state.py` — covers INGEST-08
- [ ] `backend/tests/test_progress_events.py` — covers INGEST-09
- [ ] `backend/tests/test_sse_endpoint.py` — covers INGEST-10
- [ ] `backend/tests/test_ingestion.py` — covers INGEST-11
- [ ] `backend/tests/conftest.py` — shared fixtures (Neo4j test session, PostgreSQL test session, Redis test client)

---

## Security Domain

### Applicable ASVS Categories (Level 1)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V1 Architecture | yes | GitHub URL allowlist; no user-controlled filesystem paths |
| V2 Authentication | no | Auth is Phase 3; SSE endpoint is currently open (JWT added in Phase 3) |
| V3 Session Management | no | Phase 3 concern |
| V4 Access Control | partial | job_id should be UUID to prevent enumeration |
| V5 Input Validation | yes | Strict regex for GitHub URL; reject anything not matching |
| V6 Cryptography | no | No cryptographic operations in this phase |
| V10 Malicious Code | yes | Cloning arbitrary repos executes no code; AST parsing is read-only |

### Known Threat Patterns for Ingestion Stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| SSRF via GitHub URL (redirect to internal) | Spoofing/Elevation | Strict `^https://github\.com/[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$` regex; no wildcard |
| Path traversal in repo content | Tampering | Clone to `/tmp/{uuid}/`; never expose repo path to user; delete after use |
| Denial of service via huge repo | DoS | Add file count limit (e.g., max 10,000 files) and total file size limit before parsing |
| Cypher injection | Tampering | Parameterized queries only — no string concatenation (enforced by CLAUDE.md) |
| Job enumeration via sequential IDs | Information Disclosure | Use UUID v4 for job_id; do not expose job IDs of other users |
| Malicious git repo (symlinks, submodules) | Tampering | Set `GIT_TERMINAL_PROMPT=0`; disable submodules during clone (`--no-recurse-submodules`) |

**Security-blocking items:**
- GitHub URL validation regex must be implemented before any git clone. This is a hard blocker.
- job_id must be UUID v4 to prevent enumeration.

---

## Sources

### Primary (MEDIUM confidence — context7/official docs)
- [arq-docs.helpmanual.io](https://arq-docs.helpmanual.io/) — WorkerSettings, job function, statuses
- [tree-sitter.github.io/py-tree-sitter](https://tree-sitter.github.io/py-tree-sitter/) — Language capsule API, QueryCursor
- [github.com/tree-sitter/py-tree-sitter](https://github.com/tree-sitter/py-tree-sitter) — README: Language(module.language()), captures dict
- [neo4j.com/docs/api/python-driver/current/async_api.html](https://neo4j.com/docs/api/python-driver/current/async_api.html) — AsyncGraphDatabase, execute_write
- [neo4j.com/docs/python-manual/current/performance/](https://neo4j.com/docs/python-manual/current/performance/) — UNWIND batch pattern, batch size
- [fastapi.tiangolo.com/tutorial/server-sent-events/](https://fastapi.tiangolo.com/tutorial/server-sent-events/) — EventSourceResponse, ServerSentEvent, keep-alive
- [github.com/pgvector/pgvector-python README](https://github.com/pgvector/pgvector-python/blob/master/README.md) — VECTOR(1024), HNSW index, register_vector_async
- [github.com/voyage-ai/voyageai-python client_async.py](https://github.com/voyage-ai/voyageai-python/blob/main/voyageai/client_async.py) — AsyncClient.embed() signature
- [neo4j.com/docs/python-manual/current/upgrade/](https://neo4j.com/docs/python-manual/current/upgrade/) — 6.x breaking changes

### Secondary (LOW confidence — web search)
- [github.com/Technologicat/pyan](https://github.com/Technologicat/pyan) — two-pass FQN resolution approach reference
- [arxiv.org/pdf/2103.00587](https://arxiv.org/pdf/2103.00587) — PyCG academic paper on Python call graph generation
- [docs.voyageai.com/docs/embeddings](https://docs.voyageai.com/docs/embeddings) — voyage-code-3 model specs, output_dimension options

---

## Metadata

**Confidence breakdown:**
- Standard stack: MEDIUM — packages confirmed on PyPI; APIs verified against official docs; neo4j 6.x change documented
- Architecture: MEDIUM — pattern matches official ARQ/FastAPI/Neo4j documentation; FQN algorithm is ASSUMED
- Pitfalls: MEDIUM — tree-sitter API breaks confirmed from official changelog; other pitfalls from project CLAUDE.md
- FQN resolution algorithm: LOW — designed from first principles; no authoritative reference implementation used

**Research date:** 2026-07-20
**Valid until:** 2026-08-20 (stable libraries — 30-day window)
