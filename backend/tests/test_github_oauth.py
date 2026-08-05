import asyncio
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet

from app.config import get_settings


@pytest.fixture
def github_oauth_configured(monkeypatch):
    monkeypatch.setenv("GITHUB_OAUTH_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GITHUB_OAUTH_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class _FakeTokenResponse:
    def json(self):
        return {"access_token": "gho_faketoken123"}


class _FakeAsyncClient:
    """Stands in for httpx.AsyncClient only where github_oauth.py constructs
    a *new* one for the GitHub token exchange — patching the class (not an
    instance method on the real class) leaves the test's own already-
    constructed httpx.AsyncClient (authed_client) untouched."""

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, **kwargs):
        return _FakeTokenResponse()


async def _link_account(authed_client, redis_client, monkeypatch):
    login_resp = await authed_client.get("/api/auth/github/login")
    state = parse_qs(urlparse(login_resp.json()["redirect_url"]).query)["state"][0]

    monkeypatch.setattr("app.routers.github_oauth.httpx.AsyncClient", _FakeAsyncClient)

    return await authed_client.get(
        f"/api/auth/github/callback?code=fakecode&state={state}", follow_redirects=False
    )


async def test_github_login_returns_501_when_not_configured(authed_client):
    resp = await authed_client.get("/api/auth/github/login")
    assert resp.status_code == 501


async def test_github_login_requires_auth(app_client, github_oauth_configured):
    resp = await app_client.get("/api/auth/github/login")
    assert resp.status_code == 401


async def test_github_login_returns_authorize_url_and_stores_state(
    authed_client, redis_client, github_oauth_configured
):
    resp = await authed_client.get("/api/auth/github/login")
    assert resp.status_code == 200
    redirect_url = resp.json()["redirect_url"]
    assert redirect_url.startswith("https://github.com/login/oauth/authorize")
    assert "client_id=test-client-id" in redirect_url
    assert "scope=repo" in redirect_url

    keys = [k async for k in redis_client.scan_iter("oauth_state:*")]
    assert len(keys) == 1


async def test_github_callback_links_account(
    authed_client, redis_client, github_oauth_configured, monkeypatch
):
    callback_resp = await _link_account(authed_client, redis_client, monkeypatch)
    assert callback_resp.status_code in (302, 307)

    me_resp = await authed_client.get("/api/auth/me")
    assert me_resp.json()["github_linked"] is True


async def test_github_callback_rejects_invalid_state(authed_client, github_oauth_configured):
    resp = await authed_client.get(
        "/api/auth/github/callback?code=fakecode&state=not-a-real-state", follow_redirects=False
    )
    assert resp.status_code == 400


async def test_github_callback_state_is_single_use(
    authed_client, redis_client, github_oauth_configured, monkeypatch
):
    login_resp = await authed_client.get("/api/auth/github/login")
    state = parse_qs(urlparse(login_resp.json()["redirect_url"]).query)["state"][0]

    monkeypatch.setattr("app.routers.github_oauth.httpx.AsyncClient", _FakeAsyncClient)

    first = await authed_client.get(
        f"/api/auth/github/callback?code=fakecode&state={state}", follow_redirects=False
    )
    assert first.status_code in (302, 307)

    second = await authed_client.get(
        f"/api/auth/github/callback?code=fakecode&state={state}", follow_redirects=False
    )
    assert second.status_code == 400


async def test_unlink_github_clears_token(
    authed_client, redis_client, github_oauth_configured, monkeypatch
):
    await _link_account(authed_client, redis_client, monkeypatch)
    me_before = await authed_client.get("/api/auth/me")
    assert me_before.json()["github_linked"] is True

    unlink_resp = await authed_client.delete("/api/auth/github")
    assert unlink_resp.status_code == 204

    me_after = await authed_client.get("/api/auth/me")
    assert me_after.json()["github_linked"] is False


async def test_ingest_uses_linked_token_over_shared_server_token(
    authed_client, redis_client, github_oauth_configured, monkeypatch, fake_ingest_repo
):
    await _link_account(authed_client, redis_client, monkeypatch)

    resp = await authed_client.post(
        "/api/ingest", json={"github_url": "https://github.com/octocat/Hello-World"}
    )
    assert resp.status_code == 202

    await asyncio.sleep(0)
    call = fake_ingest_repo.calls[-1]
    assert call["user_github_token"] == "gho_faketoken123"
