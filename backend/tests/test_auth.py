from app.services.auth import create_access_token, decode_token, hash_password, verify_password


def test_hash_and_verify_password():
    hashed = hash_password("correcthorsebattery")
    assert hashed != "correcthorsebattery"
    assert verify_password("correcthorsebattery", hashed)
    assert not verify_password("wrongpassword", hashed)


def test_access_token_roundtrip():
    token = create_access_token("user-123")
    assert decode_token(token, expected_type="access") == "user-123"
    assert decode_token(token, expected_type="refresh") is None


def test_decode_rejects_garbage():
    assert decode_token("not-a-jwt", expected_type="access") is None


async def test_register_then_me(app_client):
    resp = await app_client.post(
        "/api/auth/register", json={"email": "alice@example.com", "password": "supersecret1"}
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]

    me_resp = await app_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "alice@example.com"


async def test_register_duplicate_email_rejected(app_client):
    payload = {"email": "bob@example.com", "password": "supersecret1"}
    first = await app_client.post("/api/auth/register", json=payload)
    assert first.status_code == 201
    second = await app_client.post("/api/auth/register", json=payload)
    assert second.status_code == 409


async def test_register_weak_password_rejected(app_client):
    resp = await app_client.post("/api/auth/register", json={"email": "weak@example.com", "password": "short"})
    assert resp.status_code == 422


async def test_login_wrong_password_shows_real_error(app_client):
    await app_client.post("/api/auth/register", json={"email": "carol@example.com", "password": "supersecret1"})
    resp = await app_client.post("/api/auth/login", json={"email": "carol@example.com", "password": "wrongpass"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Incorrect email or password"


async def test_login_sets_refresh_cookie_and_refresh_works(app_client):
    await app_client.post("/api/auth/register", json={"email": "dave@example.com", "password": "supersecret1"})
    login_resp = await app_client.post(
        "/api/auth/login", json={"email": "dave@example.com", "password": "supersecret1"}
    )
    assert login_resp.status_code == 200
    assert "refresh_token" in login_resp.cookies

    refresh_resp = await app_client.post("/api/auth/refresh")
    assert refresh_resp.status_code == 200
    assert "access_token" in refresh_resp.json()


async def test_protected_route_requires_auth(app_client):
    resp = await app_client.post("/api/ingest", json={"github_url": "https://github.com/psf/requests"})
    assert resp.status_code == 401
    assert "Authorization" in resp.json()["detail"]


async def test_protected_route_rejects_bad_token(app_client):
    resp = await app_client.get(
        "/api/graph/hotspots", headers={"Authorization": "Bearer garbage.token.here"}
    )
    assert resp.status_code == 401
