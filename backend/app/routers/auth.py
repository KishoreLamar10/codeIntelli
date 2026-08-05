import re
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, field_validator
from sqlalchemy import select

from app.config import get_settings
from app.deps import get_current_user
from app.models.user import User
from app.services.auth import (
    REFRESH_TOKEN_TTL,
    create_access_token,
    create_refresh_token,
    decode_refresh_token_jti,
    decode_token,
    hash_password,
    verify_password,
)
from app.services.data_lifecycle import delete_account
from app.services.email import send_email
from app.services.lockout import check_lockout, clear_lockout, record_failed_login
from app.services.rate_limit import rate_limit_by_ip
from app.services.sessions import is_session_active, record_session, revoke_all_sessions, revoke_session

router = APIRouter(prefix="/api/auth", tags=["auth"])

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
REFRESH_COOKIE_NAME = "refresh_token"
VERIFY_TOKEN_TTL_SECONDS = 60 * 60 * 24
RESET_TOKEN_TTL_SECONDS = 60 * 60


class RegisterRequest(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        if not EMAIL_PATTERN.match(v):
            raise ValueError("invalid email address")
        return v

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("password must be at least 8 characters")
        return v


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: str
    email: str
    is_verified: bool
    github_linked: bool


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("password must be at least 8 characters")
        return v


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
        max_age=int(REFRESH_TOKEN_TTL.total_seconds()),
        path="/api/auth",
    )


def _verify_key(token: str) -> str:
    return f"verify:{token}"


def _reset_key(token: str) -> str:
    return f"pwreset:{token}"


async def _send_verification_email(redis_client, user: User) -> None:
    token = secrets.token_urlsafe(32)
    await redis_client.set(_verify_key(token), user.id, ex=VERIFY_TOKEN_TTL_SECONDS)
    link = f"{get_settings().frontend_url}/verify?token={token}"
    await send_email(user.email, "Verify your CodeIntelli email", f"Confirm your email: {link}")


@router.post(
    "/register",
    status_code=201,
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit_by_ip("register", limit=5, window_seconds=60))],
)
async def register(payload: RegisterRequest, request: Request, response: Response) -> TokenResponse:
    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        existing = await session.execute(select(User).where(User.email == payload.email))
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="An account with this email already exists")

        user = User(id=str(uuid.uuid4()), email=payload.email, hashed_password=hash_password(payload.password))
        session.add(user)
        await session.commit()

    redis_client = request.app.state.redis_client
    refresh_token, jti = create_refresh_token(user.id)
    await record_session(redis_client, jti, user.id)
    await _send_verification_email(redis_client, user)
    _set_refresh_cookie(response, refresh_token)
    return TokenResponse(access_token=create_access_token(user.id))


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit_by_ip("login", limit=10, window_seconds=60))],
)
async def login(payload: LoginRequest, request: Request, response: Response) -> TokenResponse:
    redis_client = request.app.state.redis_client
    await check_lockout(redis_client, payload.email)

    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        result = await session.execute(select(User).where(User.email == payload.email))
        user = result.scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.hashed_password):
        await record_failed_login(redis_client, payload.email)
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    await clear_lockout(redis_client, payload.email)
    refresh_token, jti = create_refresh_token(user.id)
    await record_session(redis_client, jti, user.id)
    _set_refresh_cookie(response, refresh_token)
    return TokenResponse(access_token=create_access_token(user.id))


@router.post("/refresh", response_model=TokenResponse)
async def refresh(request: Request) -> TokenResponse:
    refresh_cookie = request.cookies.get(REFRESH_COOKIE_NAME)
    if not refresh_cookie:
        raise HTTPException(status_code=401, detail="No refresh session found")

    user_id = decode_token(refresh_cookie, expected_type="refresh")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Refresh session expired or invalid")

    jti = decode_refresh_token_jti(refresh_cookie)
    if jti is None or not await is_session_active(request.app.state.redis_client, jti):
        raise HTTPException(status_code=401, detail="Refresh session revoked or expired")

    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        result = await session.execute(select(User).where(User.id == user_id))
        if result.scalar_one_or_none() is None:
            raise HTTPException(status_code=401, detail="User no longer exists")

    return TokenResponse(access_token=create_access_token(user_id))


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response) -> None:
    refresh_cookie = request.cookies.get(REFRESH_COOKIE_NAME)
    if refresh_cookie:
        jti = decode_refresh_token_jti(refresh_cookie)
        if jti is not None:
            await revoke_session(request.app.state.redis_client, jti)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/auth")


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        is_verified=user.is_verified,
        github_linked=user.github_access_token_encrypted is not None,
    )


@router.get("/verify")
async def verify_email(token: str, request: Request) -> dict:
    redis_client = request.app.state.redis_client
    user_id = await redis_client.get(_verify_key(token))
    if user_id is None:
        raise HTTPException(status_code=400, detail="Invalid or expired verification link")

    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        result = await session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=400, detail="Invalid or expired verification link")
        user.is_verified = True
        await session.commit()

    await redis_client.delete(_verify_key(token))
    return {"verified": True}


@router.post("/resend-verification", status_code=204)
async def resend_verification(request: Request, user: User = Depends(get_current_user)) -> None:
    if not user.is_verified:
        await _send_verification_email(request.app.state.redis_client, user)


@router.post(
    "/forgot-password",
    status_code=204,
    dependencies=[Depends(rate_limit_by_ip("forgot-password", limit=5, window_seconds=60))],
)
async def forgot_password(payload: ForgotPasswordRequest, request: Request) -> None:
    """Always 204 whether or not the email is registered — a differing
    response would let a caller enumerate accounts by email address."""
    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        result = await session.execute(select(User).where(User.email == payload.email))
        user = result.scalar_one_or_none()

    if user is not None:
        redis_client = request.app.state.redis_client
        token = secrets.token_urlsafe(32)
        await redis_client.set(_reset_key(token), user.id, ex=RESET_TOKEN_TTL_SECONDS)
        link = f"{get_settings().frontend_url}/reset-password?token={token}"
        await send_email(user.email, "Reset your CodeIntelli password", f"Reset your password: {link}")


@router.post("/reset-password", status_code=204)
async def reset_password(payload: ResetPasswordRequest, request: Request) -> None:
    redis_client = request.app.state.redis_client
    user_id = await redis_client.get(_reset_key(payload.token))
    if user_id is None:
        raise HTTPException(status_code=400, detail="Invalid or expired reset link")

    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        result = await session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=400, detail="Invalid or expired reset link")
        user.hashed_password = hash_password(payload.new_password)
        await session.commit()

    await redis_client.delete(_reset_key(payload.token))
    await revoke_all_sessions(redis_client, user_id)


@router.delete("/me", status_code=204)
async def delete_me(
    request: Request, response: Response, user: User = Depends(get_current_user)
) -> None:
    """Deletes the account and every ingestion job / embedding it owns (and
    the shared Neo4j subgraph for any repo this was the last owner of)."""
    await delete_account(request.app.state.session_maker, request.app.state.neo4j_driver, user.id)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/auth")
