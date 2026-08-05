"""GitHub OAuth account linking — lets a user ingest their own private
repos under their own token, instead of only the shared server-side
GITHUB_TOKEN (which can only ever reach public repos, or repos it was
manually granted access to outside this app).

Wire-ready: every endpoint 501s until GITHUB_OAUTH_CLIENT_ID/SECRET and
ENCRYPTION_KEY are all set on this deployment — there's no GitHub OAuth
App by default, and nowhere safe to store a live token without a
configured encryption key (see app.services.crypto).
"""

import secrets
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.config import get_settings
from app.deps import get_current_user
from app.models.user import User
from app.services.crypto import encrypt

router = APIRouter(prefix="/api/auth/github", tags=["github-oauth"])

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
STATE_TTL_SECONDS = 300


def _require_configured() -> None:
    settings = get_settings()
    if not (settings.github_oauth_client_id and settings.github_oauth_client_secret and settings.encryption_key):
        raise HTTPException(
            status_code=501,
            detail="GitHub account linking is not configured on this deployment",
        )


def _callback_url(request: Request) -> str:
    return str(request.base_url).rstrip("/") + "/api/auth/github/callback"


@router.get("/login")
async def github_login(request: Request, user: User = Depends(get_current_user)) -> dict:
    """Returns the GitHub authorize URL as JSON rather than redirecting —
    this must be called via fetch with the Bearer access token attached
    (a top-level browser navigation can't carry an Authorization header),
    then the frontend navigates to the returned URL itself."""
    _require_configured()
    settings = get_settings()
    state = secrets.token_urlsafe(24)
    await request.app.state.redis_client.set(f"oauth_state:{state}", user.id, ex=STATE_TTL_SECONDS)

    params = {
        "client_id": settings.github_oauth_client_id,
        "redirect_uri": _callback_url(request),
        "scope": "repo",
        "state": state,
    }
    return {"redirect_url": f"{GITHUB_AUTHORIZE_URL}?{urlencode(params)}"}


@router.get("/callback")
async def github_callback(code: str, state: str, request: Request) -> RedirectResponse:
    """GitHub redirects the browser here directly — no Bearer header is
    possible, so the state param (set by /login, one-time, 5min TTL) is
    what ties this callback back to the linking user."""
    _require_configured()
    settings = get_settings()
    redis_client = request.app.state.redis_client

    user_id = await redis_client.get(f"oauth_state:{state}")
    if user_id is None:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state")
    await redis_client.delete(f"oauth_state:{state}")

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            GITHUB_TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.github_oauth_client_id,
                "client_secret": settings.github_oauth_client_secret,
                "code": code,
                "redirect_uri": _callback_url(request),
            },
        )
    access_token = resp.json().get("access_token")
    if not access_token:
        raise HTTPException(status_code=400, detail="GitHub did not return an access token")

    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        result = await session.execute(select(User).where(User.id == user_id))
        db_user = result.scalar_one_or_none()
        if db_user is None:
            raise HTTPException(status_code=400, detail="User no longer exists")
        db_user.github_access_token_encrypted = encrypt(access_token)
        await session.commit()

    return RedirectResponse(url=f"{settings.frontend_url}/?github_linked=true")


@router.delete("", status_code=204)
async def unlink_github(request: Request, user: User = Depends(get_current_user)) -> None:
    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        result = await session.execute(select(User).where(User.id == user.id))
        db_user = result.scalar_one_or_none()
        if db_user is not None:
            db_user.github_access_token_encrypted = None
            await session.commit()
