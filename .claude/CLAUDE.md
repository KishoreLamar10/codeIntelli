<!-- GSD:project-start source:PROJECT.md -->

## Project

**Codebase Intelligence Platform**

A production-grade portfolio project that ingests GitHub repositories, models their structure as a Neo4j property graph, and exposes that intelligence through a React/TypeScript frontend with D3.js graph visualization, a LangGraph multi-agent PR review pipeline, and semantic code search powered by pgvector. Every number shown is real — no mocked responses, no placeholder text, no fake metrics anywhere.

**Core Value:** Real codebase intelligence: the graph IS the codebase, every agent operates on real diffs, every metric is computed from actual data.

### Constraints

- **No placeholders**: Empty states must show real empty state UI with icon + headline + CTA — never blank space or fake data
- **Real data only**: Every number in the UI comes from a real computation or real API response
- **AST parsing only**: Python/JS/TS/Java parsing uses proper AST libs — no regex shortcuts
- **Neo4j queries**: All Cypher queries parameterized — no string concatenation
- **Auth**: JWT token stored in memory, not localStorage — refreshes via /api/auth/me on page load
- **Testing**: Minimum 50 Pytest tests, no mocks on core logic
- **Build order**: Docker Compose → Ingestion → Graph API → Auth → D3 Visualizer → LangGraph Agents → Semantic Search → Tests → README

<!-- GSD:project-end -->

<!-- GSD:stack-start source:research/STACK.md -->

## Technology Stack

## Recommended Stack

### Backend — Core Framework

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Python | 3.12 | Runtime | LTS, full asyncio support, tree-sitter wheels available for 3.12 |
| FastAPI | >=0.136.1 | HTTP framework | Native async, Pydantic v2, built-in SSE at 0.135+, OpenAPI autodocs |
| uvicorn[standard] | >=0.30 | ASGI server | uvloop + httptools for 2-3x faster event loop vs pure-Python asyncio |
| Pydantic | v2 (auto via FastAPI) | Validation + serialization | v2 is 5-17x faster than v1; FastAPI 0.115+ requires v2 |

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

#### Neo4j

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| neo4j (Python driver) | >=5.28 | Graph DB driver | Native async API via `AsyncGraphDatabase`; 5.28 is current stable |
| Neo4j Community | 5.x (Docker) | Graph database | Free tier, no license; AST relationships map naturally to property graph |

### Backend — Cache + Queue

#### Redis

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| redis[hiredis] | >=5.0 | Cache + pub/sub | `redis.asyncio` namespace replaces the deprecated `aioredis` package |
| hiredis | auto via extras | Protocol parser | 10x faster response parsing than Python implementation; install via `redis[hiredis]` |

# In FastAPI lifespan:

# Pub/sub for job progress — one PubSub object per consumer task:

#### Background jobs — DEVIATION from ARQ

> **2026-08-05 decision**: dropped ARQ in favor of running ingestion as an
> in-process asyncio background task inside the FastAPI backend
> (`app/services/background_tasks.py`) — no separate worker process or
> Compose/Railway service. Reason: eliminates the one dependency that made
> genuinely free hosting (e.g. Render's free tier, which has no free
> background-worker plan) impossible; Redis is still used for ingestion
> progress pub/sub, rate limits/quotas, sessions, and lockout, just not as a
> job queue. Trade-off accepted: an in-flight ingestion is lost if the
> process restarts mid-job (no persistence/retry across restarts, unlike
> ARQ) — acceptable at portfolio scope, revisit if this ever needs to survive
> deploys mid-ingestion.

<details>
<summary>Original plan (superseded, kept for history)</summary>

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| arq | >=0.28.0 | Ingestion job queue | Async-native; Redis-backed; job status + retries; no Celery complexity |

</details>

# app/workers/ingestion.py

### Backend — AI / Agents

#### LangGraph (Multi-Agent Orchestration)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| langgraph | >=1.2.6 | Agent orchestration | Native async, parallel agent spawning, SSE streaming, retry/timeout |
| langgraph-checkpoint | >=3.0 | State persistence | Required dependency; tracks agent state across steps |
| langgraph-prebuilt | >=1.0 | Prebuilt agent nodes | Required dependency; `create_react_agent` and tool-calling patterns |

# Three parallel agents → Synthesis agent

# Run three agents in parallel, then synthesize

#### Gemini API (LLM) — DEVIATION from original Claude-based plan

> **2026-08-04 decision**: PR review agents (Phase 5) use Google Gemini instead of
> Claude. Reason: user chose Gemini's free tier to avoid Claude API spend on this
> portfolio project. LangGraph is provider-agnostic so this is a contained swap —
> only the agent LLM calls are affected. voyage-code-3 embeddings (Phase 2/6) are
> unrelated and unchanged (Claude has no embeddings API regardless).

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| langchain-google-genai | latest | Gemini LLM client | `ChatGoogleGenerativeAI` for async LLM calls via LangChain's provider-agnostic interface, used inside LangGraph agent nodes |
| google-genai | latest | Gemini SDK | Underlying client `langchain-google-genai` wraps |

<details>
<summary>Original plan (superseded, kept for history)</summary>

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| anthropic | >=0.40 | Claude API client | `AsyncAnthropic` for async LLM calls; streaming support |

</details>

#### Voyage AI (Embeddings)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| voyageai | latest | Code embeddings | Anthropic's official partner for embeddings; voyage-code-3 SOTA for code |

### Backend — AST Parsing

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| tree-sitter | >=0.25 | AST parsing core | Unified API for all 4 languages; incremental parsing; pre-compiled wheels |
| tree-sitter-python | >=0.23 | Python grammar | PyPI package, no C compilation needed |
| tree-sitter-javascript | >=0.23 | JavaScript grammar | Covers JSX too |
| tree-sitter-typescript | >=0.23 | TypeScript grammar | Separate `.tsx` support via `tsx` language variant |
| tree-sitter-java | >=0.23 | Java grammar | Full Java 17+ syntax support |

# Define a query for function definitions

# Execute via QueryCursor (not Query.captures() directly)

### Backend — Auth

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| PyJWT | >=2.8.0 | JWT encode/decode | Active maintenance; simpler API than python-jose; FastAPI's official recommendation as of 2024 |
| passlib[bcrypt] | >=1.7.4 | Password hashing | bcrypt is the standard; passlib adds convenience wrappers |
| python-multipart | latest | Form data parsing | Required by FastAPI for OAuth2 password flow form body |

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

### Infrastructure

#### Docker Compose Services

| Service | Image | Port(s) | Notes |
|---------|-------|---------|-------|
| neo4j | neo4j:5-community | 7474, 7687 | Community edition; APOC plugin for advanced queries |
| postgres | pgvector/pgvector:pg16 | 5432 | Pre-built image with pgvector extension; no custom Dockerfile needed |
| redis | redis:7-alpine | 6379 | Alpine = minimal footprint; persistent volume for crash recovery |
| backend | python:3.12-slim | 8000 | FastAPI + uvicorn; ingestion runs in-process (see Background jobs deviation above) — no separate worker service |
| frontend | node:20-alpine (dev) | 5173 | Vite dev server; nginx in production |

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

## Installation

### Backend (requirements.txt)

# Framework

# Database

# Neo4j

# Redis + Job Queue

# AI / Agents

# AST Parsing

# Auth

# Config

# Testing

### Frontend (package.json dependencies)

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

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:

- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
