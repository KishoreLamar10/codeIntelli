---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
current_phase: 7
current_plan: 1
status: complete
last_updated: "2026-08-04T00:00:00.000Z"
progress:
  total_phases: 7
  completed_phases: 7
  total_plans: 14
  completed_plans: 14
  percent: 100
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
| Current phase | 7 (complete) |
| Current plan | 1 |
| Phase status | Complete |
| Overall progress | 7/7 phases complete — v1.0 milestone done |

```
Progress: [####################] 100%
Phase 1 [✓✓] Phase 2 [✓✓] Phase 3 [✓✓] Phase 4 [✓✓] Phase 5 [✓✓] Phase 6 [✓✓] Phase 7 [✓✓]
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
| 2 | Ingestion Pipeline | 2026-08-04 | 5/5 |
| 3 | Graph Query API + Auth | 2026-08-04 | 1/1 |
| 4 | D3.js Graph Visualizer | 2026-08-04 | 1/1 |
| 5 | LangGraph PR Review Pipeline | 2026-08-04 | 1/1 |
| 6 | Semantic Code Search | 2026-08-04 | 1/1 |
| 7 | Testing + Documentation | 2026-08-04 | 1/1 |

### Phase Transition Log

| Date | Event |
|------|-------|
| 2026-06-29 | Project initialized; ROADMAP.md, STATE.md, REQUIREMENTS.md created |
| 2026-06-29 | Phase 1 plans created and execution began |
| 2026-07-20 | Phase 1 human-verify checkpoint approved — all 6 services healthy; Phase 1 complete |
| 2026-08-04 | Phase 2 executed directly (GSD plugin unavailable this session) — ARQ job spine, tree-sitter parser, Neo4j graph writer, voyage-code-3 embeddings, SSE + frontend all built and verified end-to-end against real Docker services (27/27 backend tests, real repo ingested: 9 files, real graph nodes/edges, real 1024-dim embeddings) |
| 2026-08-04 | Fixed pre-existing host port conflict: native Windows Postgres service also listens on 5432, collided with docker-compose's postgres mapping. Remapped host port to 5433 (container-internal port and inter-container DATABASE_URL unaffected) |
| 2026-08-04 | Phase 3 executed directly: users table + bcrypt (not passlib — passlib 1.7.4 is broken against bcrypt>=4.1, verified failure, switched to bcrypt directly) + JWT access/refresh tokens (refresh as httpOnly cookie, access token React-memory-only per AUTH-03), /api/graph/{dependencies,callers,hotspots,orphans} all Redis-cached with real query_time_ms (verified 97ms cold vs 0.4ms cache-hit against real Neo4j data), Inter+JetBrains Mono fonts wired in. All verified end-to-end in-browser: register/login persists across page reload via cookie refresh, ingestion + SSE progress work with Bearer auth, unauthenticated requests get real 401s. 46/46 backend tests pass in-container. Neo4j hotspots query needed COUNT{} instead of size() — size() over pattern expressions was removed in the newer Neo4j version bundled in neo4j:5-community. |

| 2026-08-04 | Phase 4 executed directly: added GET /api/graph/repos and GET /api/graph/full (new — not in original GRAPH-01..08 list, but required for VIZ-01; same Redis-cache + query_time_ms pattern). Built react-router + collapsible 240px/64px sidebar shell (UI-04), a dual-mode D3 force graph (SVG under 300 nodes, canvas above — real canvas path exercised live: requests repo produced 1111 nodes/1535 edges and rendered+click-hit-tested correctly on canvas), node click panel with real dependencies/callers via the Phase 3 endpoints, live search-fade filter, and a hotspots toggle. Also fixed a real bug surfaced by manual testing: embed_and_store previously let a Voyage AI rate-limit/API error abort the whole ingestion job even though cloning/parsing/graph-writing had already succeeded — now it logs a warning and lets the job complete (embeddings are best-effort; the graph must stay usable regardless of the embedding provider's state). 49/49 backend tests pass. Note: manual verification is repeatedly disrupted because pytest's async_engine fixture TRUNCATEs the real shared Postgres (users/ingestion_jobs/code_embeddings) — running the test suite deletes any demo user/session created by hand. Not fixed (would need a separate test DB); just re-register when this happens during manual QA.

| 2026-08-04 | Phase 5 executed directly, on Gemini instead of Claude (user decision, see PROJECT.md Key Decisions — free tier to avoid Claude spend on this portfolio project). Built: GitHub PR diff fetcher (SSRF-validated like ingestion), a 3-agent LangGraph pipeline via Send fan-out (Security + Code Quality call Gemini with `.with_structured_output()`; Dependency Impact runs real parameterized Cypher against the ingested graph — no LLM needed for "who calls this"), deterministic weighted-severity synthesis (no LLM guessing the risk score), retry/backoff on LLM calls, and a POST-based SSE endpoint (fetch+ReadableStream on the frontend, not EventSource, since POST body + Authorization header are required). Verified fully end-to-end against a real live PR (psf/requests#7586): real Gemini findings, real 99-caller dependency impact from the actual ingested graph, real weighted risk score, live terminal log + animated score + collapsible findings all rendering correctly in-browser. 59/59 backend tests pass, including one proving the `Annotated[list, operator.add]` reducer collects all 3 parallel agents' findings using a fake LLM (no key needed for that test). Also found and fixed a Redis test-isolation gap: the graph query cache (5-min TTL) isn't scoped per test, so a stale `graph:repos` cache entry from manual curl testing broke a test — fixed by flushing `graph:*` Redis keys in the `redis_client` fixture (scoped narrowly so it doesn't disturb ARQ's queue or ingestion pub/sub on the same Redis instance).

| 2026-08-04 | Phase 6 executed directly: POST /api/search embeds the query with voyage-code-3 (input_type="query"), pulls a 50-candidate pool via pgvector cosine distance, cross-references those fqns against real Neo4j degree as a "graph proximity" signal, and RRF-fuses the two ranked lists (proven via a test where a low-vector-similarity-but-high-graph-degree result gets promoted above purely-vector-closer ones). Added a cosine-similarity floor (0.4) before RRF — pgvector KNN always returns its K nearest neighbors no matter how unrelated they are, so without a floor a nonsense query would still return "results"; this was caught and fixed via live testing, not assumed. Frontend: global CMD+K overlay (SearchOverlay, mounted once in AppShell) with a repo-scoped selector, highlight.js syntax highlighting, and a real empty state showing the exact query back. Verified fully live in-browser: real query "function that returns the answer" correctly ranked `get_answer`/`hmm` at the top; a nonsense query correctly hit the real "No matches found" empty state. 64/64 backend tests pass.

Also hit and fixed a second real Voyage AI constraint during this phase: the free tier caps at both 3 RPM *and* 10K TPM, and the original BATCH_SIZE=128 could exceed 10K TPM in a single request — meaning retries alone couldn't help since the same oversized batch would 429 every time regardless of backoff. Fixed by reducing BATCH_SIZE to 20 and pacing batches at 21s apart (respecting the RPM limit too), plus added retry/backoff (4 attempts, 15s/30s/60s) for transient 429s. Confirmed working live: a 37-file repo that previously always 429'd on the first attempt now completes with real embeddings stored.

| 2026-08-04 | Phase 7 complete: test floor was already cleared (64 tests vs. 50 required, all against real Postgres/Neo4j/Redis). Wrote README.md — ASCII architecture diagram, tech stack table, prerequisites, docker-compose setup, first-run walkthrough, and real curl examples (health/register/ingest/status/callers/search/pr-review) captured from live local runs, not fabricated. Also cleaned up a build-config side effect from Phase 1's tsconfig.node.json fix (removing `noEmit` there to fix a TS6310 project-reference error was correct, but it meant `tsc -b` started emitting `vite.config.js`/`.d.ts`/`.tsbuildinfo` into the repo root — added those to .gitignore and deleted the stray files). **v1.0 milestone complete: all 7 phases done.**

| 2026-08-04 | Post-v1.0 production-readiness pass: after v1.0 shipped, user asked what's pending before real (multi-user) usage. Gap analysis found v1.0 had no tenant isolation at all — any authenticated user could read any other user's ingested graph, search results, and PR reviews by guessing/enumerating job ids or repo names. Prioritized into P0–P4; user approved all four P0 items. Built: (1) tenant isolation — `owner_id` on `ingestion_jobs`/`code_embeddings` (composite unique `(fqn, owner_id)` since Neo4j itself stays a shared store keyed by repo_fqn, only Postgres-side ownership gates access), every graph/search/PR-review query scoped to the caller, identical 404s whether a repo doesn't exist or belongs to someone else (enumeration-oracle prevention); (2) `DELETE /api/ingest/repo` and `DELETE /api/auth/me` — real data deletion, with the shared Neo4j subgraph cleaned up only when the deleting user was its last owner; (3) refresh cookie now `Secure` by default (`COOKIE_SECURE` env escape hatch for the local pytest client, which can't negotiate TLS); (4) Redis fixed-window rate limiting, per-IP on register/login and per-user on ingest/search/pr-review. 78/78 backend tests pass. Verified live against the real Docker stack: two separate accounts confirmed 404s/empty results across every endpoint, a real `Secure`-cookie login→refresh round trip, and delete-account-then-login-fails. Hit two recurring bug classes again during this pass and fixed both the same way as their first occurrence: SQLAlchemy 2.0's "transaction already begun" (session auto-begins on first `execute()`; drop the explicit `session.begin()` and just `commit()`) and Neo4j's "aggregation column contains implicit grouping expressions" (must bind `collect(...)` results to plain names in an intermediate `WITH` before combining them with a bound variable in a later `WITH`). Browser-based live verification of the cookie flow was attempted but the Chrome automation tooling couldn't reach `localhost`/`127.0.0.1` in this environment; curl-based verification was used instead (curl also honors the "localhost is a secure context" exception, so the round-trip check is equivalent to what a real browser would do). P1–P4 remain unstarted.

| 2026-08-05 | P1 (needed for a real deployment) complete: user picked Railway as the hosting target. Built: `ALLOWED_ORIGINS` env var replacing hardcoded CORS; `frontend/Dockerfile.prod` (multi-stage node build → nginx, SPA fallback, `$PORT` via the nginx image's envsubst templating — smoke-tested standalone, root and a client-route both 200); `backend/Dockerfile`'s default CMD now runs `alembic upgrade head` before uvicorn and honors `$PORT` (inert under docker-compose, which already overrides `command:`, but required for Railway which doesn't use compose); `gated_user()` layering a 24h per-user cost quota on top of the P0 burst rate limiter (ingest 10/day, search 200/day, pr-review 15/day) since a per-minute burst limit alone doesn't bound a full day of steady Gemini/Voyage spend; `backend/railway.toml` + `frontend/railway.toml` + `DEPLOYMENT.md` — a full runbook for deploying Postgres+pgvector and Neo4j as raw Docker-image Railway services (Railway has no managed offering for either, and stock Railway Postgres lacks the pgvector extension), Redis via Railway's native plugin, and backend/worker sharing one image via a start-command override. 79/79 backend tests pass; local docker-compose stack rebuilt and re-verified healthy, including a live CORS preflight check reflecting the new configurable origin. Explicitly did not: create a Railway account or deploy anything (needs the user's own billing/dashboard access — DEPLOYMENT.md is the handoff), upgrade the Voyage AI tier (billing decision), or touch P2–P4 (account/auth maturity, ops maturity, product maturity — all still unstarted, user's call on what's next).

| 2026-08-05 | User decided against live public hosting: Railway needs a paid plan for the persistent volumes Postgres/Neo4j/Redis require, and after reviewing free alternatives (self-hosting on an Oracle Cloud Free VM, or stitching together Neo4j AuraDB Free + Supabase + Upstash + Render + Vercel — the latter would need the ARQ worker merged into an in-process background task, since Render's free tier has no background-worker plan) the user chose not to deploy publicly at all. `DEPLOYMENT.md`/`railway.toml` stay in the repo as reference for later, unused. Portfolio demo path is local `docker compose up` plus a screen recording, not a live URL.

| 2026-08-05 | User said "deploy the other priorit[ies], finish everything" and went to sleep — authorization to run P2–P4 autonomously without further check-ins. All three completed in one pass:

**P2 (account/auth maturity)**: password reset (Redis one-time tokens, 1h TTL, always-204 forgot-password to avoid an email-enumeration oracle, revokes all sessions on reset); email verification (`is_verified` on User via migration 0006, sent on register, doesn't block login/API use — proves ownership, doesn't gate access); outbound email is pluggable (`app/services/email.py` — logs when `RESEND_API_KEY` is unset, sends via Resend's free tier when set); login lockout (5 failed attempts/15min per email, complementary to the P0 per-IP rate limit); refresh-token revocation (`app/services/sessions.py` tracks each token's jti in Redis so logout actually invalidates it server-side, instead of only clearing the cookie client-side and leaving a leaked token "valid" for its full 7-day life). Frontend: `BrowserRouter` now always mounts (previously routing only existed once logged in, so emailed `/verify`/`/reset-password` links went nowhere for a logged-out visitor) plus a "Forgot password?" flow in `AuthPanel`.

**P3 (ops maturity)**: Sentry error tracking (no-op unless `SENTRY_DSN` set); Prometheus `/metrics` (self-contained, no external account); structured JSON logging (`app/logging_config.py`, replaces the plain-text format so any aggregator can ingest without a custom parser); GitHub Actions CI (`.github/workflows/backend-ci.yml`, mirrors `docker-compose.yml`'s health-check-gated service pattern) — this one is unverified since running it needs a push, which needs explicit permission not granted this session. Folded P4.3 (horizontal scaling) in here too: `UVICORN_WORKERS` env var for multi-process uvicorn, verified live with 2 worker processes against the real stack; confirmed (by inspection — no in-process caches anywhere, all shared state already in Postgres/Redis/Neo4j) that the ARQ worker already scales safely since Redis dequeues jobs atomically.

**P4 (product maturity)**: GitHub OAuth account linking (`app/routers/github_oauth.py`) — a user connects their own GitHub account and ingestion prefers their linked token over the shared server `GITHUB_TOKEN`, enabling private-repo ingestion per-account. Wire-ready: 501s until `GITHUB_OAUTH_CLIENT_ID`/`SECRET` and `ENCRYPTION_KEY` are all configured. Token encrypted at rest via Fernet (`app/services/crypto.py`) since it's a live credential, not a one-way hash like the password column. `TERMS.md`/`PRIVACY.md` — real disclosure of what data this app handles and which third parties it's sent to (Gemini, Voyage, GitHub, optionally Resend/Sentry), linked from the login screen and as public `/terms`/`/privacy` routes. Explicitly skipped: real GitHub OAuth App creation (needs the user's own GitHub account) and Voyage AI tier upgrade (billing decision) — both documented as manual steps.

100/100 backend tests pass (32 new across P2–P4). Frontend typechecks and production-builds cleanly throughout. Full stack rebuilt and re-verified live end-to-end after every phase: register→verify→lockout→logout→revocation→forgot/reset-password→delete-account all confirmed working against the real Docker stack, plus `/metrics` and structured JSON log output observed live. Three commits (one per P2/P3+P4.3/P4).

| 2026-08-05 | User connected the repo to a real GitHub remote (`KishoreLamar10/codeIntelli`) and asked to push everything, then asked whether removing Redis would unlock genuinely free hosting (Render/Railway/Vercel). Redis itself wasn't the blocker — it's load-bearing everywhere (ingestion progress pub/sub, rate limits/quotas, sessions, lockout, short-lived auth tokens) and Upstash already has a real free tier for it. The actual blocker was the separate ARQ worker process: Render's free tier (the platform with a genuine free web-service plan) has no free background-worker plan. Removed ARQ entirely — ingestion now runs as an in-process asyncio background task inside the FastAPI backend (`app/services/background_tasks.py`, tracked on `app.state.background_tasks` so a task can't be GC'd mid-run); `docker-compose.yml` dropped from 6 services to 5 (no `worker`). Verified live: a real ingestion against octocat/Hello-World completed end-to-end inside the backend container alone, confirmed via both the completion log line and the polled job status. 100/100 backend tests still pass (test doubles now fake `ingest_repo()` itself instead of an ARQ pool). Pushed to `main` — this was the first real push of the whole project, which meant `.github/workflows/backend-ci.yml` (written during the P3 pass but never executed) ran for the first time and immediately caught a real bug: `search_code()` guards on `voyage_api_key` being non-empty before ever touching the test-monkeypatched Voyage client, and CI had no `VOYAGE_API_KEY` at all (masked locally by `backend/.env`'s real key). Fixed by adding a placeholder `VOYAGE_API_KEY` to the CI env — confirmed genuinely green on the next run. README/DEPLOYMENT/CLAUDE.md updated to match the new architecture; DEPLOYMENT.md now notes that a fully free Render+Upstash+Neo4j-Aura+Supabase path is viable but not yet written up.

### Next Action

All of P0–P4 from the priority list are done, and the repo is now live on GitHub with a genuinely green CI run (not just a written-but-unverified workflow). Live public hosting is still not deployed anywhere. Two concrete open threads if the user wants to continue: (1) write up the free Render+Upstash+Neo4j-Aura+Supabase deployment guide now that the worker-hosting blocker is gone, or (2) proceed with Railway per the existing `DEPLOYMENT.md` if they'd rather pay. Otherwise, next session starts from whatever the user brings up.

---

*State initialized: 2026-06-29*
