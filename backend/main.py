import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent
for p in [str(ROOT_DIR), str(BACKEND_DIR)]:
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.core.config import get_settings
from backend.core.logging import configure_logging, request_id_ctx
from backend.database.database import check_database_ready, init_db
from backend.services.portal_registry import ensure_portals_seeded
from backend.worker import in_process_worker
from backend.api.auth import router as auth_router
from backend.api.search import router as search_router
from backend.api.resume import router as resume_router
from backend.api.jobs import router as jobs_router
from backend.api.alerts import router as alerts_router

settings = get_settings()
logger = configure_logging(settings.LOG_LEVEL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await ensure_portals_seeded()
    if settings.RUN_IN_PROCESS_WORKER:
        logger.info("Starting in-process background queue worker (development mode)")
        in_process_worker.start_background()
    yield
    if settings.RUN_IN_PROCESS_WORKER:
        await in_process_worker.stop()


app = FastAPI(
    title="JobScout Autonomous Research Agent API",
    description="Production multi-portal job discovery, JWT-authenticated tracking, persistent worker queue, and sector research API.",
    version="2.2.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    token = request_id_ctx.set(req_id)
    try:
        response: Response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        return response
    finally:
        request_id_ctx.reset(token)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)

app.include_router(auth_router, prefix="/api")
app.include_router(auth_router)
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
        "version": "2.2.0",
        "env": settings.APP_ENV,
        "docs": "/docs",
        "liveness": "/healthz",
        "readiness": "/readyz",
    }


@app.get("/healthz")
@app.get("/api/healthz")
@app.get("/api/health")
async def liveness_check():
    return {
        "status": "ok",
        "service": "JobScout Backend",
        "version": "2.2.0",
        "env": settings.APP_ENV,
    }


@app.get("/readyz")
@app.get("/api/readyz")
async def readiness_check():
    db_ok = await check_database_ready()
    if not db_ok:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready", "database": "unreachable"},
        )
    return {"status": "ready", "database": "connected"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=settings.PORT, reload=True)
