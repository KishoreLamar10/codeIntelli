# Technology Stack: Codebase Intelligence Platform

**Project:** CodeIntelli
**Researched:** 2026-06-29
**Confidence:** MEDIUM (web sources cross-checked; no HIGH-tier curated docs available in this session)

---

## Recommended Stack

### Backend — Core Framework

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Python | 3.12 | Runtime | LTS, full asyncio support, tree-sitter wheels available for 3.12 |
| FastAPI | >=0.136.1 | HTTP framework | Native async, Pydantic v2, built-in SSE at 0.135+, OpenAPI autodocs |
| uvicorn[standard] | >=0.30 | ASGI server | uvloop + httptools for 2-3x faster event loop vs pure-Python asyncio |
| Pydantic | v2 (auto via FastAPI) | Validation + serialization | v2 is 5-17x faster than v1; FastAPI 0.115+ requires v2 |

FastAPI 0.135+ ships `fastapi.responses.EventSourceResponse` natively — no need for the `sse-starlette` package for new projects. Use the built-in SSE implementation which serializes through Rust-backed Pydantic for higher throughput.

**What NOT to use:** Flask, Django. Flask lacks native async; Django adds ORM collision with SQLAlchemy.

---

### Backend — Database Layer

#### PostgreSQL + SQLAlchemy 2.0 + asyncpg

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| PostgreSQL | 16 | Relational store | LTS, pgvector requires PG 12+, PG16 is the production-stable target |
| pgvector (extension) | 0.7+ | Vector similarity search | Avoids a third service; PG already in stack for metadata/users/jobs |
| pgvector (Python) | >=0.3.6 | SQLAlchemy Vector column | Updated Dec 2025; `Vector(1024)` column type; HNSW index support |
| SQLAlchemy | 2.0 | ORM + query builder | Async-native `create_async_engine`, type annotations, no legacy Session footguns |
| asyncpg | >=0.29 | Async PG driver | Fastest Python PostgreSQL driver; required by SQLAlchemy asyncio backend |
| alembic | >=1.13 | Schema migrations | Standard for SQLAlchemy; supports async engines via `run_sync` bridge |

**Connection string pattern:**
```
postgresql+asyncpg://user:pass@postgres:5432/codeintelli
```

**Session factory pattern (SQLAlchemy 2.0 standard):**
```python
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

engine = create_async_engine(
    DATABASE_URL,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    pool_recycle=3600,
)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session
```

**pgvector async setup (required — do this in engine event):**
```python
from pgvector.sqlalchemy import Vector
from pgvector.asyncpg import register_vector

@event.listens_for(engine.sync_engine, "connect")
def connect(dbapi_connection, connection_record):
    dbapi_connection.run_sync(register_vector)
```

**Vector column definition:**
```python
class CodeEmbedding(Base):
    __tablename__ = "code_embeddings"
    id: Mapped[int] = mapped_column(primary_key=True)
    embedding: Mapped[list] = mapped_column(Vector(1024))  # voyage-code-3 default dim
```

**Alembic migration for pgvector extension (must run before first migration):**
```python
def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
```

---

#### Neo4j

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| neo4j (Python driver) | >=5.28 | Graph DB driver | Native async API via `AsyncGraphDatabase`; 5.28 is current stable |
| Neo4j Community | 5.x (Docker) | Graph database | Free tier, no license; AST relationships map naturally to property graph |

**Driver pattern (async-native):**
```python
from neo4j import AsyncGraphDatabase

driver = AsyncGraphDatabase.driver(
    NEO4J_URI,
    auth=(NEO4J_USER, NEO4J_PASSWORD),
    max_connection_pool_size=50,
)

async def query_graph(cypher: str, params: dict):
    async with driver.session(database="neo4j") as session:
        result = await session.execute_read(
            lambda tx: tx.run(cypher, params)
        )
        return [record async for record in result]
```

**Critical rule:** `AsyncSession` is NOT concurrency-safe. Create a new session per request/operation — never share across async tasks. The driver's connection pool handles the actual connections.

**What NOT to use:** neomodel (the Django ORM-style wrapper for Neo4j). It adds a synchronous layer and hides Cypher, making complex graph traversals harder to write efficiently.

---

### Backend — Cache + Queue

#### Redis

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| redis[hiredis] | >=5.0 | Cache + pub/sub | `redis.asyncio` namespace replaces the deprecated `aioredis` package |
| hiredis | auto via extras | Protocol parser | 10x faster response parsing than Python implementation; install via `redis[hiredis]` |

**What NOT to use:** `aioredis` as a standalone package. It is officially deprecated and merged into `redis-py` as `redis.asyncio`. Any tutorial referencing `import aioredis` is outdated.

**Async client pattern:**
```python
import redis.asyncio as aioredis

# In FastAPI lifespan:
redis_client = aioredis.Redis.from_url(
    REDIS_URL,
    decode_responses=True,
    max_connections=20,
)

# Pub/sub for job progress — one PubSub object per consumer task:
async def listen_job_progress(job_id: str):
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(f"job:{job_id}:progress")
    async for message in pubsub.listen():
        if message["type"] == "message":
            yield message["data"]
```

**Important:** Never share a single `PubSub` object across concurrent async tasks. Create one per SSE consumer connection.

**Pub/Sub vs Redis Streams for job progress:** Use Pub/Sub (not Streams). Pub/Sub is fire-and-forget with no persistence — correct here because the SSE consumer is live during ingestion. Streams add delivery guarantees you don't need for real-time progress display.

#### ARQ (Background Job Queue)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| arq | >=0.28.0 | Ingestion job queue | Async-native; Redis-backed; job status + retries; no Celery complexity |

**Status:** ARQ is in maintenance-only mode as of 2025. No new features, but bug fixes continue. For this portfolio project, it is the correct choice because: (1) async-native so no sync/async bridge, (2) Redis is already in the stack, (3) supports job status queries and retries, (4) minimal configuration.

**What NOT to use:** Celery. Celery was designed for synchronous Python. Using Celery with an async FastAPI stack requires a sync/async bridge (`asyncio.run()` inside tasks), complicates the Docker setup with broker + result backend configuration, and provides zero benefit over ARQ when your broker is already Redis.

**What NOT to use for long-lived jobs:** FastAPI `BackgroundTasks`. It runs in the same process as the API server, has no persistence (job lost on crash), no status tracking, and no retries. Use it only for sub-second fire-and-forget tasks (e.g., writing an audit log after a response).

**ARQ worker pattern:**
```python
# app/workers/ingestion.py
async def ingest_repository(ctx: dict, repo_url: str, job_id: str):
    redis = ctx["redis"]
    # Publish progress
    await redis.publish(f"job:{job_id}:progress", json.dumps({"step": "cloning", "pct": 5}))
    # ... actual ingestion logic ...

class WorkerSettings:
    functions = [ingest_repository]
    redis_settings = RedisSettings.from_dsn(REDIS_URL)
    max_jobs = 4
    job_timeout = 600  # 10 min max per repo
```

---

### Backend — AI / Agents

#### LangGraph (Multi-Agent Orchestration)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| langgraph | >=1.2.6 | Agent orchestration | Native async, parallel agent spawning, SSE streaming, retry/timeout |
| langgraph-checkpoint | >=3.0 | State persistence | Required dependency; tracks agent state across steps |
| langgraph-prebuilt | >=1.0 | Prebuilt agent nodes | Required dependency; `create_react_agent` and tool-calling patterns |

**Version note:** LangGraph is at 1.2.6 as of June 2026. Do NOT reference 0.2.x tutorials — the API changed significantly at 1.0. Pin to `>=1.0,<2.0` in requirements.

**Streaming pattern for SSE (FastAPI endpoint):**
```python
from langgraph.graph import StateGraph
from fastapi.responses import StreamingResponse

@router.post("/review/{pr_id}/stream")
async def stream_pr_review(pr_id: str):
    async def generate():
        async for event in graph.astream_events(
            input={"pr_id": pr_id},
            version="v2",
        ):
            if event["event"] == "on_chat_model_stream":
                chunk = event["data"]["chunk"].content
                yield f"data: {json.dumps({'type': 'token', 'content': chunk})}\n\n"
            elif event["event"] == "on_chain_end":
                yield f"data: {json.dumps({'type': 'agent_complete', 'node': event['name']})}\n\n"
    
    return StreamingResponse(generate(), media_type="text/event-stream")
```

**Multi-agent PR review architecture:**
```python
# Three parallel agents → Synthesis agent
workflow = StateGraph(PRReviewState)
workflow.add_node("security_agent", security_review)
workflow.add_node("dependency_agent", dependency_impact)
workflow.add_node("quality_agent", code_quality)
workflow.add_node("synthesis_agent", synthesize_findings)

# Run three agents in parallel, then synthesize
workflow.add_edge(START, "security_agent")
workflow.add_edge(START, "dependency_agent")
workflow.add_edge(START, "quality_agent")
workflow.add_edge("security_agent", "synthesis_agent")
workflow.add_edge("dependency_agent", "synthesis_agent")
workflow.add_edge("quality_agent", "synthesis_agent")
```

#### Claude API (LLM)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| anthropic | >=0.40 | Claude API client | `AsyncAnthropic` for async LLM calls; streaming support |

**Model:** `claude-sonnet-4-6` as specified in project requirements.

**Async client pattern:**
```python
from anthropic import AsyncAnthropic

client = AsyncAnthropic(api_key=ANTHROPIC_API_KEY)

async def call_claude(prompt: str) -> str:
    response = await client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text
```

**CRITICAL — No Embeddings in Claude API:** Anthropic does not offer a text embeddings endpoint. Claude is text generation only. The project requirement to use Claude for embeddings cannot be satisfied with the Anthropic API. Use Voyage AI instead (Anthropic's official recommended embeddings partner).

#### Voyage AI (Embeddings)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| voyageai | latest | Code embeddings | Anthropic's official partner for embeddings; voyage-code-3 SOTA for code |

**Model:** `voyage-code-3` — released December 2024, specifically optimized for code retrieval. Outperforms OpenAI text-embedding-3-large by 13.8% on 32 code retrieval benchmarks. Supports 32K context length (vs OpenAI's 8K). Choose dimension 1024 as the balance between quality and storage.

```python
import voyageai

vo = voyageai.AsyncClient(api_key=VOYAGE_API_KEY)

async def embed_code(code_snippets: list[str]) -> list[list[float]]:
    result = await vo.embed(
        code_snippets,
        model="voyage-code-3",
        input_type="document",
        output_dimension=1024,
    )
    return result.embeddings
```

---

### Backend — AST Parsing

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| tree-sitter | >=0.25 | AST parsing core | Unified API for all 4 languages; incremental parsing; pre-compiled wheels |
| tree-sitter-python | >=0.23 | Python grammar | PyPI package, no C compilation needed |
| tree-sitter-javascript | >=0.23 | JavaScript grammar | Covers JSX too |
| tree-sitter-typescript | >=0.23 | TypeScript grammar | Separate `.tsx` support via `tsx` language variant |
| tree-sitter-java | >=0.23 | Java grammar | Full Java 17+ syntax support |

**What NOT to use:** Python's built-in `ast` module for Python-only parsing (it only handles Python, not the other three languages). Do not use `jedi` — it's a completion engine, not an AST tool. Do not use regex to parse code structure.

**CRITICAL API BREAK at 0.23:** The tree-sitter Python API changed significantly. Old tutorials using `Language.build_library()` will not work with >=0.23. The correct modern pattern:

```python
import tree_sitter_python as tspython
import tree_sitter_javascript as tsjs
import tree_sitter_java as tsjava
import tree_sitter_typescript as tsts
from tree_sitter import Language, Parser

PY_LANGUAGE = Language(tspython.language())
JS_LANGUAGE = Language(tsjs.language())
TS_LANGUAGE = Language(tsts.language_typescript())  # note: .language_typescript()
TSX_LANGUAGE = Language(tsts.language_tsx())
JAVA_LANGUAGE = Language(tsjava.language())

def parse_file(source: bytes, language: Language) -> Node:
    parser = Parser(language)
    tree = parser.parse(source)
    return tree.root_node
```

**QueryCursor for pattern matching (new in 0.23):**
```python
from tree_sitter import Language, Parser, Query

# Define a query for function definitions
query = PY_LANGUAGE.query("""
(function_definition
  name: (identifier) @func.name
  parameters: (parameters) @func.params
  body: (block) @func.body)
""")

# Execute via QueryCursor (not Query.captures() directly)
cursor = query.matches(root_node)  # or query.captures()
```

---

### Backend — Auth

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| PyJWT | >=2.8.0 | JWT encode/decode | Active maintenance; simpler API than python-jose; FastAPI's official recommendation as of 2024 |
| passlib[bcrypt] | >=1.7.4 | Password hashing | bcrypt is the standard; passlib adds convenience wrappers |
| python-multipart | latest | Form data parsing | Required by FastAPI for OAuth2 password flow form body |

**What NOT to use:** `python-jose`. It was abandoned with the last release ~3 years ago (as of 2025). The FastAPI documentation has moved to PyJWT.

**bcrypt on Python 3.12 note:** passlib has known deprecation warnings on Python 3.12 due to its use of `crypt` module. The warnings are harmless for bcrypt specifically (it uses the bcrypt C library, not `crypt`). If warnings are annoying, install `bcrypt>=4.0` directly and call `bcrypt.hashpw()` and `bcrypt.checkpw()`.

**JWT in-memory storage (per project requirement):** Token is stored in React's application memory (component state / Zustand store), NOT in `localStorage`. On page load, call `GET /api/auth/me` with the stored token to re-validate. This is the httpOnly cookie alternative for SPAs that want no persistent storage.

---

### Frontend

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| React | 18.x | UI framework | Project mandate; concurrent mode for smoother streaming UI |
| TypeScript | 5.x | Type safety | Project mandate; critical for D3 + complex state types |
| Vite | 5.x | Build tool + dev server | Fastest HMR; native ESM; replaces CRA |
| Tailwind CSS | v3.4 | Utility styling | Project mandate; v4 still has ecosystem gaps in June 2026, stay on v3.4 |
| D3.js | v7 | Force-directed graph | Project mandate; raw d3-force, not react-force-graph wrapper |
| Framer Motion | v11 | Animations | Project mandate; performant layout animations for node transitions |
| Tanstack Query | v5 | Server state + caching | Handles loading/error states, refetching, invalidation on mutations |
| React Router | v6 | Client-side routing | SPA routing; v7 is app-router focused (Remix) — v6 is simpler for this SPA |

**D3.js — raw vs wrapper:** Use raw `d3` (specifically `d3-force`, `d3-selection`, `d3-zoom`) instead of `react-force-graph`. The project requires: node sizing by degree (custom), color by type (custom), click panel, search filter overlay, hotspot toggle. `react-force-graph` renders to canvas and its imperative API makes these DOM interactions harder. Raw D3 in SVG gives full control.

**React + D3 integration pattern (do not fight D3 with React rendering):**
```typescript
// D3 owns the SVG DOM; React owns the container ref
const svgRef = useRef<SVGSVGElement>(null);

useEffect(() => {
  if (!svgRef.current || !graphData) return;
  const svg = d3.select(svgRef.current);
  
  const simulation = d3.forceSimulation(nodes)
    .force("link", d3.forceLink(links).id((d: any) => d.id))
    .force("charge", d3.forceManyBody().strength(-300))
    .force("center", d3.forceCenter(width / 2, height / 2));
  
  // D3 handles tick updates; React does NOT re-render on tick
  simulation.on("tick", () => {
    node.attr("cx", (d: any) => d.x).attr("cy", (d: any) => d.y);
    link.attr("x1", ...).attr("x2", ...);
  });
  
  return () => simulation.stop();
}, [graphData]);

return <svg ref={svgRef} width={width} height={height} />;
```

**What NOT to use:** `react-force-graph` for this specific set of requirements (canvas-rendered, limited DOM access). It's excellent for simpler graph visualizations but the click panel + search filter + hotspot toggle all need DOM-level control.

**Tailwind v4 note:** v4 released in 2025 but ecosystem compatibility (shadcn/ui, popular component libraries) still lags as of June 2026. Stick with v3.4 unless the project explicitly uses v4-compatible component libraries.

---

### Infrastructure

#### Docker Compose Services

| Service | Image | Port(s) | Notes |
|---------|-------|---------|-------|
| neo4j | neo4j:5-community | 7474, 7687 | Community edition; APOC plugin for advanced queries |
| postgres | pgvector/pgvector:pg16 | 5432 | Pre-built image with pgvector extension; no custom Dockerfile needed |
| redis | redis:7-alpine | 6379 | Alpine = minimal footprint; persistent volume for crash recovery |
| backend | python:3.12-slim | 8000 | FastAPI + uvicorn; ARQ worker as separate Compose service |
| worker | (same image as backend) | — | ARQ ingestion worker; separate process, shares codebase |
| frontend | node:20-alpine (dev) | 5173 | Vite dev server; nginx in production |

**docker-compose.yml skeleton:**
```yaml
version: "3.9"
services:
  neo4j:
    image: neo4j:5-community
    ports: ["7474:7474", "7687:7687"]
    environment:
      NEO4J_AUTH: neo4j/password
      NEO4J_server_memory_heap_initial__size: 512m
      NEO4J_server_memory_heap_max__size: 1G
      NEO4J_server_memory_pagecache__size: 512m
      NEO4J_PLUGINS: '["apoc"]'
    volumes:
      - neo4j_data:/data
      - neo4j_logs:/logs
    healthcheck:
      test: ["CMD", "cypher-shell", "-u", "neo4j", "-p", "password", "RETURN 1"]
      interval: 10s
      timeout: 5s
      retries: 10

  postgres:
    image: pgvector/pgvector:pg16
    ports: ["5432:5432"]
    environment:
      POSTGRES_USER: codeintelli
      POSTGRES_PASSWORD: password
      POSTGRES_DB: codeintelli
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U codeintelli"]
      interval: 5s
      retries: 10

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      retries: 5

  backend:
    build: ./backend
    ports: ["8000:8000"]
    depends_on:
      neo4j: { condition: service_healthy }
      postgres: { condition: service_healthy }
      redis: { condition: service_healthy }
    environment:
      DATABASE_URL: postgresql+asyncpg://codeintelli:password@postgres:5432/codeintelli
      NEO4J_URI: bolt://neo4j:7687
      REDIS_URL: redis://redis:6379
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

  worker:
    build: ./backend
    depends_on:
      redis: { condition: service_healthy }
    environment:
      REDIS_URL: redis://redis:6379
    command: arq app.workers.ingestion.WorkerSettings

volumes:
  neo4j_data:
  postgres_data:
  redis_data:
```

**Critical Neo4j memory note:** Neo4j 5 Community in Docker defaults to heap settings that cause OOM on low-memory machines. Always set `NEO4J_server_memory_heap_max__size` explicitly. 1G heap + 512m page cache is safe for a development machine with 8GB RAM.

**pgvector image note:** Use `pgvector/pgvector:pg16` (official image from the pgvector project). This eliminates the need for a custom Dockerfile that manually installs the extension. The vector extension is pre-installed and just needs `CREATE EXTENSION IF NOT EXISTS vector` to be enabled per database.

---

## Alternatives Considered

| Category | Recommended | Alternative | Why Not |
|----------|-------------|-------------|---------|
| Job queue | ARQ | Celery | Celery is synchronous-first; requires sync/async bridge; heavier setup |
| Job queue | ARQ | FastAPI BackgroundTasks | No persistence, no retries, no cross-restart survival |
| Embeddings | voyageai (voyage-code-3) | openai text-embedding-3-large | Claude has no embeddings API; Voyage AI is Anthropic's recommended partner |
| Embeddings | voyageai (voyage-code-3) | sentence-transformers local | Voyage code-3 outperforms on code retrieval; no GPU required |
| Redis client | redis[hiredis] (redis.asyncio) | aioredis | aioredis is deprecated; merged into redis-py >=4.2 |
| JWT library | PyJWT >=2.8 | python-jose | python-jose abandoned ~2022; FastAPI docs moved to PyJWT in 2024 |
| Graph viz | raw d3-force | react-force-graph | Canvas rendering limits DOM access needed for click panels + filters |
| Graph viz | raw d3-force | cytoscape.js | D3 is more expressive for custom force layouts; project mandates D3 |
| AST parsing | tree-sitter | Python ast module | ast module is Python-only; tree-sitter handles all 4 required languages |
| SSE | FastAPI built-in (0.135+) | sse-starlette | Built-in is preferred for new projects; native Pydantic v2 serialization |
| Neo4j ORM | raw driver + Cypher | neomodel | neomodel is synchronous; hides Cypher; makes complex traversals harder |
| Tailwind | v3.4 | v4 | v4 ecosystem compatibility still maturing as of June 2026 |

---

## Installation

### Backend (requirements.txt)

```
# Framework
fastapi>=0.136.1
uvicorn[standard]>=0.30.0
python-multipart>=0.0.9

# Database
sqlalchemy[asyncio]>=2.0.0
asyncpg>=0.29.0
alembic>=1.13.0
pgvector>=0.3.6

# Neo4j
neo4j>=5.28.0

# Redis + Job Queue
redis[hiredis]>=5.0.0
arq>=0.28.0

# AI / Agents
langgraph>=1.2.6
langgraph-checkpoint>=3.0.0
langgraph-prebuilt>=1.0.0
anthropic>=0.40.0
voyageai>=0.3.0

# AST Parsing
tree-sitter>=0.25.0
tree-sitter-python>=0.23.0
tree-sitter-javascript>=0.23.0
tree-sitter-typescript>=0.23.0
tree-sitter-java>=0.23.0

# Auth
PyJWT>=2.8.0
passlib[bcrypt]>=1.7.4

# Config
pydantic-settings>=2.0.0
python-dotenv>=1.0.0

# Testing
pytest>=8.0.0
pytest-asyncio>=0.24.0
httpx>=0.27.0
fakeredis>=2.20.0
```

### Frontend (package.json dependencies)

```json
{
  "dependencies": {
    "react": "^18.3.0",
    "react-dom": "^18.3.0",
    "react-router-dom": "^6.26.0",
    "@tanstack/react-query": "^5.40.0",
    "d3": "^7.9.0",
    "framer-motion": "^11.0.0"
  },
  "devDependencies": {
    "typescript": "^5.5.0",
    "vite": "^5.3.0",
    "@vitejs/plugin-react": "^4.3.0",
    "tailwindcss": "^3.4.0",
    "autoprefixer": "^10.4.0",
    "postcss": "^8.4.0",
    "@types/react": "^18.3.0",
    "@types/react-dom": "^18.3.0",
    "@types/d3": "^7.4.0"
  }
}
```

---

## Compatibility Flags

| Risk | Severity | Detail |
|------|----------|--------|
| tree-sitter API break at 0.23 | HIGH | `Language.build_library()` removed; all pre-0.23 tutorials are wrong. Use `Language(module.language())` pattern only |
| LangGraph 0.2 vs 1.x | HIGH | Architecture changed significantly. Ignore any tutorial referencing `from langgraph.prebuilt import chat_agent_executor` (0.2 API) |
| Claude has no embeddings API | HIGH | voyage-code-3 is required for embedding. Update any code/docs that reference "Claude embeddings" |
| ARQ maintenance-only | MEDIUM | No new features since 2024. Works fine for portfolio scope; if abandoned, migration path is to `rq` (RQ) or Celery |
| passlib Python 3.12 warnings | LOW | Deprecation warnings from `crypt` module usage; bcrypt hashing still works correctly |
| Neo4j OOM in Docker | MEDIUM | Must set heap + pagecache env vars; default settings cause OOM on low-memory machines |
| pgvector extension init | MEDIUM | `CREATE EXTENSION IF NOT EXISTS vector` must run before first Alembic migration; add to initial migration |
| Tailwind v4 ecosystem gaps | LOW | shadcn/ui and most Tailwind plugins are v3-compatible; v4 migration is a future task |

---

## Sources

- [FastAPI release notes](https://fastapi.tiangolo.com/release-notes/) — FastAPI 0.135+ built-in SSE
- [FastAPI JWT discussion #11345](https://github.com/fastapi/fastapi/discussions/11345) — PyJWT recommendation replacing python-jose
- [py-tree-sitter releases](https://github.com/tree-sitter/py-tree-sitter/releases) — API changes at 0.23
- [py-tree-sitter docs 0.25.2](https://tree-sitter.github.io/py-tree-sitter/) — QueryCursor, Language capsule API
- [Neo4j async API docs](https://neo4j.com/docs/api/python-driver/current/async_api.html) — AsyncGraphDatabase, AsyncSession
- [pgvector-python SQLAlchemy integration](https://deepwiki.com/pgvector/pgvector-python/3.1-sqlalchemy-integration) — Vector column, register_vector_async
- [redis.asyncio docs](https://redis.readthedocs.io/en/stable/examples/asyncio_examples.html) — aioredis deprecation, asyncio namespace
- [ARQ docs](https://arq-docs.helpmanual.io/) — WorkerSettings, job queue patterns
- [LangGraph streaming guide](https://www.abstractalgorithms.dev/langgraph-streaming-agent-responses) — astream_events v2, stream_mode
- [LangGraph PyPI](https://pypi.org/project/langgraph/) — version 1.2.6
- [Voyage AI voyage-code-3](https://blog.voyageai.com/2024/12/04/voyage-code-3/) — code embedding model specs
- [Anthropic embeddings docs](https://docs.anthropic.com/en/docs/build-with-claude/embeddings) — confirms Anthropic has no embeddings API, recommends Voyage AI
- [Neo4j Docker Compose docs](https://neo4j.com/docs/operations-manual/current/docker/docker-compose-standalone/) — memory settings, environment variables
- [FastAPI + ARQ patterns](https://davidmuraya.com/blog/fastapi-background-tasks-arq-vs-built-in/) — background task decision guide
