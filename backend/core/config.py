from functools import lru_cache
from pathlib import Path
from typing import List, Optional
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
DEV_JWT_FALLBACK = "jobscout-dev-only-insecure-secret-change-in-prod"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"  # development | production | test
    PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    # Database
    DATABASE_URL: str = ""
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_RECYCLE: int = 1800

    # AI / LLM
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_BLUEPRINT_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_SECONDS: float = 12.0

    # Web Search
    TAVILY_API_KEY: Optional[str] = None
    SERPAPI_API_KEY: Optional[str] = None
    SEARCH_API_KEY: Optional[str] = None

    # Auth & Security
    JWT_SECRET_KEY: str = DEV_JWT_FALLBACK
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    FRONTEND_URL: Optional[str] = None

    # Uploads & Rate Limiting
    MAX_RESUME_BYTES: int = 5 * 1024 * 1024  # 5 MB
    RATE_LIMIT_PER_MINUTE: int = 60

    # Background Worker
    RUN_IN_PROCESS_WORKER: Optional[bool] = None

    @model_validator(mode="after")
    def _validate_environment(self):
        env = (self.APP_ENV or "development").lower()
        self.APP_ENV = env

        if self.RUN_IN_PROCESS_WORKER is None:
            self.RUN_IN_PROCESS_WORKER = env != "production"

        if env == "production":
            db_url = (self.DATABASE_URL or "").strip()
            if not db_url or db_url.startswith("sqlite"):
                raise ValueError(
                    "APP_ENV=production requires a managed PostgreSQL DATABASE_URL (SQLite is disallowed in production)."
                )
            if (
                not self.JWT_SECRET_KEY
                or self.JWT_SECRET_KEY == DEV_JWT_FALLBACK
                or len(self.JWT_SECRET_KEY) < 16
            ):
                raise ValueError(
                    "APP_ENV=production requires a strong JWT_SECRET_KEY (>= 16 chars)."
                )
        return self

    @property
    def async_database_url(self) -> str:
        raw = (self.DATABASE_URL or "").strip()
        if not raw:
            return f"sqlite+aiosqlite:///{(BACKEND_DIR / 'jobscout.db').as_posix()}"

        if raw.startswith("sqlite+aiosqlite:///./") or raw == "sqlite+aiosqlite:///jobscout.db":
            filename = raw.split("sqlite+aiosqlite:///")[-1].lstrip("./")
            return f"sqlite+aiosqlite:///{(BACKEND_DIR / filename).as_posix()}"

        if raw.startswith("postgres://"):
            return raw.replace("postgres://", "postgresql+asyncpg://", 1)
        if raw.startswith("postgresql://"):
            return raw.replace("postgresql://", "postgresql+asyncpg://", 1)
        if raw.startswith("postgresql+psycopg2://"):
            return raw.replace("postgresql+psycopg2://", "postgresql+asyncpg://", 1)
        return raw

    @property
    def sync_database_url(self) -> str:
        url = self.async_database_url
        if url.startswith("postgresql+asyncpg://"):
            return url.replace("postgresql+asyncpg://", "postgresql+psycopg2://", 1)
        if url.startswith("sqlite+aiosqlite:///"):
            return url.replace("sqlite+aiosqlite:///", "sqlite:///", 1)
        return url

    @property
    def is_sqlite(self) -> bool:
        return self.async_database_url.startswith("sqlite")

    @property
    def cors_origins(self) -> List[str]:
        origins = [o.strip().rstrip("/") for o in (self.ALLOWED_ORIGINS or "").split(",") if o.strip()]
        if self.FRONTEND_URL:
            furl = self.FRONTEND_URL.strip().rstrip("/")
            if furl and furl not in origins:
                origins.append(furl)
        return origins or ["http://localhost:3000", "http://127.0.0.1:3000"]


@lru_cache()
def get_settings() -> Settings:
    return Settings()
