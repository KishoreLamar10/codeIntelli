# Deploying CodeIntelli to Railway

This stack has five moving parts — Postgres+pgvector, Neo4j, Redis, the FastAPI
backend, the ARQ worker — plus the React frontend. Railway hosts all six as
separate services inside one project. Redis and (optionally) Postgres can use
Railway's managed plugins; Postgres needs the `pgvector` extension though, which
Railway's stock Postgres image doesn't ship, so this guide deploys it (and
Neo4j, which Railway has no managed offering for at all) as plain Docker-image
services instead.

None of this can be done for you from here — it needs your own Railway
account, billing, and dashboard access. This is the exact sequence to follow.

## 0. Prerequisites

- A Railway account (https://railway.app) with billing set up (all of Postgres,
  Neo4j, and Redis need persistent volumes, which requires a paid plan).
- This repo pushed to GitHub — Railway deploys from a GitHub repo, not a local
  directory.
- Real `GEMINI_API_KEY` and `VOYAGE_API_KEY` values (same ones used locally).
- A generated `JWT_SECRET` — never reuse the local dev one:
  ```
  python -c "import secrets; print(secrets.token_hex(32))"
  ```

## 1. Create the project and the two Docker-image data services

In the Railway dashboard: **New Project → Empty Project**.

**Postgres (with pgvector):**
- Add Service → Docker Image → `pgvector/pgvector:pg16`
- Add a volume mounted at `/var/lib/postgresql/data`
- Variables: `POSTGRES_USER`, `POSTGRES_PASSWORD` (generate a strong one),
  `POSTGRES_DB=codeintelli`
- Name the service `postgres` — the backend/worker will reach it at
  `postgres.railway.internal:5432` (Railway's private DNS uses the service name)
- Do **not** expose this publicly.

**Neo4j:**
- Add Service → Docker Image → `neo4j:5-community`
- Add a volume mounted at `/data`
- Variables (same as `docker-compose.yml`'s neo4j service):
  ```
  NEO4J_AUTH=neo4j/<a strong password>
  NEO4J_PLUGINS=["apoc"]
  NEO4J_server_memory_heap_initial__size=2G
  NEO4J_server_memory_heap_max__size=2G
  NEO4J_server_memory_pagecache_size=1G
  ```
- Name the service `neo4j` — reachable at `neo4j.railway.internal:7687`
- Do **not** expose this publicly (the Neo4j Browser UI needs auth anyway, and
  this project has no reason to expose it).

**Redis:**
- Add Service → Database → Redis (Railway's managed plugin — no pgvector-style
  extension issue here, so the native offering is simpler than a raw image)
- Name it `redis` — Railway auto-populates a `REDIS_URL` variable on it;
  reference it from other services as `${{redis.REDIS_URL}}`

## 2. Backend service

- Add Service → GitHub Repo → this repo
- Settings → root directory: `backend`
- Railway auto-detects `backend/railway.toml` (Dockerfile build, `/health`
  healthcheck). No further build config needed.
- Variables:
  ```
  DATABASE_URL=postgresql+asyncpg://<POSTGRES_USER>:<POSTGRES_PASSWORD>@postgres.railway.internal:5432/codeintelli
  NEO4J_URI=bolt://neo4j.railway.internal:7687
  NEO4J_USER=neo4j
  NEO4J_PASSWORD=<the Neo4j password from step 1>
  REDIS_URL=${{redis.REDIS_URL}}
  JWT_SECRET=<the generated secret from step 0>
  GEMINI_API_KEY=<real key>
  GEMINI_MODEL=gemini-2.5-flash
  VOYAGE_API_KEY=<real key>
  COOKIE_SECURE=true
  ALLOWED_ORIGINS=<filled in after step 4, once the frontend domain exists>
  FRONTEND_URL=<same as ALLOWED_ORIGINS — used to build verification/reset email links>
  RESEND_API_KEY=<optional — leave unset and the app logs email content instead of sending it>
  SENTRY_DSN=<optional — leave unset and error tracking is a no-op>
  GITHUB_OAUTH_CLIENT_ID=<optional — see "GitHub account linking" below>
  GITHUB_OAUTH_CLIENT_SECRET=<optional>
  ENCRYPTION_KEY=<optional, required alongside the two above — generate via:
    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">
  ```
- Settings → Networking → Generate Domain (public HTTPS URL — you'll need this
  for the frontend's `VITE_API_URL` and for `ALLOWED_ORIGINS`).
- Deploy. The container runs `alembic upgrade head` before starting uvicorn
  (see `backend/Dockerfile`'s default CMD), so schema + the pgvector extension
  are created automatically on first boot.

## 3. Worker service

- Add Service → GitHub Repo → this repo again (same repo, second service)
- Settings → root directory: `backend` (same directory as the backend service —
  this is the normal Railway pattern for a web+worker pair sharing one image)
- Settings → Deploy → **Start Command override**:
  `arq app.workers.ingestion.WorkerSettings`
- Settings → Deploy → **remove/disable the healthcheck path** — `backend/railway.toml`
  sets `/health` for the web service, but the worker has no HTTP server at all;
  leaving the healthcheck on will make Railway restart-loop it.
- Same environment variables as the backend service (copy them over, or use
  Railway's "reference variables from another service" feature) — the worker
  needs `DATABASE_URL`, `NEO4J_URI`/`NEO4J_USER`/`NEO4J_PASSWORD`, `REDIS_URL`,
  `GEMINI_API_KEY` is not needed here (that's PR review, which runs in the
  request path, not the worker) but `VOYAGE_API_KEY` is (embeddings run in the
  ingestion worker).
- No public domain needed — this service only talks to Redis/Postgres/Neo4j.

## 4. Frontend service

- Add Service → GitHub Repo → this repo (third service)
- Settings → root directory: `frontend`
- Railway auto-detects `frontend/railway.toml` (`Dockerfile.prod`, multi-stage
  node build → nginx).
- Variables:
  ```
  VITE_API_URL=<the backend's public domain from step 2, e.g. https://codeintelli-backend-production.up.railway.app>
  ```
  This is a **build-time** variable — Vite inlines it into the JS bundle, so
  it must be set before the first deploy, and the service needs a redeploy
  (not just a restart) if it ever changes.
- Settings → Networking → Generate Domain — this is the real app URL.

## 5. Close the loop: CORS

Go back to the **backend** service and set:
```
ALLOWED_ORIGINS=<the frontend's public domain from step 4>
```
Redeploy the backend. Without this, the browser will block every API call
from the deployed frontend with a CORS error (the backend defaults to
allowing only `http://localhost:5173`, per `backend/app/config.py`).

## 6. Smoke test

```
curl https://<backend-domain>/health
# {"status":"healthy","postgres":true,"neo4j":true,"redis":true}
```

Then open the frontend URL, register an account, and ingest a small public
repo end-to-end (same golden path as the local walkthrough in `README.md`).

## GitHub account linking (optional)

Without this, ingestion only works on public repos, using this deployment's
single shared `GITHUB_TOKEN`. To let each user link their own GitHub account
and ingest their own private repos:

1. On GitHub: Settings → Developer settings → OAuth Apps → New OAuth App.
   - Homepage URL: the frontend's public domain.
   - Authorization callback URL: `<backend public domain>/api/auth/github/callback`
     — must match exactly, including no trailing slash.
2. Set `GITHUB_OAUTH_CLIENT_ID`, `GITHUB_OAUTH_CLIENT_SECRET`, and
   `ENCRYPTION_KEY` on the **backend** service (see step 2's variable list).
   All three must be set together — any missing one and the feature 501s.
3. Redeploy the backend. A "Connect GitHub" button appears on the dashboard
   once a user is logged in.

The linked token is encrypted at rest (Fernet, via `ENCRYPTION_KEY`) in the
`users` table, never logged, and preferred over the shared `GITHUB_TOKEN`
whenever a linked user starts an ingestion.

## 7. Scaling

The backend and worker keep no request-path state in process memory — auth
(JWT + Redis-tracked sessions), rate limits/quotas, login lockout, and the
graph query cache all live in Postgres/Redis/Neo4j, not in a Python
dict — so both scale horizontally without any code changes:

- **Backend**: set `UVICORN_WORKERS=<N>` on the backend service to run N
  uvicorn worker processes inside one container (`backend/Dockerfile`'s CMD
  reads this, defaulting to 1). For multiple *containers* instead, Railway's
  "Replicas" setting under the service's Deploy settings does this without
  touching the Dockerfile at all.
- **Worker**: ARQ dequeues jobs atomically from Redis, so running more
  instances of the worker service (Railway Replicas, or locally
  `docker compose up --scale worker=3`) is safe — jobs are never
  double-processed.
- **Neither of these matters until there's real concurrent load** — for a
  portfolio-scope deployment, the defaults (1 backend worker, 1 ARQ worker)
  are fine as-is.

## What this does not cover

- **Voyage AI's free tier (3 RPM / 10K TPM)** still applies in production —
  upgrading that tier is a billing decision only you can make on
  https://dash.voyageai.com.
- **P4.1 (per-user GitHub OAuth) and P4.2 (ToS/privacy policy)** are product
  features, not deployment config, and aren't addressed by this guide.
- **Custom domains** — Railway's generated `*.up.railway.app` domains already
  have TLS; adding your own domain is an extra (optional) step in each
  service's Networking settings, not required for this to work.
