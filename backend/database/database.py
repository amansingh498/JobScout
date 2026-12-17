from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base

from backend.core.config import get_settings


def _build_engine():
    settings = get_settings()
    url = settings.async_database_url
    if settings.is_sqlite:
        return create_async_engine(url, echo=False, future=True)

    return create_async_engine(
        url,
        echo=False,
        future=True,
        pool_pre_ping=True,
        pool_recycle=settings.DB_POOL_RECYCLE,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_use_lifo=True,
    )


engine = _build_engine()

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


async def check_database_ready() -> bool:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def _migrate_sqlite_columns(conn):
    """Safely add newly introduced columns to pre-existing SQLite tables."""
    migrations = {
        "search_requests": [
            ("user_id", "VARCHAR(64)"),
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
        "saved_jobs": [
            ("user_id", "VARCHAR(64)"),
        ],
        "alert_rules": [
            ("user_id", "VARCHAR(64)"),
        ],
        "job_alerts": [
            ("user_id", "VARCHAR(64)"),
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
    import backend.database.models  # noqa: F401

    settings = get_settings()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if settings.is_sqlite:
            await _migrate_sqlite_columns(conn)
