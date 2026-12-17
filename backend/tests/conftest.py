import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ["APP_ENV"] = "test"
TEST_DB_PATH = (ROOT_DIR / "backend" / "tests" / "test_suite.db").as_posix()
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH}"
os.environ["JWT_SECRET_KEY"] = "test-suite-secret-key-at-least-32-chars"
os.environ["RUN_IN_PROCESS_WORKER"] = "false"

import pytest_asyncio

from backend.core.config import get_settings
from backend.core.rate_limit import _default_limiter, _strict_limiter

get_settings.cache_clear()

from backend.database.database import init_db, engine, Base
from backend.services.portal_registry import ensure_portals_seeded


@pytest_asyncio.fixture(scope="function", autouse=True)
async def clean_test_database():
    _default_limiter.reset()
    _strict_limiter.reset()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await init_db()
    await ensure_portals_seeded()
    yield
    await engine.dispose()
