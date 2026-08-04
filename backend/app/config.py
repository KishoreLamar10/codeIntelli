import functools
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/codeintelli"
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "neo4j"
    redis_url: str = "redis://localhost:6379"
    jwt_secret: str = "changeme"
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-2.5-flash"
    voyage_api_key: Optional[str] = None
    github_token: Optional[str] = None
    # True for any real deployment (HTTPS). Modern browsers treat "localhost"
    # as a secure context and still send Secure cookies over plain HTTP to
    # it, but set COOKIE_SECURE=false explicitly if your local setup needs it.
    cookie_secure: bool = True


@functools.lru_cache
def get_settings() -> Settings:
    return Settings()
