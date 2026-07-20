---
phase: 02-ingestion-pipeline
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - backend/app/config.py
  - backend/app/models/__init__.py
  - backend/app/models/ingestion.py
  - backend/app/routers/__init__.py
  - backend/app/routers/ingestion.py
  - backend/app/workers/ingestion.py
  - backend/app/main.py
  - backend/requirements.txt
  - backend/alembic/versions/0002_ingestion_jobs.py
  - backend/pytest.ini
  - backend/tests/conftest.py
  - backend/tests/test_ingestion.py
autonomous: true
requirements: [INGEST-01, INGEST-08, INGEST-09, INGEST-11]
user_setup:
  - service: github
    why: "Pre-clone repo size check via GitHub REST API and (optional) private-repo clone auth"
    env_vars:
      - name: GITHUB_TOKEN
        source: "GitHub -> Settings -> Developer settings -> Personal access tokens (optional; public repos work without it)"

must_haves:
  truths:
    - "POST /api/ingest with a valid github.com HTTPS URL returns 202 with a UUID job_id and inserts an ingestion_jobs row with status=queued"
    - "POST /api/ingest with a non-github.com or non-HTTPS URL returns 400 and enqueues no job"
    - "ingest_repo drives job status through queued->cloning->parsing->graphing->embedding->complete, and to failed on any exception"
    - "The repository clones into a per-job temp directory keyed by the UUID job_id and that directory is deleted after the job on both success and failure"
    - "Job completion logs file_count and elapsed_ms; every status transition publishes an event to Redis channel ingest:progress:{job_id}"
  artifacts:
    - backend/app/models/ingestion.py
    - backend/app/routers/ingestion.py
    - backend/app/workers/ingestion.py
    - backend/alembic/versions/0002_ingestion_jobs.py
    - backend/tests/conftest.py
    - backend/tests/test_ingestion.py
  key_links:
    - "WorkerSettings.functions includes ingest_repo (ARQ ignores unregistered functions and jobs hang in queued)"
    - "FastAPI lifespan creates app.state.arq_pool; post_ingest enqueues through it"
    - "ingest_repo calls parse_repository / write_repository_graph / embed_and_store via deferred imports so this module loads before Wave 2 lands those services"
---

<objective>
Build the ingestion job spine: a PostgreSQL-backed job state machine, the `POST /api/ingest` submission endpoint with strict GitHub URL validation, and the ARQ `ingest_repo` worker function that orchestrates the full clone -> parse -> graph -> embed -> complete pipeline while publishing progress events and logging timing.

Purpose: Every downstream Phase 2 stage (parser, graph writer, embedding writer, SSE stream) plugs into the pipeline and state machine created here. This plan owns the request boundary, the security controls (SSRF, path traversal, secret hygiene, resource limits, job enumeration), the job table, and the shared test infrastructure (pytest config + conftest fixtures).
Output: A queryable job lifecycle — submit a URL, get a UUID job_id, watch the row transition through all six states, and see file_count + elapsed_ms logged on completion.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@.planning/phases/02-ingestion-pipeline/02-RESEARCH.md
@.claude/CLAUDE.md
@backend/app/config.py
@backend/app/db/postgres.py
@backend/app/db/redis.py
@backend/app/main.py
@backend/app/workers/ingestion.py
@backend/alembic/versions/0001_enable_pgvector.py
@backend/alembic/env.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: IngestionJob model, JobStatus enum, declarative Base, and Alembic migration 0002</name>
  <files>backend/app/models/__init__.py, backend/app/models/ingestion.py, backend/alembic/versions/0002_ingestion_jobs.py, backend/requirements.txt, backend/app/config.py</files>
  <read_first>backend/alembic/versions/0001_enable_pgvector.py, backend/alembic/env.py, backend/app/config.py, backend/app/db/postgres.py</read_first>
  <action>
    In `backend/app/models/__init__.py` define the shared SQLAlchemy 2.0 declarative base as `class Base(DeclarativeBase): pass` (import `DeclarativeBase` from `sqlalchemy.orm`) and re-export it. This Base is the single metadata root every Phase 2 ORM model imports.

    In `backend/app/models/ingestion.py` define `class JobStatus(str, enum.Enum)` with exactly the members queued, cloning, parsing, graphing, embedding, complete, failed (value equals name). Define `class IngestionJob(Base)` with `__tablename__ = "ingestion_jobs"` and Mapped columns: `id: Mapped[str]` String primary key (holds a UUID v4 string), `github_url: Mapped[str]` String not null, `status: Mapped[str]` String not null default `JobStatus.queued.value` (store the status as a plain String column, NOT a PostgreSQL enum type — this sidesteps the Alembic enum-autocommit pitfall), `progress_pct: Mapped[int]` Integer not null default 0, `current_file: Mapped[Optional[str]]` String nullable, `files_total: Mapped[Optional[int]]` Integer nullable, `files_done: Mapped[int]` Integer not null default 0, `elapsed_ms: Mapped[Optional[int]]` Integer nullable, `error: Mapped[Optional[str]]` Text nullable, `created_at` DateTime(timezone=True) server_default `func.now()`, `updated_at` DateTime(timezone=True) server_default `func.now()` with `onupdate=func.now()`.

    Create `backend/alembic/versions/0002_ingestion_jobs.py` with `revision = "0002_ingestion_jobs"` and `down_revision = "0001_enable_pgvector"`. `upgrade()` uses `op.create_table("ingestion_jobs", ...)` mirroring the columns above (status is `sa.String` with `server_default="queued"`; timestamps use `sa.DateTime(timezone=True)` with `server_default=sa.func.now()`). `downgrade()` calls `op.drop_table("ingestion_jobs")`. Do not use a PostgreSQL ENUM type.

    In `backend/requirements.txt` add ALL Phase 2 backend dependencies in one place (this plan is the sole owner of the manifest for the phase): `gitpython==3.1.53`, `voyageai==0.5.0`, `tree-sitter>=0.25`, `tree-sitter-python>=0.23`, `tree-sitter-javascript>=0.23`, `tree-sitter-typescript>=0.23`, `tree-sitter-java>=0.23`, `httpx>=0.27` (GitHub API size check), and change the existing `neo4j>=5.28` line to `neo4j>=5.28,<7` (pin below the 7.x line per research; 6.x is compatible, use execute_write only). Also add `pytest>=8`, `pytest-asyncio>=0.23`, `pytest-httpx>=0.30` under a test section.

    In `backend/app/config.py` add one field to `Settings`: `github_token: Optional[str] = None`. It is read from the GITHUB_TOKEN env var and used for the pre-clone GitHub API size check and optional private-repo auth. It must never be logged or published.
  </action>
  <verify>
    <automated>cd backend && python -c "from app.models.ingestion import IngestionJob, JobStatus; assert [s.value for s in JobStatus] == ['queued','cloning','parsing','graphing','embedding','complete','failed']; assert IngestionJob.__tablename__ == 'ingestion_jobs'"</automated>
  </verify>
  <acceptance_criteria>
    - `python -c "from app.models import Base; from app.models.ingestion import IngestionJob; assert IngestionJob.__table__ in Base.metadata.tables.values()"` exits 0
    - `JobStatus` has the seven members in the stated order; `status` is a String column (not a PG ENUM) confirmed by `IngestionJob.__table__.c.status.type.__class__.__name__ == 'String'`
    - `backend/alembic/versions/0002_ingestion_jobs.py` sets `down_revision = "0001_enable_pgvector"`
    - `grep -c 'gitpython==3.1.53' backend/requirements.txt` returns 1 and `grep -c 'neo4j>=5.28,<7' backend/requirements.txt` returns 1
  </acceptance_criteria>
  <done>IngestionJob model, JobStatus enum, shared Base, migration 0002, dependency manifest, and github_token setting all exist and import cleanly.</done>
</task>

<task type="auto">
  <name>Task 2: POST /api/ingest + GET status endpoint with SSRF, size, and enumeration controls</name>
  <files>backend/app/routers/__init__.py, backend/app/routers/ingestion.py, backend/app/main.py</files>
  <read_first>backend/app/main.py, backend/app/db/postgres.py, backend/app/models/ingestion.py, backend/app/config.py, .planning/phases/02-ingestion-pipeline/02-RESEARCH.md</read_first>
  <action>
    Create empty `backend/app/routers/__init__.py`.

    In `backend/app/routers/ingestion.py` create `router = APIRouter(prefix="/api/ingest", tags=["ingestion"])`. Define Pydantic v2 models `IngestRequest(BaseModel)` with field `github_url: str` and `IngestResponse(BaseModel)` with fields `job_id: str` and `status: str`.

    Define `GITHUB_URL_PATTERN = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?$")` and `def validate_github_url(url: str) -> str`. The validator strips a trailing slash, rejects the URL by raising `HTTPException(status_code=400, detail="URL must be a public https://github.com/<owner>/<repo> URL")` when it does not fully match the pattern, and additionally rejects any URL whose netloc parsed by `urllib.parse.urlparse` is not exactly `github.com` (defends against `https://github.com@internal` userinfo tricks and embedded credentials). Return the normalized URL on success. This is the SSRF trust-boundary control (threat T-02-SSRF) and it runs before any network or filesystem action.

    Define `async def post_ingest(payload: IngestRequest, request: Request) -> IngestResponse` bound to `@router.post("", status_code=202, response_model=IngestResponse)`. It: (1) calls `validate_github_url(payload.github_url)`; (2) generates `job_id = str(uuid.uuid4())` — a UUID v4 so job ids are not enumerable (threat T-02-ENUM); (3) inserts an `IngestionJob(id=job_id, github_url=<validated url>, status=JobStatus.queued.value)` using `request.app.state.session_maker`; (4) enqueues `await request.app.state.arq_pool.enqueue_job("ingest_repo", job_id=job_id, github_url=<validated url>)`; (5) returns `IngestResponse(job_id=job_id, status="queued")`.

    Define `async def get_ingestion_status(job_id: str, request: Request)` bound to `@router.get("/{job_id}/status")`. It selects the IngestionJob row by id via session_maker and returns a JSON dict of {job_id, status, progress_pct, current_file, files_total, files_done, elapsed_ms, error}; return `HTTPException(404)` if the row is absent. Never include github_url in the status payload (it may carry credentials — threat T-02-SECRET).

    In `backend/app/main.py`: import the ingestion router; inside `lifespan`, after building the redis client, create the ARQ pool with `from arq import create_pool` + `from arq.connections import RedisSettings` as `arq_pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))`, assign `app.state.arq_pool = arq_pool`, and on teardown call `await arq_pool.aclose()` (before/after existing closes). After `app = FastAPI(...)` and CORS middleware, call `app.include_router(ingestion.router)`.
  </action>
  <verify>
    <automated>cd backend && pytest tests/test_ingestion.py -x -q -k "url or created" --tb=short</automated>
  </verify>
  <acceptance_criteria>
    - `validate_github_url("https://github.com/psf/requests")` returns the URL; `validate_github_url("http://github.com/a/b")`, `validate_github_url("https://gitlab.com/a/b")`, and `validate_github_url("https://github.com@127.0.0.1/a/b")` each raise HTTPException 400
    - POST /api/ingest with a valid URL returns 202, a UUID `job_id`, `status=="queued"`, and creates exactly one ingestion_jobs row
    - POST /api/ingest with an invalid URL returns 400 and creates no row and enqueues nothing (verified via the fake arq pool recording zero calls)
    - `app.state.arq_pool` is set during lifespan startup
  </acceptance_criteria>
  <done>The submission endpoint validates input at the trust boundary, persists a queued job with a UUID id, enqueues the ARQ job, and exposes a status endpoint that never leaks the source URL.</done>
</task>

<task type="auto">
  <name>Task 3: ingest_repo ARQ worker — clone, state machine, progress publish, timing, cleanup</name>
  <files>backend/app/workers/ingestion.py, backend/pytest.ini, backend/tests/conftest.py, backend/tests/test_ingestion.py</files>
  <read_first>backend/app/workers/ingestion.py, backend/app/config.py, backend/app/db/postgres.py, backend/app/db/neo4j.py, backend/app/db/redis.py, backend/app/models/ingestion.py</read_first>
  <action>
    Rewrite `backend/app/workers/ingestion.py` to implement the pipeline spine.

    `on_startup(ctx)` builds worker-owned resources and stores them on ctx: `ctx["session_maker"]` (a fresh `async_sessionmaker` over `create_async_engine(settings.database_url)`), `ctx["neo4j_driver"]` (`AsyncGraphDatabase.driver`), and `ctx["pub_redis"]` (`redis.asyncio.from_url(settings.redis_url, decode_responses=True)` used only for progress publishing, kept separate from ARQ's own redis). `on_shutdown(ctx)` disposes the engine, closes the neo4j driver, and closes pub_redis.

    Add `async def _set_status(ctx, job_id, status, **event)`: run `UPDATE ingestion_jobs SET status=:s, updated_at=now() WHERE id=:id` (parameterized, via session_maker + a transaction), then also apply any of files_total / files_done / current_file / progress_pct / elapsed_ms / error present in event to the same row, then `await ctx["pub_redis"].publish(f"ingest:progress:{job_id}", json.dumps({"step": status, **event}))`. The published payload contains ONLY step and whitelisted numeric/label fields — never github_url, never a token (threat T-02-SECRET).

    Add `def _repo_size_kb_from_github(github_url, token) -> Optional[int]`: parse owner/repo from the validated URL, GET `https://api.github.com/repos/{owner}/{repo}` with `httpx` (attach `Authorization: Bearer <token>` only if token is present, and never log the header), and return the `size` field in KB; return None on any error so the caller falls back to a post-clone check.

    Add `async def _clone_repo(github_url, job_id, token) -> Path`: compute `dest = Path(tempfile.gettempdir()) / "codeintelli" / job_id` — the destination is derived ONLY from the server-generated UUID job_id, never from URL path components (threat T-02-PT / path traversal). Enforce the size cap BEFORE cloning by calling `_repo_size_kb_from_github`; if the reported size exceeds 500*1024 KB, raise `ValueError("repository exceeds 500MB size limit")` (threat T-02-DOS). Then clone in a thread via `await asyncio.get_running_loop().run_in_executor(None, functools.partial(Repo.clone_from, <auth url>, dest, multi_options=["--depth=1", "--no-recurse-submodules"], env={"GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"}))` (threat T-02-GITMAL). After clone, if the on-disk tree exceeds 500MB or 10000 files, clean up and raise. Return dest.

    Add `def _cleanup_repo(path)`: `shutil.rmtree(path, ignore_errors=True)`.

    Add `async def ingest_repo(ctx, *, job_id: str, github_url: str) -> None`: record `start = time.monotonic()`; inside a try/except/finally: set status cloning then `repo_path = await _clone_repo(...)`; set status parsing then `from app.services.ast_parser import parse_repository` and `parsed = await parse_repository(repo_path)` (deferred import — Wave 2/parser plan owns that module); set status graphing then `from app.services.graph_writer import write_repository_graph` and call it with ctx["neo4j_driver"], the validated repo url, and parsed output; set status embedding then `from app.services.embedding_writer import embed_and_store` and call it with ctx["session_maker"], settings.voyage_api_key, job_id, parsed; compute `elapsed_ms = int((time.monotonic()-start)*1000)`; set status complete with files_total, files_done, elapsed_ms; `logger.info("ingest_complete job_id=%s file_count=%s elapsed_ms=%s", job_id, file_count, elapsed_ms)` (threat/req INGEST-11). On exception: set status failed with `error=str(exc)` scrubbed of any token, log the failure, and re-raise. In `finally`: `_cleanup_repo(repo_path)` if it was created.

    Set `WorkerSettings.functions = [ingest_repo]` and keep on_startup/on_shutdown/redis_settings wired.

    Create `backend/pytest.ini` with `[pytest]`, `asyncio_mode = auto`, and `testpaths = tests`.

    Create `backend/tests/conftest.py` with shared async fixtures used across the phase: `settings`, `async_engine` + `async_session` (real PostgreSQL via settings.database_url), `neo4j_driver`, `redis_client`, and `app_client` — an `httpx.AsyncClient` bound to the FastAPI app with `app.state.session_maker` set to a test session_maker and `app.state.arq_pool` replaced by a `FakeArqPool` object that records `enqueue_job` calls in a list (so submission tests assert enqueue without a live queue). Provide a `local_git_repo` fixture that builds a tiny on-disk git repo in a tmp path for clone-path tests.

    Create `backend/tests/test_ingestion.py` covering: `test_valid_url_accepted` (validator returns URL), `test_invalid_url_rejected` (http, gitlab, userinfo trick each 400 and no enqueue), `test_job_created` (POST -> 202 + UUID + row status queued + one recorded enqueue), `test_clone_creates_and_cleans_temp` (monkeypatch `Repo.clone_from` to create a dir; assert dest is under the temp codeintelli/{job_id} path and `_cleanup_repo` removes it), `test_oversize_repo_rejected` (monkeypatch `_repo_size_kb_from_github` to return 600*1024 -> ValueError before clone), and `test_timing_logged` (monkeypatch the three deferred service imports to no-ops, run ingest_repo, assert the completion log line includes elapsed_ms and status row is complete).
  </action>
  <verify>
    <automated>cd backend && pytest tests/test_ingestion.py -x -q --tb=short</automated>
  </verify>
  <acceptance_criteria>
    - `pytest tests/test_ingestion.py -x -q` passes with at least 6 tests
    - `WorkerSettings.functions == [ingest_repo]` verified by `python -c "from app.workers.ingestion import WorkerSettings, ingest_repo; assert ingest_repo in WorkerSettings.functions"`
    - Clone destination for job_id `abc` resolves under `<tempdir>/codeintelli/abc` and contains no segment taken from the repo URL path
    - `test_oversize_repo_rejected` proves the 500MB check fires before `Repo.clone_from` is invoked
    - The completion path logs a line containing `elapsed_ms` and the job row ends in status `complete`; the published progress payload contains no `github_url` key (assert absence in `test_job_created`/publish assertion)
  </acceptance_criteria>
  <done>ingest_repo runs the full state machine with a clone confined to a UUID temp dir, publishes secret-free progress events, enforces the size cap before cloning, always cleans up, logs timing, and is registered so ARQ will actually execute it.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| client -> POST /api/ingest | Untrusted `github_url` string crosses into the backend |
| worker -> GitHub / filesystem | Worker clones an attacker-influenced URL to local disk |
| worker -> Redis pub/sub | Progress payloads may carry sensitive fields if not whitelisted |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-02-SSRF | Spoofing/Elevation | validate_github_url / post_ingest | high | mitigate | Strict `^https://github\.com/<owner>/<repo>$` regex plus urlparse netloc check equal to github.com; reject before any network/fs action |
| T-02-PT | Tampering | _clone_repo destination | high | mitigate | Clone dir derived solely from server UUID job_id under a fixed temp root; URL path components never used for filesystem paths |
| T-02-SECRET | Information Disclosure | _set_status publish / logs / status endpoint | high | mitigate | Progress events and status payload whitelist non-secret fields; github_url and GITHUB_TOKEN never logged or published; Authorization header never logged |
| T-02-DOS | Denial of Service | _clone_repo | high | mitigate | Pre-clone GitHub API size check rejects >500MB; post-clone size (500MB) and file-count (10000) caps enforce it again after shallow clone |
| T-02-ENUM | Information Disclosure | job_id generation | medium | mitigate | job_id is UUID v4, not sequential; status endpoint returns 404 for unknown ids |
| T-02-GITMAL | Tampering | _clone_repo git invocation | medium | mitigate | Shallow clone with `--no-recurse-submodules`, `GIT_TERMINAL_PROMPT=0`, `GIT_CONFIG_NOSYSTEM=1` |
| T-02-SC | Tampering | pip installs (gitpython, voyageai, tree-sitter*) | high | mitigate | RESEARCH.md Package Legitimacy Audit completed — all packages traced to official orgs; SUS verdicts are PyPI download-count false positives; no unresolved [ASSUMED]/[SUS], no blocking checkpoint required |
</threat_model>

<verification>
- `cd backend && pytest tests/test_ingestion.py -x -q --tb=short` is green
- `python -c "from app.main import app"` imports the app with the ingestion router mounted
- `alembic upgrade head` (with Docker Postgres up) creates the ingestion_jobs table; `alembic downgrade -1` drops it cleanly
- Manual (Docker up): submit a small public repo, poll `GET /api/ingest/{id}/status`, confirm status advances and worker logs `elapsed_ms`
</verification>

<success_criteria>
- All INGEST-01 (clone to temp dir), INGEST-08 (ARQ job + PostgreSQL 6-state machine), INGEST-09 (Redis publish side), and INGEST-11 (timing logged) behaviors are demonstrated by passing tests or the state machine
- SSRF, path-traversal, secret-hygiene, and resource-exhaustion controls are implemented and tested
- No HIGH-severity threat is left with disposition other than mitigate
</success_criteria>

<artifacts_this_phase_produces>
New symbols created by this plan:
- `backend/app/models/__init__.py` — class Base
- `backend/app/models/ingestion.py` — class IngestionJob, enum JobStatus
- `backend/app/routers/__init__.py`
- `backend/app/routers/ingestion.py` — router, class IngestRequest, class IngestResponse, def validate_github_url, async def post_ingest, async def get_ingestion_status
- `backend/app/workers/ingestion.py` (modified) — async def ingest_repo, async def _set_status, async def _clone_repo, def _cleanup_repo, def _repo_size_kb_from_github, updated on_startup/on_shutdown, WorkerSettings.functions
- `backend/alembic/versions/0002_ingestion_jobs.py` — upgrade, downgrade
- `backend/pytest.ini`
- `backend/tests/conftest.py` — fixtures (settings, async_engine, async_session, neo4j_driver, redis_client, app_client, FakeArqPool, local_git_repo)
- `backend/tests/test_ingestion.py`
Modified: `backend/app/config.py` (github_token), `backend/app/main.py` (arq_pool + include_router), `backend/requirements.txt`
</artifacts_this_phase_produces>

<must_haves>
truths:
  - POST /api/ingest validates the URL, persists a queued job with a UUID id, and enqueues ingest_repo
  - Invalid or non-github.com URLs return 400 with no side effects
  - ingest_repo transitions through all six states and to failed on error, always cleaning up the temp clone
  - Completion logs file_count and elapsed_ms; each transition publishes a secret-free event to ingest:progress:{job_id}
artifacts:
  - backend/app/models/ingestion.py
  - backend/app/routers/ingestion.py
  - backend/app/workers/ingestion.py
  - backend/alembic/versions/0002_ingestion_jobs.py
  - backend/tests/conftest.py
  - backend/tests/test_ingestion.py
</must_haves>

<output>
Create `.planning/phases/02-ingestion-pipeline/02-01-SUMMARY.md` when done, following the summary template. Record the job table schema, the ingest_repo pipeline contract (what it calls in each stage), the progress event JSON shape, and the SSRF/size/secret controls so downstream plans can rely on them.
</output>
