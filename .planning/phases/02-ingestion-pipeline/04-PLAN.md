---
phase: 02-ingestion-pipeline
plan: 04
type: execute
wave: 2
depends_on: ["02-01", "02-02"]
files_modified:
  - backend/app/services/embedding_writer.py
  - backend/app/db/postgres.py
  - backend/alembic/versions/0003_code_embeddings.py
  - backend/tests/test_embeddings.py
autonomous: true
requirements: [SRCH-01, SRCH-02]

must_haves:
  truths:
    - "embed_and_store calls voyage-code-3 with output_dimension=1024 and stores each symbol as a Vector(1024) row in code_embeddings"
    - "The code_embeddings table and its HNSW cosine index exist after migration 0003 runs"
    - "A missing VOYAGE_API_KEY skips embedding with a logged warning and the job still completes"
    - "Embedding calls batch at 128 texts with a short throttle between batches"
  artifacts:
    - backend/app/services/embedding_writer.py
    - backend/alembic/versions/0003_code_embeddings.py
    - backend/tests/test_embeddings.py
  key_links:
    - "Consumes ParsedFile symbols (source_snippet) from parse_repository (Plan 02)"
    - "code_embeddings.job_id is a foreign key to ingestion_jobs.id (migration 0002 from Plan 01)"
    - "asyncpg needs register_vector_async on connect so Vector round-trips correctly"
---

<objective>
Generate real voyage-code-3 embeddings for every extracted function and class during ingestion and store them in a pgvector `code_embeddings` table with an HNSW cosine index. This is the write-side groundwork the Phase 6 semantic search (SRCH-01 embeddings, SRCH-02 HNSW index) reads at query time, produced here as part of the Phase 2 ingestion goal.

Purpose: The ROADMAP Phase 2 goal explicitly includes "generates voyage-code-3 embeddings to pgvector." Doing it inside ingestion means every ingested symbol is immediately searchable later. This plan owns the embedding client integration, the pgvector schema + index, and the asyncpg vector codec registration.
Output: `embed_and_store(session_maker, api_key, job_id, parsed_files)` writes Vector(1024) rows; the HNSW index makes them queryable in Phase 6.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/phases/02-ingestion-pipeline/02-RESEARCH.md
@.claude/CLAUDE.md
@backend/app/db/postgres.py
@backend/app/config.py
@backend/app/models/ingestion.py
@backend/app/services/ast_parser.py
@backend/alembic/versions/0001_enable_pgvector.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: code_embeddings model, migration 0003 with HNSW index, and asyncpg vector codec</name>
  <files>backend/alembic/versions/0003_code_embeddings.py, backend/app/db/postgres.py, backend/app/services/embedding_writer.py</files>
  <read_first>.planning/phases/02-ingestion-pipeline/02-RESEARCH.md, backend/alembic/versions/0001_enable_pgvector.py, backend/app/db/postgres.py, backend/app/models/ingestion.py</read_first>
  <action>
    In `backend/app/services/embedding_writer.py` define `class CodeEmbedding(Base)` (import `Base` from `app.models`) with `__tablename__ = "code_embeddings"` and columns: `id` Integer primary key autoincrement, `fqn` String unique not null, `file_path` String not null, `chunk_text` Text not null, `embedding` `Vector(1024)` not null (import `Vector` from `pgvector.sqlalchemy`), `job_id` String ForeignKey `ingestion_jobs.id` not null.

    Create `backend/alembic/versions/0003_code_embeddings.py` with `revision = "0003_code_embeddings"` and `down_revision = "0002_ingestion_jobs"`. `upgrade()` runs `op.create_table("code_embeddings", ...)` with the columns above (`embedding` uses `Vector(1024)` from `pgvector.sqlalchemy`; `job_id` is `sa.String` with a `sa.ForeignKey("ingestion_jobs.id")`). Then create the HNSW index with raw DDL via `op.execute` (NOT `op.create_index` — research Pitfall 8): `CREATE INDEX IF NOT EXISTS idx_code_embeddings_hnsw ON code_embeddings USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)`. `downgrade()` drops the index then the table.

    In `backend/app/db/postgres.py` register the pgvector codec so asyncpg can encode/decode the vector type (research Pitfall 6): add a `@event.listens_for(engine.sync_engine, "connect")` listener that runs `register_vector_async` on the raw connection (import from `pgvector.asyncpg`/`pgvector.psycopg` per the installed package; verify the correct import at implementation time and use `dbapi_connection.run_async(...)` for the async driver). This must not change the existing engine/session_maker exports.
  </action>
  <verify>
    <automated>cd backend && python -c "from app.services.embedding_writer import CodeEmbedding; assert CodeEmbedding.__tablename__=='code_embeddings'; assert CodeEmbedding.__table__.c.embedding.type.dim == 1024"</automated>
  </verify>
  <acceptance_criteria>
    - `CodeEmbedding.__table__.c.embedding` is a `Vector` column with dimension 1024
    - `backend/alembic/versions/0003_code_embeddings.py` sets `down_revision = "0002_ingestion_jobs"` and creates the HNSW index via `op.execute` raw DDL (not op.create_index)
    - With Docker Postgres up, `alembic upgrade head` creates `code_embeddings` and `idx_code_embeddings_hnsw`; `alembic downgrade -1` removes both
    - `backend/app/db/postgres.py` still exports `engine` and `async_session_maker` unchanged
  </acceptance_criteria>
  <done>The pgvector schema, HNSW cosine index, ORM model, and asyncpg vector codec registration are all in place.</done>
</task>

<task type="auto">
  <name>Task 2: embed_and_store — voyage-code-3 batched embeddings with graceful key-missing skip</name>
  <files>backend/app/services/embedding_writer.py, backend/tests/test_embeddings.py</files>
  <read_first>.planning/phases/02-ingestion-pipeline/02-RESEARCH.md, backend/app/services/ast_parser.py, backend/app/config.py</read_first>
  <action>
    Add to `backend/app/services/embedding_writer.py`: `EMBED_MODEL = "voyage-code-3"`, `EMBED_DIM = 1024`, `BATCH_SIZE = 128`, and `class EmbeddingWriter` plus a module-level entry point.

    Define `def _build_chunk_text(file_path, symbol) -> str` returning `f"{file_path}\n{symbol.fqn}\n{symbol.source_snippet[:512]}"` — the text voyage-code-3 embeds.

    Define `async def embed_and_store(session_maker, api_key: Optional[str], job_id: str, parsed_files: list) -> int` (module-level; ingest_repo calls this). It: (1) flattens every function/class symbol from parsed_files into (fqn, file_path, chunk_text) tuples; (2) if `api_key` is falsy, logs `warning("VOYAGE_API_KEY missing — skipping embeddings for job %s", job_id)` and returns 0 so the job still completes (research Environment Availability fallback; requirement-safe degradation); (3) otherwise creates `voyageai.AsyncClient(api_key=api_key)` and embeds in slices of BATCH_SIZE via `await client.embed(texts=batch, model=EMBED_MODEL, input_type="document", output_dimension=EMBED_DIM)`, awaiting `asyncio.sleep(0.1)` between batches as a conservative throttle; (4) upserts each row into code_embeddings via the async session using parameterized inserts (ON CONFLICT (fqn) DO UPDATE so re-ingestion refreshes rather than duplicates); returns the count written. The VOYAGE_API_KEY value is never logged (threat T-02-KEY).

    Create `backend/tests/test_embeddings.py`. Include a pure-unit `test_build_chunk_text` (asserts the three-line format and 512-char snippet cap) and `test_missing_key_skips` (embed_and_store with api_key=None returns 0 and logs a warning, no network). Add `test_embedding_shape_stored` (monkeypatch a fake AsyncClient whose `embed` returns deterministic 1024-length vectors; run embed_and_store against a small ParsedFile fixture using the `async_session` fixture; assert a stored row's embedding has length 1024 and its fqn matches — integration, needs Docker Postgres). Mark the DB-backed test so it can be selected/deselected.
  </action>
  <verify>
    <automated>cd backend && pytest tests/test_embeddings.py -x -q -k "chunk_text or missing_key" --tb=short</automated>
  </verify>
  <acceptance_criteria>
    - `pytest tests/test_embeddings.py -x -q -k "chunk_text or missing_key"` passes with no network access
    - `embed_and_store(..., api_key=None, ...)` returns 0 and logs a warning; the job is not failed by a missing key
    - With the fake client + Docker Postgres, a stored embedding row has length 1024 and the expected fqn
    - The VOYAGE_API_KEY value never appears in logs or exceptions
  </acceptance_criteria>
  <done>embed_and_store produces voyage-code-3 1024-dim embeddings in batches, stores them idempotently in pgvector, and degrades gracefully when the API key is absent.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| backend -> Voyage AI API | Source snippets are sent to an external embedding API with a secret key |
| symbol data -> code_embeddings insert | Parsed text is written to PostgreSQL |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-02-KEY | Information Disclosure | voyageai.AsyncClient init / logs | high | mitigate | VOYAGE_API_KEY read from settings only; never logged or included in exceptions; missing key skips embedding with a generic warning |
| T-02-PGVEC | Tampering | code_embeddings insert | medium | mitigate | Parameterized inserts / bound params only; no string-built SQL; ON CONFLICT upsert keyed on unique fqn |
| T-02-EMBED-DOS | Denial of Service | embed_and_store batching | low | mitigate | Batches capped at 128 texts with asyncio.sleep(0.1) throttle; voyageai client has built-in retry on rate limits |
| T-02-SC | Tampering | voyageai / pgvector dependencies | high | mitigate | voyageai==0.5.0 and pgvector added and audited in Plan 01 (RESEARCH.md audit — Anthropic's official embedding partner); no install task here |
</threat_model>

<verification>
- `cd backend && pytest tests/test_embeddings.py -x -q -k "chunk_text or missing_key" --tb=short` is green offline
- With Docker up and a set VOYAGE_API_KEY: `alembic upgrade head` then a real ingestion writes rows into code_embeddings with 1024-dim vectors
- `python -c "from app.services.embedding_writer import embed_and_store, CodeEmbedding, EMBED_MODEL; assert EMBED_MODEL=='voyage-code-3'"`
</verification>

<success_criteria>
- SRCH-01 (functions/classes embedded with voyage-code-3, not Claude) and SRCH-02 (pgvector HNSW index m=16, ef_construction=64) groundwork is delivered and verified during ingestion
- Missing-key degradation keeps ingestion completing; no HIGH threat left unmitigated
</success_criteria>

<artifacts_this_phase_produces>
New symbols created by this plan:
- `backend/app/services/embedding_writer.py` — EMBED_MODEL, EMBED_DIM, BATCH_SIZE, class CodeEmbedding, class EmbeddingWriter, def _build_chunk_text, async def embed_and_store
- `backend/alembic/versions/0003_code_embeddings.py` — upgrade, downgrade
- `backend/tests/test_embeddings.py`
Modified: `backend/app/db/postgres.py` (register_vector_async connect listener)
</artifacts_this_phase_produces>

<must_haves>
truths:
  - embed_and_store embeds with voyage-code-3 at output_dimension=1024 and stores Vector(1024) rows
  - code_embeddings table + HNSW cosine index exist after migration 0003
  - Missing VOYAGE_API_KEY skips embedding with a warning; the job still completes
  - Embedding runs in batches of 128 with a throttle
artifacts:
  - backend/app/services/embedding_writer.py
  - backend/alembic/versions/0003_code_embeddings.py
  - backend/tests/test_embeddings.py
</must_haves>

<output>
Create `.planning/phases/02-ingestion-pipeline/02-04-SUMMARY.md` when done. Record the code_embeddings schema, the chunk-text format, the batch/throttle parameters, and the missing-key behavior so Phase 6 search consumes the vectors correctly.
</output>
