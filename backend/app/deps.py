from fastapi import HTTPException, Request
from sqlalchemy import select

from app.models.user import User
from app.services.auth import decode_token


async def get_current_user(request: Request) -> User:
    """FastAPI dependency: decodes the Bearer access token and loads the user.

    Applied to every protected router. Raises 401 with a real, specific
    message on any failure (project constraint: real API error messages).
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or malformed Authorization header")

    token = auth_header.removeprefix("Bearer ").strip()
    user_id = decode_token(token, expected_type="access")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid or expired access token")

    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        result = await session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(status_code=401, detail="User no longer exists")

    return user
