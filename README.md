# CodeIntelli — Codebase Intelligence Platform

Ingests a real GitHub repository, parses it with tree-sitter into a Neo4j
property graph, generates voyage-code-3 embeddings for semantic search, and
exposes all of it through a React/D3 frontend — plus a LangGraph multi-agent
pipeline that reviews real GitHub pull requests using the graph and an LLM.

**Every number on screen comes from a real computation.** No mocked
responses, no placeholder text, no fake metrics. If a repo isn't ingested,
you see a real empty state, not a fabricated one.

## Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                         React + TypeScript (Vite)                    │
│  Dashboard · D3 force-directed Graph · PR Review · CMD+K Search       │
│  JWT access token kept in memory only — refreshed via httpOnly cookie │
└───────────────────────────────┬────────────────────────────────────┘
                                 │ HTTPS + Bearer JWT
                                 ▼
┌──────────────────────────────────────────────────────────────────────┐
│                        FastAPI backend (Python)                      │
│  /api/auth   /api/ingest   /api/graph   /api/search  /api/pr-review   │
│  Ingestion runs as an in-process asyncio background task — no        │
│  separate worker process                                             │
└───┬──────────────┬──────────────┬──────────────┬─────────────────────┘
    │              │              │              │
    ▼              ▼              ▼              ▼
┌────────┐   ┌───────────┐  ┌──────────┐  ┌─────────────┐
│Postgres│   │   Neo4j   │  │  Redis   │  │  LangGraph  │
│+pgvector│  │  property │  │ pub/sub +│  │  PR review  │
│ users, │   │  graph    │  │ sessions │  │  pipeline   │
│ jobs,  │   │ File/Class│  │ /rate    │  │ Security +  │
│embeddings│ │ /Function │  │ limits/  │  │ DepImpact + │
└───┬────┘   │ /Import   │  │ quotas   │  │ CodeQuality │
    │        └───────────┘  └──────────┘  │  agents     │
    ▼                                     └──────┬──────┘
┌────────────────────┐                           │
│ tree-sitter AST     │                           ▼
│ parser (4 languages)│      External APIs: GitHub REST · Voyage AI
└────────────────────┘             (voyage-code-3) · Google Gemini
```

**Ingestion flow**: `POST /api/ingest` starts an in-process background task
→ clone → tree-sitter parse (Python/JS/TS/Java) → two-pass FQN resolution →
Neo4j graph write → Voyage embeddings → pgvector — with live progress over
SSE the whole way (Redis pub/sub bridges the background task to whichever
request is subscribed, even across multiple backend processes).

**PR review flow**: `POST /api/pr-review` fetches a real GitHub PR diff, fans
three agents out in parallel via LangGraph `Send` (Security + Code Quality
call Gemini; Dependency Impact runs real Cypher against the ingested graph —
no LLM needed to answer "who calls this"), then a deterministic
severity-weighted synthesis agent computes the risk score. Streamed live over
SSE (`fetch` + `ReadableStream`, since POST bodies and Authorization headers
aren't possible with `EventSource`).

**Search flow**: `POST /api/search` embeds the query with voyage-code-3,
pulls the nearest candidates from pgvector's HNSW index, re-ranks them
against Neo4j graph degree via Reciprocal Rank Fusion, and applies a
similarity floor so an unrelated query returns a real empty state instead of
"closest of a bad bunch" noise.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18 + TypeScript + Vite + Tailwind + D3.js v7 + Framer Motion + react-router |
| Backend | FastAPI (async) + SQLAlchemy 2.0 + Alembic |
| Graph | Neo4j 5 (property graph, Cypher, APOC) |
| Relational + vectors | PostgreSQL 16 + pgvector (HNSW index) |
| Cache / pub-sub | Redis (ingestion progress, rate limits/quotas, sessions) |
| AST parsing | tree-sitter (Python, JavaScript/JSX, TypeScript/TSX, Java) |
| Embeddings | Voyage AI `voyage-code-3` (1024-dim) |
| PR review agents | LangGraph + Google Gemini (`gemini-2.5-flash`) — see note below |
| Auth | PyJWT (HS256), bcrypt, JWT access token in memory + httpOnly refresh cookie |

> **Note on Gemini vs. Claude**: the original plan specified Claude for the
> PR review agents. Mid-build, the project switched to Gemini to use its
> free tier instead of spending on the Claude API. LangGraph is
> provider-agnostic, so this only touched the LLM client in
> `app/services/pr_review/agents.py` — the graph orchestration, the
> `Send` fan-out, and the `Annotated[list, operator.add]` reducer are
> unchanged. Voyage AI is used for embeddings regardless, since Claude has
> no embeddings endpoint.

## Prerequisites

- Docker + Docker Compose
- A [Voyage AI](https://dash.voyageai.com/api-keys) API key (embeddings — free tier works, see note below)
- A [Google Gemini](https://aistudio.google.com/apikey) API key (PR review agents — free tier)
- Optionally a GitHub personal access token (raises the clone rate limit and pre-clone size-check ceiling; public repos work without one)

## Setup

```bash
git clone <this-repo>
cd CodeIntelli
cp .env.example .env
```

Edit `.env` and fill in:

```
GEMINI_API_KEY=your-real-key
VOYAGE_API_KEY=your-real-key
JWT_SECRET=<32+ random chars, e.g. `python -c "import secrets; print(secrets.token_hex(32))"`>
```

Then bring the whole stack up:

```bash
docker compose up -d
```

This starts Neo4j, PostgreSQL+pgvector, Redis, the FastAPI backend (runs
Alembic migrations before serving; ingestion runs in-process, not as a
separate worker), and the Vite frontend — gated on health checks so nothing
accepts traffic before its dependencies are actually ready.

- Frontend: http://localhost:5173
- Backend: http://localhost:8000 (`/health`, `/docs` for OpenAPI)
- Neo4j Browser: http://localhost:7474

> **Voyage AI free tier note**: without a payment method on file, Voyage
> caps you at 3 requests/min *and* 10K tokens/min. `embedding_writer.py`
> batches at 20 symbols/request with ~21s spacing and retries with
> exponential backoff to stay under both limits — ingestion still completes
> even if embeddings ultimately fail (the graph, which is what the
> visualizer and PR review need, is written before embeddings are
> attempted).

### First run

1. Open http://localhost:5173, register an account (email + password, 8+ chars).
2. Paste a public GitHub URL (e.g. `https://github.com/kennethreitz/samplemod` — small and fast) and click **Ingest**. Watch the real progress bar move through `cloning → parsing → graphing → embedding → complete`.
3. Open **Graph** in the sidebar to see the force-directed visualization of what was actually parsed.
4. Press **⌘K** / **Ctrl+K** anywhere to semantically search the ingested code.
5. Open **PR Review**, paste a real PR URL from a repo you've ingested (e.g. `https://github.com/psf/requests/pull/7586`), and watch the three agents stream their findings live.

## Real API examples

These are actual responses captured from a live local run — not fabricated.

**Health check**

```bash
curl http://localhost:8000/health
```
```json
{"status":"healthy","postgres":true,"neo4j":true,"redis":true}
```

**Register**

```bash
curl -X POST http://localhost:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"demo@codeintelli.dev","password":"demopassword123"}'
```
```json
{"access_token":"eyJhbGciOiJIUzI1NiIs...","token_type":"bearer"}
```

**Ingest a repository** (all subsequent calls need `Authorization: Bearer <access_token>`)

```bash
curl -X POST http://localhost:8000/api/ingest \
  -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" \
  -d '{"github_url":"https://github.com/kennethreitz/samplemod"}'
```
```json
{"job_id":"c0f667c5-bddd-4601-8cea-24426842553e","status":"queued"}
```

Poll status (also streamable live via `GET /api/ingest/{job_id}/progress`, SSE):

```bash
curl http://localhost:8000/api/ingest/c0f667c5-bddd-4601-8cea-24426842553e/status \
  -H "Authorization: Bearer $TOKEN"
```
```json
{"job_id":"c0f667c5-bddd-4601-8cea-24426842553e","status":"complete","progress_pct":100,"current_file":null,"files_total":9,"files_done":9,"elapsed_ms":2542,"error":null}
```

**Graph query — real callers from the ingested graph**

```bash
curl "http://localhost:8000/api/graph/callers?function=sample.core.get_hmm" \
  -H "Authorization: Bearer $TOKEN"
```
```json
{"function":"sample.core.get_hmm","callers":[{"fqn":"sample.core.hmm","file_path":"sample/core.py","line":9}],"query_time_ms":4.758}
```

**Semantic search** — hybrid pgvector + Neo4j RRF reranking

```bash
curl -X POST http://localhost:8000/api/search \
  -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" \
  -d '{"query":"function that returns the answer to a question"}'
```
```json
{
  "query": "function that returns the answer to a question",
  "repo": null,
  "results": [
    {"fqn":"sample.core.hmm","name":"hmm","file_path":"sample/core.py","snippet":"def hmm():\n    \"\"\"Contemplation...\"\"\"\n    if helpers.get_answer():\n        print(get_hmm())","language":"py","relevance_score":0.03306,"similarity":0.4888},
    {"fqn":"sample.helpers.get_answer","name":"get_answer","file_path":"sample/helpers.py","snippet":"def get_answer():\n    \"\"\"Get an answer.\"\"\"\n    return True","language":"py","relevance_score":0.032796,"similarity":0.555},
    {"fqn":"sample.core.get_hmm","name":"get_hmm","file_path":"sample/core.py","snippet":"def get_hmm():\n    \"\"\"Get a thought.\"\"\"\n    return 'hmmm...'","language":"py","relevance_score":0.032522,"similarity":0.4097}
  ],
  "query_time_ms": 330.771
}
```

**PR review** — streams SSE; captured summary of a real run against
[`psf/requests#7586`](https://github.com/psf/requests/pull/7586) (a real
merged PR) after ingesting `psf/requests`:

```bash
curl -N -X POST http://localhost:8000/api/pr-review \
  -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" \
  -d '{"pr_url":"https://github.com/psf/requests/pull/7586"}'
```
```
data: {"type": "status", "message": "Fetching PR #7586 from psf/requests…"}
data: {"type": "agent_started", "agent": "security"}
data: {"type": "agent_started", "agent": "dependency_impact"}
data: {"type": "agent_started", "agent": "code_quality"}
data: {"type": "agent_completed", "agent": "dependency_impact", "summary": "1 changed file(s) have real dependents in the ingested graph.", "findings": [{"severity": "warning", "title": "src/requests/utils.py has 99 real caller(s) in the ingested graph", ...}]}
data: {"type": "agent_completed", "agent": "security", "summary": "No security issues were introduced by this change...", "findings": []}
data: {"type": "agent_completed", "agent": "code_quality", "summary": "...", "findings": [...]}
data: {"type": "synthesis", "risk_score": 10, "per_agent_contribution": {"security": 0, "dependency_impact": 10, "code_quality": 0}, "total_findings": 1, "elapsed_ms": 6309}
```

The `99 real caller(s)` figure is genuine — it's a live Cypher query against
functions that call into `src/requests/utils.py`, not an estimate.

## Testing

```bash
cd backend
python -m venv .venv && .venv/Scripts/activate  # or source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
# Point at your running Docker services (see backend/.env or use the compose network)
pytest -q
```

64 tests, all against real PostgreSQL/Neo4j/Redis — no mocks on core logic.
Only external LLM/embedding API calls are mocked in unit tests (network
calls to Voyage/Gemini would make the suite flaky and slow); every test that
touches Postgres, Neo4j, or Redis uses the real thing. Notably:

- `test_reducer_collects_all_three_agents` proves the LangGraph
  `Annotated[list, operator.add]` state reducer actually merges all three
  parallel agents' findings, not just the last one to finish.
- `test_hybrid_rrf_reorders_vs_pure_vector_similarity` proves the search
  endpoint's graph-proximity reranking produces a genuinely different order
  than pure vector similarity, not just a cosmetic pass-through.
- `test_dissimilar_query_returns_no_results` proves an unrelated query hits
  the real empty-results path instead of returning pgvector's nearest
  neighbors dressed up as matches.

`pytest.ini` runs the whole suite; running it truncates the `users`,
`ingestion_jobs`, and `code_embeddings` Postgres tables and flushes the
`graph:*` Redis cache keys as part of test isolation — don't run the test
suite against data you want to keep in the same Postgres/Redis instance the
app is using.

## Project structure

```
backend/
  app/
    routers/        auth, ingestion, graph, search, pr_review
    services/
      ast_parser.py       tree-sitter multi-language parser, two-pass FQN + CALLS resolution
      graph_writer.py     Neo4j UNWIND-batched node/relationship writer
      embedding_writer.py voyage-code-3 embeddings -> pgvector
      search.py           hybrid pgvector + Neo4j RRF search
      github_pr.py         PR diff fetcher
      pr_review/           LangGraph state, agents, graph wiring
      auth.py               JWT + bcrypt
    models/          SQLAlchemy models (User, IngestionJob, CodeEmbedding)
    workers/         ingestion pipeline (runs as an in-process background task)
  alembic/versions/  0001 pgvector, 0002 ingestion_jobs, 0003 code_embeddings, 0004 users
  tests/             64 tests against real services
frontend/
  src/
    pages/           Dashboard, Graph, PRReview
    components/
      graph/          D3 force-directed graph (SVG + canvas-fallback), node detail panel
      pr-review/       live terminal log, animated risk score, findings list
      search/          CMD+K overlay, syntax-highlighted snippets
    context/          AuthContext (memory-only JWT, httpOnly-cookie refresh)
```

## Known limitations

- **Cross-file call resolution is best-effort**, not exhaustive — the
  two-pass FQN resolver in `ast_parser.py` resolves same-file calls and
  simple `from x import y` patterns reliably, but attribute-style calls
  through a module alias (`import helpers; helpers.foo()`) aren't always
  linked. This mirrors real static-analysis tooling; the accuracy ceiling
  (~70-85% depending on language) is a known, accepted tradeoff, not a bug.
- **Voyage AI free tier** is rate-limited enough that ingesting a large repo
  (100+ symbols) can take a couple of minutes purely on embedding backoff —
  a paid tier removes this entirely.
## Deploying live

`docker compose up` is the local/demo path this README covers. For an
actual hosted deployment:

- **`DEPLOYMENT.md`** — Railway (paid, needed for Postgres/Neo4j/Redis
  persistent volumes)
- **`DEPLOYMENT_FREE.md`** — Render + Upstash + Neo4j AuraDB + Supabase
  (no card required anywhere, with real tradeoffs — free-tier pausing/
  sleeping — spelled out)
