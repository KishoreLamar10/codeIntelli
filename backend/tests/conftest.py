import asyncio
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from neo4j import AsyncGraphDatabase
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.config import get_settings
from app.main import app
from app.models import Base


class FakeIngestRepo:
    """Stands in for app.workers.ingestion.ingest_repo — records the kwargs
    it was called with and returns immediately, so tests exercise the real
    in-process background-task machinery (app.services.background_tasks)
    without actually cloning/parsing/embedding a real repository."""

    def __init__(self):
        self.calls = []

    async def __call__(self, **kwargs):
        self.calls.append(kwargs)


@pytest.fixture(scope="session")
def settings():
    return get_settings()


@pytest_asyncio.fixture
async def async_engine(settings):
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        table_names = ", ".join(t.name for t in Base.metadata.sorted_tables)
        if table_names:
            from sqlalchemy import text

            await conn.execute(text(f"TRUNCATE TABLE {table_names} CASCADE"))
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def async_session(async_engine):
    session_maker = async_sessionmaker(async_engine, expire_on_commit=False)
    async with session_maker() as session:
        yield session


@pytest_asyncio.fixture
async def neo4j_driver(settings):
    driver = AsyncGraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    )
    yield driver
    await driver.close()


@pytest_asyncio.fixture
async def redis_client(settings):
    import redis.asyncio

    client = redis.asyncio.from_url(settings.redis_url, decode_responses=True)
    # Scope the flush to known key prefixes only — this Redis instance is
    # also used for ingestion progress pub/sub, which must not be disturbed
    # by test setup. Rate limit keys must be cleared per-test since
    # ASGITransport requests all share the same "unknown" client IP, so
    # counters would otherwise accumulate across the whole suite instead of
    # resetting per test.
    keys = [key async for key in client.scan_iter("graph:*")]
    keys += [key async for key in client.scan_iter("ratelimit:*")]
    keys += [key async for key in client.scan_iter("quota:*")]
    keys += [key async for key in client.scan_iter("session:*")]
    keys += [key async for key in client.scan_iter("user_sessions:*")]
    keys += [key async for key in client.scan_iter("lockout:*")]
    keys += [key async for key in client.scan_iter("verify:*")]
    keys += [key async for key in client.scan_iter("pwreset:*")]
    keys += [key async for key in client.scan_iter("oauth_state:*")]
    if keys:
        await client.delete(*keys)
    yield client
    await client.aclose()


@pytest_asyncio.fixture
async def fake_ingest_repo(monkeypatch):
    fake = FakeIngestRepo()
    monkeypatch.setattr("app.routers.ingestion.ingest_repo", fake)
    return fake


@pytest_asyncio.fixture
async def app_client(async_engine, fake_ingest_repo, redis_client, neo4j_driver):
    session_maker = async_sessionmaker(async_engine, expire_on_commit=False)
    app.state.session_maker = session_maker
    app.state.redis_client = redis_client
    app.state.neo4j_driver = neo4j_driver
    app.state.background_tasks = set()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest_asyncio.fixture
async def auth_headers(app_client):
    resp = await app_client.post(
        "/api/auth/register", json={"email": "tester@example.com", "password": "testpass123"}
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def authed_client(app_client, auth_headers):
    app_client.headers.update(auth_headers)
    return app_client


@pytest.fixture
def test_user_id(auth_headers):
    from app.services.auth import decode_token

    token = auth_headers["Authorization"].removeprefix("Bearer ")
    return decode_token(token, expected_type="access")


@pytest.fixture
def local_git_repo(tmp_path):
    from git import Repo

    repo_dir = tmp_path / "sample_repo"
    repo_dir.mkdir()
    (repo_dir / "main.py").write_text("def hello():\n    return 'hi'\n")
    repo = Repo.init(repo_dir)
    repo.index.add(["main.py"])
    repo.index.commit("initial commit")
    return repo_dir
