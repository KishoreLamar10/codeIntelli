"""Password hashing (bcrypt directly) and JWT issuing/verification.

Two token types signed with the same JWT_SECRET (HS256): short-lived
"access" tokens the frontend keeps in memory and sends as a Bearer header,
and a longer-lived "refresh" token set as an httpOnly cookie so the SPA can
silently mint a fresh access token on page load without ever touching
localStorage (project constraint: JWT in memory only).
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

import bcrypt
import jwt

from app.config import get_settings

ACCESS_TOKEN_TTL = timedelta(minutes=30)
REFRESH_TOKEN_TTL = timedelta(days=7)
JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def _create_token(user_id: str, token_type: Literal["access", "refresh"], ttl: timedelta) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "type": token_type,
        "iat": now,
        "exp": now + ttl,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)


def create_access_token(user_id: str) -> str:
    return _create_token(user_id, "access", ACCESS_TOKEN_TTL)


def create_refresh_token(user_id: str) -> str:
    return _create_token(user_id, "refresh", REFRESH_TOKEN_TTL)


def decode_token(token: str, expected_type: Literal["access", "refresh"]) -> Optional[str]:
    """Returns the user_id (sub) if the token is valid and of the expected type, else None."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None
    if payload.get("type") != expected_type:
        return None
    return payload.get("sub")
