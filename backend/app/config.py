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
    # Comma-separated list of origins allowed to call the API with credentials.
    # Defaults to the local Vite dev server; production deployments must set
    # this to the real frontend origin(s) (e.g. https://codeintelli.up.railway.app).
    allowed_origins: str = "http://localhost:5173"
    # Base URL used to build the verification/reset links sent in emails.
    frontend_url: str = "http://localhost:5173"
    # Resend (https://resend.com) API key — free tier, no card required.
    # When unset, outbound emails are logged instead of sent (safe default
    # for local dev/tests; the app stays fully functional either way).
    resend_api_key: Optional[str] = None
    # Sentry DSN — error tracking is a no-op until this is set (free tier
    # at https://sentry.io, no card required).
    sentry_dsn: Optional[str] = None
    # GitHub OAuth App credentials — account linking (for private-repo
    # ingestion under the user's own token) returns 501 until both of
    # these AND encryption_key are set. Create the OAuth App yourself at
    # https://github.com/settings/developers.
    github_oauth_client_id: Optional[str] = None
    github_oauth_client_secret: Optional[str] = None
    # Fernet key for encrypting a linked GitHub token at rest. Generate via:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    encryption_key: Optional[str] = None

    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@functools.lru_cache
def get_settings() -> Settings:
    return Settings()
