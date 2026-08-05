import asyncio
from contextlib import asynccontextmanager

import redis.asyncio
import sentry_sdk
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from neo4j import AsyncGraphDatabase
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.config import get_settings
from app.logging_config import configure_logging
from app.routers import auth, github_oauth, graph, ingestion, pr_review, search

configure_logging()

# No-op until SENTRY_DSN is set (free tier at sentry.io, no card required).
if get_settings().sentry_dsn:
    sentry_sdk.init(dsn=get_settings().sentry_dsn, traces_sample_rate=0.1, send_default_pii=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    neo4j_driver = AsyncGraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )
    redis_client = redis.asyncio.from_url(settings.redis_url, decode_responses=True)

    app.state.engine = engine
    app.state.session_maker = session_maker
    app.state.neo4j_driver = neo4j_driver
    app.state.redis_client = redis_client
    # In-process ingestion tasks (see app.services.background_tasks) —
    # tracked here so a running task can't be garbage-collected mid-flight.
    app.state.background_tasks = set()

    yield

    # Best-effort: let in-flight ingestions finish rather than abandoning
    # them outright on shutdown. Not a hard guarantee (a hard container
    # kill still cuts them off) — acceptable at this scope.
    if app.state.background_tasks:
        await asyncio.gather(*app.state.background_tasks, return_exceptions=True)

    await engine.dispose()
    await neo4j_driver.close()
    await redis_client.aclose()


app = FastAPI(title="CodeIntelli API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(github_oauth.router)
app.include_router(ingestion.router)
app.include_router(graph.router)
app.include_router(pr_review.router)
app.include_router(search.router)

# Self-contained — no external account needed, unlike Sentry/email. Exposes
# request counts/latencies/in-progress gauges at /metrics for any Prometheus-
# compatible scraper (self-hosted or a managed one) to pull.
Instrumentator().instrument(app).expose(app)


@app.get("/health")
async def health():
    postgres_ok = False
    neo4j_ok = False
    redis_ok = False

    try:
        async with app.state.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        postgres_ok = True
    except Exception:
        pass

    try:
        async with app.state.neo4j_driver.session() as session:
            await session.run("RETURN 1")
        neo4j_ok = True
    except Exception:
        pass

    try:
        await app.state.redis_client.ping()
        redis_ok = True
    except Exception:
        pass

    all_healthy = postgres_ok and neo4j_ok and redis_ok
    status_code = 200 if all_healthy else 503
    body = {
        "status": "healthy" if all_healthy else "unhealthy",
        "postgres": postgres_ok,
        "neo4j": neo4j_ok,
        "redis": redis_ok,
    }

    return JSONResponse(content=body, status_code=status_code)
