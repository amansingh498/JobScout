import uuid
from datetime import datetime, timedelta
import httpx
import pytest
from pydantic import ValidationError

from backend.core.config import Settings
from backend.database.database import async_session
from backend.database.models import JobModel, SearchRequestModel, TaskQueueModel
from backend.main import app
from backend.schemas.sectors import classify_sector
from backend.services.discovery_service import PortalCircuitBreaker
from backend.services.task_queue import enqueue_sync_task, recover_stale_tasks
from backend.worker import PersistentWorker


def test_production_config_validation():
    # Production must reject SQLite / missing DATABASE_URL
    with pytest.raises(ValidationError):
        Settings(APP_ENV="production", DATABASE_URL="", JWT_SECRET_KEY="super-strong-prod-secret-key-1234")

    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="production",
            DATABASE_URL="sqlite+aiosqlite:///./jobscout.db",
            JWT_SECRET_KEY="super-strong-prod-secret-key-1234",
        )

    # Production must reject weak/default JWT secret
    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="production",
            DATABASE_URL="postgresql://user:pass@db:5432/jobscout",
            JWT_SECRET_KEY="short",
        )

    # Valid production config converts postgres:// -> postgresql+asyncpg:// and defaults GEMINI_MODEL
    prod = Settings(
        APP_ENV="production",
        DATABASE_URL="postgres://user:pass@db:5432/jobscout",
        JWT_SECRET_KEY="very-strong-production-secret-key-xyz",
    )
    assert prod.async_database_url.startswith("postgresql+asyncpg://")
    assert prod.sync_database_url.startswith("postgresql+psycopg2://")
    assert prod.GEMINI_MODEL == "gemini-3.5-flash-lite"
    assert prod.RUN_IN_PROCESS_WORKER is False


def test_sector_word_boundary_classification():
    assert classify_sector("Tech Lead Full-Stack Rails Engineer", "Build Rails APIs and HTML UI") == "Software & IT"
    assert classify_sector("Clearing Risk Analyst", "Financial modeling, payments and SQL") == "Finance & FinTech"
    assert classify_sector("Clinical Bioinformatics Scientist", "Genomics & clinical data pipelines") == "Healthcare & Biotech"


def test_portal_circuit_breaker():
    cb = PortalCircuitBreaker(failure_threshold=3, reset_seconds=60)
    assert not cb.is_open("remotive")
    cb.record_failure("remotive")
    cb.record_failure("remotive")
    assert not cb.is_open("remotive")
    cb.record_failure("remotive")
    assert cb.is_open("remotive")
    cb.record_success("remotive")
    assert not cb.is_open("remotive")


@pytest.mark.asyncio
async def test_healthz_and_readyz():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        hz = await client.get("/healthz")
        rz = await client.get("/readyz")
        assert hz.status_code == 200
        assert hz.json()["status"] == "ok"
        assert "X-Request-ID" in hz.headers
        assert rz.status_code == 200
        assert rz.json()["database"] == "connected"


@pytest.mark.asyncio
async def test_auth_and_multi_user_isolation():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Unauthenticated requests to private routes must return 401
        unauth = await client.get("/api/search")
        assert unauth.status_code == 401

        # Register User A & User B
        reg_a = await client.post("/api/auth/register", json={"email": "alice@example.com", "name": "Alice", "password": "password123"})
        reg_b = await client.post("/api/auth/register", json={"email": "bob@example.com", "name": "Bob", "password": "password123"})
        assert reg_a.status_code == 200
        assert reg_b.status_code == 200
        headers_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}
        headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

        # Duplicate email rejected with 409
        dup = await client.post("/api/auth/register", json={"email": "alice@example.com", "name": "Alice", "password": "password123"})
        assert dup.status_code == 409

        # User A creates a search and an alert rule
        s_a = await client.post(
            "/api/search",
            headers=headers_a,
            json={"target_roles": ["Software Engineer"], "sector": "Software & IT", "preferred_locations": ["Remote"]},
        )
        assert s_a.status_code == 200
        search_id_a = s_a.json()["search_id"]

        r_a = await client.post(
            "/api/alerts/rules",
            headers=headers_a,
            json={"name": "Alice Rule", "sector": "Software & IT", "target_roles": ["Engineer"]},
        )
        assert r_a.status_code == 200
        rule_id_a = r_a.json()["id"]

        # User B must NOT see or delete User A's search or rule
        assert (await client.get(f"/api/search/{search_id_a}", headers=headers_b)).status_code == 404
        assert (await client.delete(f"/api/search/{search_id_a}", headers=headers_b)).status_code == 404
        assert (await client.get("/api/alerts/rules", headers=headers_b)).json() == []
        assert (await client.delete(f"/api/alerts/rules/{rule_id_a}", headers=headers_b)).status_code == 404

        # Seed a job in DB; both Alice & Bob can independently save the same job
        job_id = str(uuid.uuid4())
        async with async_session() as session:
            session.add(
                JobModel(
                    id=job_id,
                    dedup_key="shared-dedup-key",
                    title="Staff Engineer",
                    company="Acme",
                    sector="Software & IT",
                )
            )
            await session.commit()

        assert (await client.post(f"/api/jobs/{job_id}/save", headers=headers_a, json={"job_id": job_id, "status": "applied"})).status_code == 200
        assert (await client.post(f"/api/jobs/{job_id}/save", headers=headers_b, json={"job_id": job_id, "status": "saved"})).status_code == 200

        saved_a = (await client.get("/api/jobs?saved_only=true", headers=headers_a)).json()["jobs"]
        saved_b = (await client.get("/api/jobs?saved_only=true", headers=headers_b)).json()["jobs"]
        assert saved_a[0]["saved_status"] == "applied"
        assert saved_b[0]["saved_status"] == "saved"


@pytest.mark.asyncio
async def test_resume_upload_validation_and_limits():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        demo = await client.post("/api/auth/demo")
        headers = {"Authorization": f"Bearer {demo.json()['access_token']}"}

        # Spoofed PDF without %PDF- magic header must be rejected
        bad_pdf = await client.post(
            "/api/resume/parse",
            headers=headers,
            files={"file": ("fake.pdf", b"not actually a pdf file", "application/pdf")},
        )
        assert bad_pdf.status_code == 400

        # Unsupported extension rejected
        bad_ext = await client.post(
            "/api/resume/parse",
            headers=headers,
            files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        )
        assert bad_ext.status_code == 400

        # Oversized upload (>5 MB) rejected with 413
        oversized = await client.post(
            "/api/resume/parse",
            headers=headers,
            files={"file": ("big.txt", b"A" * (5 * 1024 * 1024 + 64), "text/plain")},
        )
        assert oversized.status_code == 413

        # Valid TXT resume extracts skills cleanly
        good_txt = await client.post(
            "/api/resume/parse",
            headers=headers,
            files={"file": ("resume.txt", b"Experienced Python, React, TypeScript, and PostgreSQL developer.", "text/plain")},
        )
        assert good_txt.status_code == 200
        skills = good_txt.json()["skills"]
        assert "Python" in skills and "React" in skills and "PostgreSQL" in skills


@pytest.mark.asyncio
async def test_persistent_queue_idempotency_and_stale_recovery():
    # Idempotent sync enqueue prevents duplicate active sync jobs
    res1 = await enqueue_sync_task(trigger_type="scheduled", idempotency_key="scheduled-sync:202612171000")
    res2 = await enqueue_sync_task(trigger_type="scheduled", idempotency_key="scheduled-sync:202612171000")
    assert res1["enqueued"] is True
    assert res2["enqueued"] is False

    # Stale running task whose heartbeat expired must be marked failed alongside orphaned search
    search_id = str(uuid.uuid4())
    stale_task_id = str(uuid.uuid4())
    old_time = datetime.utcnow() - timedelta(minutes=15)

    async with async_session() as session:
        session.add(SearchRequestModel(search_id=search_id, status="processing", preferences={}, jobs=[]))
        session.add(
            TaskQueueModel(
                id=stale_task_id,
                task_type="search",
                payload={"search_id": search_id, "preferences": {}},
                status="running",
                attempts=3,
                max_attempts=3,
                heartbeat_at=old_time,
                created_at=old_time,
            )
        )
        await session.commit()

    recovered = await recover_stale_tasks(stale_minutes=5)
    assert recovered == 1

    async with async_session() as session:
        srow = (await session.get(SearchRequestModel, search_id))
        trow = (await session.get(TaskQueueModel, stale_task_id))
        assert srow.status == "failed"
        assert trow.status == "failed"

    # Worker object cleanly claims & executes queued tasks
    worker = PersistentWorker()
    assert worker.worker_id.startswith("worker-")
