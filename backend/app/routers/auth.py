import re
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
    decode_token,
    hash_password,
    verify_password,
)
from app.services.data_lifecycle import delete_account
from app.services.rate_limit import rate_limit_by_ip

router = APIRouter(prefix="/api/auth", tags=["auth"])

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
REFRESH_COOKIE_NAME = "refresh_token"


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

    _set_refresh_cookie(response, create_refresh_token(user.id))
    return TokenResponse(access_token=create_access_token(user.id))


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit_by_ip("login", limit=10, window_seconds=60))],
)
async def login(payload: LoginRequest, request: Request, response: Response) -> TokenResponse:
    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        result = await session.execute(select(User).where(User.email == payload.email))
        user = result.scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    _set_refresh_cookie(response, create_refresh_token(user.id))
    return TokenResponse(access_token=create_access_token(user.id))


@router.post("/refresh", response_model=TokenResponse)
async def refresh(request: Request) -> TokenResponse:
    refresh_cookie = request.cookies.get(REFRESH_COOKIE_NAME)
    if not refresh_cookie:
        raise HTTPException(status_code=401, detail="No refresh session found")

    user_id = decode_token(refresh_cookie, expected_type="refresh")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Refresh session expired or invalid")

    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        result = await session.execute(select(User).where(User.id == user_id))
        if result.scalar_one_or_none() is None:
            raise HTTPException(status_code=401, detail="User no longer exists")

    return TokenResponse(access_token=create_access_token(user_id))


@router.post("/logout", status_code=204)
async def logout(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/auth")


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse(id=user.id, email=user.email)


@router.delete("/me", status_code=204)
async def delete_me(
    request: Request, response: Response, user: User = Depends(get_current_user)
) -> None:
    """Deletes the account and every ingestion job / embedding it owns (and
    the shared Neo4j subgraph for any repo this was the last owner of)."""
    await delete_account(request.app.state.session_maker, request.app.state.neo4j_driver, user.id)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/auth")
