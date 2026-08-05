async def test_login_locks_out_after_repeated_failures(app_client):
    await app_client.post(
        "/api/auth/register", json={"email": "lockout@example.com", "password": "correctpass1"}
    )

    for _ in range(5):
        resp = await app_client.post(
            "/api/auth/login", json={"email": "lockout@example.com", "password": "wrongpass"}
        )
        assert resp.status_code == 401

    # Even the correct password is rejected once locked out.
    resp = await app_client.post(
        "/api/auth/login", json={"email": "lockout@example.com", "password": "correctpass1"}
    )
    assert resp.status_code == 423
    assert "Retry-After" in resp.headers


async def test_successful_login_clears_lockout_counter(app_client):
    await app_client.post(
        "/api/auth/register", json={"email": "clearlock@example.com", "password": "correctpass1"}
    )

    for _ in range(3):
        resp = await app_client.post(
            "/api/auth/login", json={"email": "clearlock@example.com", "password": "wrongpass"}
        )
        assert resp.status_code == 401

    ok = await app_client.post(
        "/api/auth/login", json={"email": "clearlock@example.com", "password": "correctpass1"}
    )
    assert ok.status_code == 200

    # 3 more failures shouldn't lock out — the earlier streak was cleared.
    for _ in range(3):
        resp = await app_client.post(
            "/api/auth/login", json={"email": "clearlock@example.com", "password": "wrongpass"}
        )
        assert resp.status_code == 401

    still_ok = await app_client.post(
        "/api/auth/login", json={"email": "clearlock@example.com", "password": "correctpass1"}
    )
    assert still_ok.status_code == 200


async def test_logout_revokes_refresh_token_server_side(app_client):
    await app_client.post(
        "/api/auth/register", json={"email": "revoke@example.com", "password": "correctpass1"}
    )
    login_resp = await app_client.post(
        "/api/auth/login", json={"email": "revoke@example.com", "password": "correctpass1"}
    )
    refresh_cookie_value = login_resp.cookies["refresh_token"]

    # Works before logout.
    ok = await app_client.post("/api/auth/refresh", headers={"Cookie": f"refresh_token={refresh_cookie_value}"})
    assert ok.status_code == 200

    logout_resp = await app_client.post("/api/auth/logout")
    assert logout_resp.status_code == 204

    # The exact same (still unexpired, signature-valid) token is now rejected —
    # proves revocation is enforced server-side, not just via cookie deletion.
    revoked = await app_client.post("/api/auth/refresh", headers={"Cookie": f"refresh_token={refresh_cookie_value}"})
    assert revoked.status_code == 401
    assert revoked.json()["detail"] == "Refresh session revoked or expired"


async def test_two_sessions_logout_only_revokes_one(app_client):
    await app_client.post(
        "/api/auth/register", json={"email": "twosessions@example.com", "password": "correctpass1"}
    )
    login1 = await app_client.post(
        "/api/auth/login", json={"email": "twosessions@example.com", "password": "correctpass1"}
    )
    login2 = await app_client.post(
        "/api/auth/login", json={"email": "twosessions@example.com", "password": "correctpass1"}
    )
    cookie1 = login1.cookies["refresh_token"]
    cookie2 = login2.cookies["refresh_token"]
    assert cookie1 != cookie2

    # app_client's cookie jar now holds session 2 (the most recent login) —
    # logging out revokes that one only.
    logout_resp = await app_client.post("/api/auth/logout")
    assert logout_resp.status_code == 204

    session1_still_works = await app_client.post(
        "/api/auth/refresh", headers={"Cookie": f"refresh_token={cookie1}"}
    )
    assert session1_still_works.status_code == 200

    session2_revoked = await app_client.post(
        "/api/auth/refresh", headers={"Cookie": f"refresh_token={cookie2}"}
    )
    assert session2_revoked.status_code == 401
