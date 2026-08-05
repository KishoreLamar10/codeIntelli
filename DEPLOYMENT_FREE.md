# Deploying CodeIntelli for free (Render + Upstash + Neo4j AuraDB + Supabase)

Four accounts, all with genuinely free tiers and no card required at
signup (verify that's still true when you sign up — free-tier terms
change). This works now specifically because ingestion runs as an
in-process background task, not a separate ARQ worker — Render's free
tier has no free background-worker plan, which was the actual blocker
before.

None of this can be done for you from here — it needs your own accounts
and dashboard access on all four platforms. This is the exact sequence.

## What you're trading for "free"

- **Neo4j AuraDB Free**: pauses after a few days of inactivity (resume
  manually from the console) and caps total nodes/relationships — fine for
  a portfolio demo, not for a large ingested repo. Check current limits at
  signup, they change.
- **Supabase free tier**: the project pauses after ~1 week of no activity;
  visiting the dashboard or hitting the API resumes it.
- **Upstash free tier**: 10,000 commands/day, 256MB. Every rate-limit
  check, session lookup, and progress-publish is one command — plenty for
  a handful of demo users, not for real traffic.
- **Render free web service**: sleeps after 15 minutes idle, ~30-60s cold
  start on the next request. An ingestion in flight when the platform
  decides to sleep the instance would be interrupted — acceptable for a
  demo, not for production reliability.

## 0. Prerequisites

- Real `GEMINI_API_KEY` and `VOYAGE_API_KEY` (same ones used locally).
- A generated `JWT_SECRET` — never reuse the local dev one:
  ```
  python -c "import secrets; print(secrets.token_hex(32))"
  ```
- This repo pushed to GitHub (already done).

## 1. Supabase — Postgres + pgvector

1. Sign up at supabase.com → New Project. Pick a strong database password
   when prompted (this is separate from your Supabase login).
2. Project Settings → Database → Connection string → copy the **URI**
   under "Direct connection", not the "Transaction" pooler mode. asyncpg
   (this app's Postgres driver) uses prepared statements by default, which
   break under PgBouncer's transaction-pooling mode — the direct
   connection avoids that entirely, and this app's traffic is low enough
   that it doesn't need connection pooling on top.
3. Convert it to this app's format (Supabase gives you `postgresql://`,
   this app needs the `+asyncpg` driver marker):
   ```
   DATABASE_URL=postgresql+asyncpg://postgres:<password>@db.<project-ref>.supabase.co:5432/postgres
   ```
4. You do **not** need to manually enable the `vector` extension — this
   app's first Alembic migration runs `CREATE EXTENSION IF NOT EXISTS
   vector` automatically on first boot (same as it does locally). If you
   want to sanity-check it's available first: Database → Extensions →
   search "vector" in the Supabase dashboard.

## 2. Neo4j AuraDB Free — the graph store

1. Sign up at console.neo4j.io → New Instance → **AuraDB Free**.
2. AuraDB shows you a generated password **exactly once** at creation —
   save it immediately (a `.txt` download is offered; keep it).
3. Copy the connection URI — it looks like
   `neo4j+s://<id>.databases.neo4j.io` (note `neo4j+s://`, not `bolt://`;
   the driver this app uses respects whatever scheme you give it, so no
   code change is needed either way).
   ```
   NEO4J_URI=neo4j+s://<id>.databases.neo4j.io
   NEO4J_USER=neo4j
   NEO4J_PASSWORD=<the generated password>
   ```
4. This app doesn't call any APOC procedures (confirmed by checking — no
   `apoc.*` calls anywhere in the Cypher), so AuraDB Free's restricted
   APOC subset (vs. self-hosted Neo4j's full plugin) doesn't matter here.
5. If the instance auto-pauses from inactivity, resume it from the Aura
   console before testing — a paused instance will fail this app's
   `/health` check and any graph/search/ingest request until resumed.

## 3. Upstash — Redis

1. Sign up at upstash.com → Create Database → Redis. Choose "Regional"
   and pick a region close to wherever you deploy Render (lower latency)
   unless you're unsure, in which case "Global" is a safe default.
2. Copy the **Redis connection string** (TCP/Redis-protocol URL, the one
   starting `rediss://` — not the REST API URL; this app uses `redis.asyncio`,
   a real Redis-protocol client, not Upstash's REST SDK).
   ```
   REDIS_URL=rediss://default:<password>@<endpoint>:<port>
   ```
   TLS (`rediss://`) is required and works out of the box — `redis.asyncio.from_url()`
   handles it with no extra config.

## 4. Render — backend (web service)

1. Sign up at render.com → New → Web Service → connect this GitHub repo.
2. Root Directory: `backend`. Render auto-detects `backend/Dockerfile` —
   no build command needed, it's a Docker deploy.
3. Health Check Path: `/health`.
4. Environment variables:
   ```
   DATABASE_URL=<from step 1>
   NEO4J_URI=<from step 2>
   NEO4J_USER=neo4j
   NEO4J_PASSWORD=<from step 2>
   REDIS_URL=<from step 3>
   JWT_SECRET=<generated in step 0>
   GEMINI_API_KEY=<real key>
   GEMINI_MODEL=gemini-2.5-flash
   VOYAGE_API_KEY=<real key>
   COOKIE_SECURE=true
   ALLOWED_ORIGINS=<filled in after step 5, once the frontend domain exists>
   FRONTEND_URL=<same as ALLOWED_ORIGINS>
   RESEND_API_KEY=<optional>
   SENTRY_DSN=<optional>
   GITHUB_OAUTH_CLIENT_ID=<optional, see DEPLOYMENT.md's "GitHub account linking" section>
   GITHUB_OAUTH_CLIENT_SECRET=<optional>
   ENCRYPTION_KEY=<optional, required alongside the two above>
   ```
   Render sets `$PORT` automatically; `backend/Dockerfile`'s CMD already
   reads it (`--port ${PORT:-8000}`) — no changes needed there.
5. Deploy. Render assigns a public `https://<name>.onrender.com` domain
   automatically (Settings → you'll see it once deployed) — you'll need
   this for the frontend's `VITE_API_URL` and for `ALLOWED_ORIGINS`.
6. First boot runs `alembic upgrade head` before serving (same
   `backend/Dockerfile` CMD as any other deploy target), so schema + the
   pgvector extension get created automatically.

## 5. Render — frontend (static site)

Keeping this on Render too (rather than Vercel) means one dashboard for
everything — either works equally well for free static hosting, this is
just the simpler path.

1. New → Static Site → same GitHub repo.
2. Root Directory: `frontend`.
3. Build Command: `npm install && npm run build`
4. Publish Directory: `dist`
5. Environment Variables → add `VITE_API_URL=<the backend's onrender.com domain from step 4>`.
   This is a **build-time** variable — Vite inlines it into the JS bundle,
   so it must be set before the first build, and a later change needs a
   redeploy (not just a restart) to take effect.
6. Add a Redirect/Rewrite rule: source `/*`, destination `/index.html`,
   action **Rewrite**. Without this, refreshing on `/graph` or any
   client-side route 404s — Render's static hosting doesn't know about
   React Router's routes unless told to fall back to `index.html`.
   (`frontend/Dockerfile.prod`'s nginx config does the equivalent for the
   Railway path; Render's static-site hosting doesn't use Docker at all,
   so that Dockerfile isn't involved here.)
7. Deploy. Render assigns a public domain — this is the real app URL.

## 6. Close the loop: CORS

Back on the **backend** service, set:
```
ALLOWED_ORIGINS=<the frontend's onrender.com domain from step 5>
FRONTEND_URL=<same value>
```
Redeploy the backend. Without this, the browser blocks every API call
from the deployed frontend with a CORS error.

## 7. Smoke test

```
curl https://<backend>.onrender.com/health
# {"status":"healthy","postgres":true,"neo4j":true,"redis":true}
```
First request after any idle period takes 30-60s (cold start) — this is
expected on Render's free tier, not a bug.

Then open the frontend URL, register an account (check email verification
either arrives via Resend or appears in Render's backend logs if
`RESEND_API_KEY` is unset), and ingest a small public repo end-to-end.

## GitHub account linking (optional)

Same as the Railway guide's version of this section, with one difference:
the OAuth App's Authorization callback URL must point at Render's backend
domain instead:
```
<backend>.onrender.com/api/auth/github/callback
```
See `DEPLOYMENT.md`'s "GitHub account linking" section for the full steps
(they're otherwise identical).

## What this does not cover

- **Voyage AI's free tier (3 RPM / 10K TPM)** still applies — upgrading is
  a billing decision only you can make at dash.voyageai.com.
- **Waking up a paused/sleeping service** — if you come back after a few
  days idle and something 503s or times out, check the Neo4j Aura console
  (may need manual resume) and just retry the request once (Render/Supabase
  wake on the first hit, that request just eats the cold-start latency).
- **Custom domains** — all three platforms support them on free tiers, not
  covered here since it's optional.
