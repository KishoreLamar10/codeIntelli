---
phase: 02-ingestion-pipeline
plan: 05
type: execute
wave: 3
depends_on: ["02-01", "02-03", "02-04"]
files_modified:
  - backend/app/routers/ingestion.py
  - backend/tests/test_sse.py
  - frontend/src/hooks/useIngestionProgress.ts
  - frontend/src/components/IngestionForm.tsx
  - frontend/src/components/IngestionProgress.tsx
  - frontend/src/App.tsx
  - frontend/package.json
autonomous: true
requirements: [INGEST-09, INGEST-10]

must_haves:
  truths:
    - "GET /api/ingest/{job_id}/progress streams Server-Sent Events forwarded from the Redis channel ingest:progress:{job_id}"
    - "The SSE stream closes when a published event has step complete or failed"
    - "The frontend form posts a GitHub URL to /api/ingest and surfaces the exact API error message on rejection"
    - "The progress component renders a live step label, a real files_done/files_total bar, and elapsed time — all sourced from the SSE stream"
    - "Before a job starts, the progress area shows a real empty state (icon + headline + CTA), never blank space"
  artifacts:
    - backend/app/routers/ingestion.py
    - frontend/src/hooks/useIngestionProgress.ts
    - frontend/src/components/IngestionForm.tsx
    - frontend/src/components/IngestionProgress.tsx
    - backend/tests/test_sse.py
  key_links:
    - "SSE endpoint subscribes to the same ingest:progress:{job_id} channel the worker publishes to (Plan 01)"
    - "The frontend hook uses @microsoft/fetch-event-source with an AbortController, closing on complete/failed"
    - "IngestionForm -> onJobStarted(jobId) -> IngestionProgress(jobId) wires submission to live progress in App.tsx"
---

<objective>
Close the ingestion loop end to end: a FastAPI SSE endpoint that relays Redis progress events to the browser, and the React form + progress components that let a user paste a GitHub URL and watch real, backend-sourced progress (step label, file counts, elapsed time) stream live.

Purpose: This is where the whole pipeline becomes visible. Every number shown comes from the worker's real progress events — no fake percentages, no placeholder text. It depends on Plans 01/03/04 so the streamed progress reflects a real clone -> parse -> graph -> embed run.
Output: `GET /api/ingest/{job_id}/progress` (SSE) plus `IngestionForm`, `IngestionProgress`, and the `useIngestionProgress` hook, wired into App.tsx alongside the existing health panel.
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
@backend/app/routers/ingestion.py
@backend/app/db/redis.py
@backend/app/main.py
@frontend/src/App.tsx
@frontend/package.json
</context>

<tasks>

<task type="auto">
  <name>Task 1: SSE progress endpoint relaying Redis pub/sub events</name>
  <files>backend/app/routers/ingestion.py, backend/tests/test_sse.py</files>
  <read_first>.planning/phases/02-ingestion-pipeline/02-RESEARCH.md, backend/app/routers/ingestion.py, backend/app/db/redis.py, backend/app/main.py</read_first>
  <action>
    Add the SSE route to the existing `backend/app/routers/ingestion.py` (do not recreate the file — append the endpoint alongside post_ingest / get_ingestion_status from Plan 01).

    Import the built-in SSE types per research: `from fastapi.sse import EventSourceResponse, ServerSentEvent` (if this import path is unavailable in the installed FastAPI, fall back to `sse-starlette` with the same generator shape and note it in the summary).

    Define `async def get_ingestion_progress(job_id: str, request: Request)` bound to `@router.get("/{job_id}/progress", response_class=EventSourceResponse)`. It builds an async generator that: obtains a pubsub from `request.app.state.redis_client.pubsub()`, subscribes to `f"ingest:progress:{job_id}"`, and `async for message in pubsub.listen()` yields `ServerSentEvent(data=message["data"], event="progress", id=job_id)` for `message["type"] == "message"`. Parse the payload JSON and `break` the loop when `step` is `complete` or `failed` (research Pitfall 5 — otherwise the connection hangs open). In a `finally`, unsubscribe and `aclose()` the pubsub. The endpoint forwards only the fields the worker published (step + whitelisted numeric/label fields); it adds nothing sensitive (threat T-02-SSE-LEAK). Note: auth is Phase 3 — this endpoint is intentionally unauthenticated for now, secured only by the UUID job_id namespace.

    Create `backend/tests/test_sse.py` (async integration, needs Redis up). `test_sse_streams_and_closes`: start the SSE request against the app with `httpx.AsyncClient` streaming, publish a sequence of events to `ingest:progress:{job_id}` (parsing, then complete) via a redis client, and assert the client receives the parsing event and the stream ends after the complete event. `test_sse_payload_has_no_secrets`: publish a normal progress event and assert the streamed data contains `step`/`files_done` keys and no `github_url` or token field.
  </action>
  <verify>
    <automated>cd backend && pytest tests/test_sse.py -x -q --tb=short</automated>
  </verify>
  <acceptance_criteria>
    - `pytest tests/test_sse.py -x -q` passes against a running Redis
    - The SSE stream delivers events published to `ingest:progress:{job_id}` and terminates after a `complete` (or `failed`) event
    - Streamed event data contains no `github_url` or token field
    - The route is registered at `GET /api/ingest/{job_id}/progress` (verified via `app.routes`)
  </acceptance_criteria>
  <done>The SSE endpoint relays the worker's Redis progress events to clients and closes cleanly when the job ends.</done>
</task>

<task type="auto">
  <name>Task 2: Frontend ingestion form, SSE hook, live progress component, App wiring</name>
  <files>frontend/package.json, frontend/src/hooks/useIngestionProgress.ts, frontend/src/components/IngestionForm.tsx, frontend/src/components/IngestionProgress.tsx, frontend/src/App.tsx</files>
  <read_first>frontend/src/App.tsx, frontend/package.json, .planning/phases/02-ingestion-pipeline/02-RESEARCH.md, .claude/CLAUDE.md</read_first>
  <action>
    In `frontend/package.json` add `@microsoft/fetch-event-source` to `dependencies` (this is the SSE client that supports custom headers, needed when JWT auth lands in Phase 3; use it now for consistency — never native EventSource per the CLAUDE.md decision).

    Create `frontend/src/hooks/useIngestionProgress.ts` exporting `export interface ProgressEvent { step: 'cloning'|'parsing'|'graphing'|'embedding'|'complete'|'failed'; files_done?: number; files_total?: number; current_file?: string; elapsed_ms?: number; error?: string }` and `export function useIngestionProgress(jobId: string | null): ProgressEvent | null`. Inside a `useEffect` keyed on jobId: return early when jobId is null; create an `AbortController`; call `fetchEventSource(`${API_BASE}/api/ingest/${jobId}/progress`, { signal, onmessage, onerror })` where onmessage `JSON.parse`s `ev.data` into a ProgressEvent and calls `setProgress`, and when the parsed step is `complete` or `failed` it aborts the controller to close the stream; the cleanup function aborts the controller on unmount. Reuse the same `API_BASE` resolution used in App.tsx (`import.meta.env.VITE_API_URL ?? 'http://localhost:8000'`).

    Create `frontend/src/components/IngestionForm.tsx` exporting `export function IngestionForm({ onJobStarted }: { onJobStarted: (jobId: string) => void })`: a controlled text input for the GitHub URL and a submit button. On submit, POST `{ github_url }` to `${API_BASE}/api/ingest`; on a non-ok response, read the JSON `detail` and render it verbatim as an inline error (real API error message — project constraint; requirement UI-05 spirit); on success, call `onJobStarted(data.job_id)`. Use the existing dark theme tokens already present in App.tsx (bg, surface, border, indigo, cyan) for styling — no new palette.

    Create `frontend/src/components/IngestionProgress.tsx` exporting `export function IngestionProgress({ jobId }: { jobId: string | null })`: call `const progress = useIngestionProgress(jobId)`. When `jobId` is null OR no progress has arrived yet with jobId null, render a real empty state — an icon, a headline like "No ingestion running", and a CTA pointing at the form (never blank space or fake data — project constraint / UI-07). When a job is active, render the current step label, a progress bar whose width is `files_total ? files_done/files_total : 0` (show the raw `files_done / files_total` count as text), the `current_file` when present, and elapsed seconds derived from `elapsed_ms`. On step `complete` show a success state with the final file count and elapsed time; on `failed` show the `error` text. Every value shown is from the SSE stream — no invented numbers.

    Modify `frontend/src/App.tsx`: add `const [jobId, setJobId] = useState<string | null>(null)`; render `<IngestionForm onJobStarted={setJobId} />` and `<IngestionProgress jobId={jobId} />` in a new panel beneath the existing Backend Health panel, keeping the current layout and health-check code intact.
  </action>
  <verify>
    <automated>cd frontend && npm install && npm run typecheck && npm run build</automated>
  </verify>
  <acceptance_criteria>
    - `npm run typecheck` (tsc --noEmit) passes with no type errors
    - `npm run build` succeeds
    - `@microsoft/fetch-event-source` is present in `frontend/package.json` dependencies
    - `IngestionProgress` renders a non-empty empty-state (icon + headline + CTA) when `jobId` is null (no blank render path)
    - The hook aborts the SSE connection on unmount and on a `complete`/`failed` event
  </acceptance_criteria>
  <done>The frontend lets a user submit a repo URL, shows real API errors on rejection, and renders live backend-sourced progress with a real empty state.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| Redis pub/sub -> SSE client | Progress payloads are relayed to the browser |
| browser -> POST /api/ingest | User-entered URL crosses to the backend (validated in Plan 01) |
| SSE data -> React render | Streamed strings are rendered in the DOM |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-02-SSE-LEAK | Information Disclosure | get_ingestion_progress | high | mitigate | Endpoint forwards only worker-published whitelisted fields; UUID job_id namespacing prevents cross-job subscription; no github_url or token in the stream |
| T-02-XSS | Tampering | IngestionProgress / IngestionForm render | medium | mitigate | All streamed values rendered through React text binding (no dangerouslySetInnerHTML); numeric fields coerced/guarded before use in bar width |
| T-02-SSE-DOS | Denial of Service | SSE generator + hook | medium | mitigate | Server breaks the loop on complete/failed; client AbortController closes on unmount and on terminal step, preventing dangling connections |
| T-02-ENUM | Information Disclosure | progress subscription | low | mitigate | Subscription channel is keyed by the unguessable UUID job_id (from Plan 01) |
</threat_model>

<verification>
- `cd backend && pytest tests/test_sse.py -x -q --tb=short` is green against a running Redis
- `cd frontend && npm run typecheck && npm run build` both succeed
- <human-check> (end-of-phase, Docker up): open the app, paste a small public GitHub URL, submit, and confirm the progress bar advances through cloning -> parsing -> graphing -> embedding -> complete with a real file count and elapsed time — the bar must reflect backend data, not a fake animation </human-check>
- <human-check> (end-of-phase): run `docker compose logs worker` after an ingestion and confirm a line containing `file_count` and `elapsed_ms` is present (INGEST-11) </human-check>
</verification>

<success_criteria>
- INGEST-09 (Redis pub/sub progress relayed via SSE) and INGEST-10 (frontend live progress bar with real step label and file count sourced from the backend) are demonstrated by tests and the end-of-phase human check
- No fake data or blank states in the ingestion UI; no HIGH threat left unmitigated
</success_criteria>

<artifacts_this_phase_produces>
New symbols created by this plan:
- `backend/app/routers/ingestion.py` (modified) — async def get_ingestion_progress
- `backend/tests/test_sse.py`
- `frontend/src/hooks/useIngestionProgress.ts` — interface ProgressEvent, function useIngestionProgress
- `frontend/src/components/IngestionForm.tsx` — function IngestionForm
- `frontend/src/components/IngestionProgress.tsx` — function IngestionProgress
Modified: `frontend/src/App.tsx` (renders form + progress), `frontend/package.json` (@microsoft/fetch-event-source)
</artifacts_this_phase_produces>

<must_haves>
truths:
  - GET /api/ingest/{job_id}/progress streams Redis progress events as SSE and closes on complete/failed
  - The frontend form posts to /api/ingest and shows the exact API error on rejection
  - IngestionProgress renders live step label, real files_done/files_total, and elapsed time from the stream
  - A real empty state shows before any job starts
artifacts:
  - backend/app/routers/ingestion.py
  - frontend/src/hooks/useIngestionProgress.ts
  - frontend/src/components/IngestionForm.tsx
  - frontend/src/components/IngestionProgress.tsx
  - backend/tests/test_sse.py
</must_haves>

<output>
Create `.planning/phases/02-ingestion-pipeline/02-05-SUMMARY.md` when done. Record the SSE event contract, the channel name, the frontend component props, and the end-of-phase manual verification results.
</output>
