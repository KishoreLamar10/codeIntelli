async def test_register_sends_verification_and_verify_endpoint_marks_verified(app_client, redis_client):
    resp = await app_client.post(
        "/api/auth/register", json={"email": "verify1@example.com", "password": "testpass123"}
    )
    assert resp.status_code == 201
    access_token = resp.json()["access_token"]

    me_before = await app_client.get("/api/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me_before.json()["is_verified"] is False

    keys = [k async for k in redis_client.scan_iter("verify:*")]
    assert len(keys) == 1
    verify_token = keys[0].split("verify:", 1)[1]

    verify_resp = await app_client.get(f"/api/auth/verify?token={verify_token}")
    assert verify_resp.status_code == 200
    assert verify_resp.json() == {"verified": True}

    me_after = await app_client.get("/api/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me_after.json()["is_verified"] is True


async def test_verify_rejects_invalid_token(app_client):
    resp = await app_client.get("/api/auth/verify?token=not-a-real-token")
    assert resp.status_code == 400


async def test_resend_verification_issues_new_token(authed_client, redis_client):
    resp = await authed_client.post("/api/auth/resend-verification")
    assert resp.status_code == 204
    keys = [k async for k in redis_client.scan_iter("verify:*")]
    # one issued at register (via the authed_client fixture) + one from resend
    assert len(keys) == 2


async def test_forgot_password_always_204_and_reset_changes_password(app_client, redis_client):
    await app_client.post(
        "/api/auth/register", json={"email": "reset1@example.com", "password": "oldpassword1"}
    )

    resp_existing = await app_client.post(
        "/api/auth/forgot-password", json={"email": "reset1@example.com"}
    )
    assert resp_existing.status_code == 204

    # Identical response for a nonexistent email — no enumeration oracle.
    resp_nonexistent = await app_client.post(
        "/api/auth/forgot-password", json={"email": "doesnotexist@example.com"}
    )
    assert resp_nonexistent.status_code == 204

    keys = [k async for k in redis_client.scan_iter("pwreset:*")]
    assert len(keys) == 1
    reset_token = keys[0].split("pwreset:", 1)[1]

    reset_resp = await app_client.post(
        "/api/auth/reset-password", json={"token": reset_token, "new_password": "newpassword1"}
    )
    assert reset_resp.status_code == 204

    old_login = await app_client.post(
        "/api/auth/login", json={"email": "reset1@example.com", "password": "oldpassword1"}
    )
    assert old_login.status_code == 401

    new_login = await app_client.post(
        "/api/auth/login", json={"email": "reset1@example.com", "password": "newpassword1"}
    )
    assert new_login.status_code == 200


async def test_reset_password_rejects_reused_or_invalid_token(app_client, redis_client):
    await app_client.post(
        "/api/auth/register", json={"email": "reset3@example.com", "password": "oldpassword1"}
    )
    await app_client.post("/api/auth/forgot-password", json={"email": "reset3@example.com"})
    keys = [k async for k in redis_client.scan_iter("pwreset:*")]
    reset_token = keys[0].split("pwreset:", 1)[1]

    first = await app_client.post(
        "/api/auth/reset-password", json={"token": reset_token, "new_password": "newpassword1"}
    )
    assert first.status_code == 204

    # Same token again — already consumed.
    second = await app_client.post(
        "/api/auth/reset-password", json={"token": reset_token, "new_password": "anotherpassword1"}
    )
    assert second.status_code == 400


async def test_reset_password_revokes_existing_sessions(app_client, redis_client):
    await app_client.post(
        "/api/auth/register", json={"email": "reset2@example.com", "password": "oldpassword1"}
    )
    login_resp = await app_client.post(
        "/api/auth/login", json={"email": "reset2@example.com", "password": "oldpassword1"}
    )
    refresh_cookie_value = login_resp.cookies["refresh_token"]

    await app_client.post("/api/auth/forgot-password", json={"email": "reset2@example.com"})
    keys = [k async for k in redis_client.scan_iter("pwreset:*")]
    reset_token = keys[0].split("pwreset:", 1)[1]

    await app_client.post(
        "/api/auth/reset-password", json={"token": reset_token, "new_password": "newpassword1"}
    )

    revoked = await app_client.post(
        "/api/auth/refresh", headers={"Cookie": f"refresh_token={refresh_cookie_value}"}
    )
    assert revoked.status_code == 401
