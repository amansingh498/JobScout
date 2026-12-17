import os
import sys
from pathlib import Path

# Add project root and backend dir to sys.path so it works whether run from root or backend/
ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent
for p in [str(ROOT_DIR), str(BACKEND_DIR)]:
    if p not in sys.path:
        sys.path.insert(0, p)

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

from backend.database.database import init_db
from backend.services.portal_registry import ensure_portals_seeded
from backend.services.sync_scheduler import sync_scheduler
from backend.api.search import router as search_router
from backend.api.resume import router as resume_router
from backend.api.jobs import router as jobs_router
from backend.api.alerts import router as alerts_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await ensure_portals_seeded()
    sync_scheduler.start()
    yield
    await sync_scheduler.stop()


app = FastAPI(
    title="JobScout Autonomous Research Agent API",
    description="Multi-portal autonomous job discovery, background sync alerts, persistent storage, and sector-wise ranking API.",
    version="2.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=".*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers under /api and root aliases
app.include_router(search_router, prefix="/api")
app.include_router(search_router)
app.include_router(resume_router, prefix="/api")
app.include_router(resume_router)
app.include_router(jobs_router, prefix="/api")
app.include_router(jobs_router)
app.include_router(alerts_router, prefix="/api")
app.include_router(alerts_router)


@app.get("/")
async def root():
    return {
        "service": "JobScout Autonomous Research Agent Backend",
        "docs": "/docs",
        "health": "/api/health",
        "endpoints": {
            "create_search": "POST /api/search",
            "search_history": "GET /api/search",
            "get_search": "GET /api/search/{search_id}",
            "persisted_jobs": "GET /api/jobs",
            "portals": "GET /api/jobs/portals",
            "sectors": "GET /api/jobs/sectors",
            "alerts": "GET /api/alerts",
            "alert_rules": "GET /api/alerts/rules",
            "trigger_sync": "POST /api/alerts/sync",
        },
    }


@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "service": "JobScout Backend",
        "version": "2.1.0",
        "is_syncing": sync_scheduler.is_syncing,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
