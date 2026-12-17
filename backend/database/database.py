import os
from pathlib import Path
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _resolve_database_url() -> str:
    raw_url = os.getenv("DATABASE_URL", "").strip()
    if not raw_url:
        return f"sqlite+aiosqlite:///{(BACKEND_DIR / 'jobscout.db').as_posix()}"

    # Anchor relative SQLite paths to backend/ so root vs backend/ execution shares one persistent DB
    if raw_url.startswith("sqlite+aiosqlite:///./") or raw_url == "sqlite+aiosqlite:///jobscout.db":
        filename = raw_url.split("sqlite+aiosqlite:///")[-1].lstrip("./")
        return f"sqlite+aiosqlite:///{(BACKEND_DIR / filename).as_posix()}"
    return raw_url


DATABASE_URL = _resolve_database_url()

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    future=True,
)

async_session = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

Base = declarative_base()


async def get_db():
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


async def _migrate_sqlite_columns(conn):
    """Safely add newly introduced columns to pre-existing SQLite tables."""
    migrations = {
        "search_requests": [
            ("sector", "VARCHAR(64)"),
            ("portals_queried", "JSON"),
            ("new_jobs_count", "INTEGER DEFAULT 0"),
            ("total_jobs_count", "INTEGER DEFAULT 0"),
        ],
        "jobs": [
            ("portal_id", "VARCHAR(64)"),
            ("portal_name", "VARCHAR(128)"),
            ("sector", "VARCHAR(64)"),
            ("currency", "VARCHAR(16) DEFAULT 'INR'"),
            ("posted_at", "DATETIME"),
            ("first_seen_at", "DATETIME"),
            ("last_seen_at", "DATETIME"),
            ("seen_count", "INTEGER DEFAULT 1"),
            ("is_active", "BOOLEAN DEFAULT 1"),
        ],
    }

    for table_name, columns in migrations.items():
        res = await conn.execute(text(f"PRAGMA table_info({table_name})"))
        existing = {row[1] for row in res.fetchall()}
        if not existing:
            continue
        for col_name, col_type in columns:
            if col_name not in existing:
                await conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"))


async def init_db():
    # Ensure all model classes are registered on Base.metadata before create_all
    import backend.database.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if DATABASE_URL.startswith("sqlite"):
            await _migrate_sqlite_columns(conn)
