from unittest.mock import AsyncMock

from app.services.embedding_writer import EMBED_DIM


def _fake_voyage_client():
    class FakeEmbedResult:
        embeddings = [[0.1] * EMBED_DIM]

    fake_client = AsyncMock()
    fake_client.embed = AsyncMock(return_value=FakeEmbedResult())
    return fake_client


async def test_login_rate_limited_after_limit_per_ip(app_client, redis_client):
    # A different nonexistent email each attempt: this test targets the
    # per-IP burst limit specifically, not the per-email lockout (which
    # would otherwise trip first at 5 failures against a single account).
    for i in range(10):
        resp = await app_client.post(
            "/api/auth/login",
            json={"email": f"ratelimit-noaccount-{i}@example.com", "password": "wrong-password"},
        )
        assert resp.status_code == 401

    resp = await app_client.post(
        "/api/auth/login",
        json={"email": "ratelimit-noaccount-overflow@example.com", "password": "wrong-password"},
    )
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers


async def test_register_rate_limited_after_limit_per_ip(app_client, redis_client):
    for i in range(5):
        resp = await app_client.post(
            "/api/auth/register", json={"email": f"ratereg{i}@example.com", "password": "testpass123"}
        )
        assert resp.status_code == 201

    resp = await app_client.post(
        "/api/auth/register", json={"email": "ratereg-overflow@example.com", "password": "testpass123"}
    )
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers


async def test_search_rate_limited_per_user_does_not_affect_other_user(
    app_client, redis_client, monkeypatch
):
    monkeypatch.setattr("app.services.search.voyageai.AsyncClient", lambda api_key: _fake_voyage_client())

    resp1 = await app_client.post(
        "/api/auth/register", json={"email": "search-owner@example.com", "password": "testpass123"}
    )
    token1 = resp1.json()["access_token"]
    headers1 = {"Authorization": f"Bearer {token1}"}

    resp2 = await app_client.post(
        "/api/auth/register", json={"email": "search-other@example.com", "password": "testpass123"}
    )
    token2 = resp2.json()["access_token"]
    headers2 = {"Authorization": f"Bearer {token2}"}

    for _ in range(30):
        resp = await app_client.post("/api/search", json={"query": "foo"}, headers=headers1)
        assert resp.status_code == 200

    resp = await app_client.post("/api/search", json={"query": "foo"}, headers=headers1)
    assert resp.status_code == 429

    # A different user is unaffected by user 1's rate limit.
    resp = await app_client.post("/api/search", json={"query": "foo"}, headers=headers2)
    assert resp.status_code == 200


async def test_ingest_records_both_burst_and_daily_quota_counters(
    authed_client, redis_client, test_user_id
):
    resp = await authed_client.post(
        "/api/ingest", json={"github_url": "https://github.com/octocat/Hello-World"}
    )
    assert resp.status_code == 202

    assert await redis_client.get(f"ratelimit:ingest:{test_user_id}") == "1"
    assert await redis_client.get(f"quota:ingest:{test_user_id}") == "1"
    # Daily quota key must persist well past the 60s burst window.
    assert await redis_client.ttl(f"quota:ingest:{test_user_id}") > 3600


async def test_ingest_rate_limited_per_user(authed_client, redis_client):
    for _ in range(10):
        resp = await authed_client.post(
            "/api/ingest", json={"github_url": "https://github.com/octocat/Hello-World"}
        )
        assert resp.status_code == 202

    resp = await authed_client.post(
        "/api/ingest", json={"github_url": "https://github.com/octocat/Hello-World"}
    )
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers
