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


@functools.lru_cache
def get_settings() -> Settings:
    return Settings()
