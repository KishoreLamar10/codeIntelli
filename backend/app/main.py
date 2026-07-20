from contextlib import asynccontextmanager

import redis.asyncio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from neo4j import AsyncGraphDatabase
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.config import get_settings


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

    yield

    await engine.dispose()
    await neo4j_driver.close()
    await redis_client.aclose()


app = FastAPI(title="CodeIntelli API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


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
