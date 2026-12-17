import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, Optional
from sqlalchemy import select, update

from backend.core.config import get_settings
from backend.database.database import async_session
from backend.database.models import SearchRequestModel, SyncLogModel, TaskQueueModel


async def enqueue_search_task(search_id: str, preferences: Dict[str, Any]) -> str:
    task_id = str(uuid.uuid4())
    async with async_session() as session:
        session.add(
            TaskQueueModel(
                id=task_id,
                task_type="search",
                payload={"search_id": search_id, "preferences": preferences},
                idempotency_key=f"search:{search_id}",
                status="queued",
                created_at=datetime.utcnow(),
            )
        )
        await session.commit()
    return task_id


async def enqueue_sync_task(
    rule_ids: Optional[list] = None,
    trigger_type: str = "manual",
    idempotency_key: Optional[str] = None,
    sync_log_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Idempotently enqueue a portal sync job so multiple workers/requests never run duplicate syncs."""
    async with async_session() as session:
        if idempotency_key:
            existing = (
                await session.execute(
                    select(TaskQueueModel).where(
                        TaskQueueModel.idempotency_key == idempotency_key,
                        TaskQueueModel.status.in_(["queued", "running"]),
                    )
                )
            ).scalars().first()
            if existing:
                return {"enqueued": False, "task_id": existing.id, "status": existing.status}

        # Also prevent overlapping manual/scheduled portal syncs globally while one is active
        active_sync = (
            await session.execute(
                select(TaskQueueModel).where(
                    TaskQueueModel.task_type == "portal_sync",
                    TaskQueueModel.status.in_(["queued", "running"]),
                )
            )
        ).scalars().first()
        if active_sync:
            return {"enqueued": False, "task_id": active_sync.id, "status": active_sync.status}

        task_id = str(uuid.uuid4())
        session.add(
            TaskQueueModel(
                id=task_id,
                task_type="portal_sync",
                payload={
                    "rule_ids": rule_ids,
                    "trigger_type": trigger_type,
                    "sync_log_id": sync_log_id,
                },
                idempotency_key=idempotency_key,
                status="queued",
                created_at=datetime.utcnow(),
            )
        )
        await session.commit()
    return {"enqueued": True, "task_id": task_id, "status": "queued"}


async def claim_next_task(worker_id: str) -> Optional[TaskQueueModel]:
    """Atomically claim the oldest queued task across single or multiple workers."""
    settings = get_settings()
    now = datetime.utcnow()

    async with async_session() as session:
        if not settings.is_sqlite:
            stmt = (
                select(TaskQueueModel)
                .where(TaskQueueModel.status == "queued")
                .order_by(TaskQueueModel.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            task = (await session.execute(stmt)).scalars().first()
            if not task:
                return None
            task.status = "running"
            task.worker_id = worker_id
            task.started_at = now
            task.heartbeat_at = now
            task.attempts = (task.attempts or 0) + 1
            await session.commit()
            await session.refresh(task)
            return task

        # SQLite atomic compare-and-set
        candidate = (
            await session.execute(
                select(TaskQueueModel)
                .where(TaskQueueModel.status == "queued")
                .order_by(TaskQueueModel.created_at)
                .limit(1)
            )
        ).scalars().first()
        if not candidate:
            return None

        res = await session.execute(
            update(TaskQueueModel)
            .where(TaskQueueModel.id == candidate.id, TaskQueueModel.status == "queued")
            .values(
                status="running",
                worker_id=worker_id,
                started_at=now,
                heartbeat_at=now,
                attempts=(candidate.attempts or 0) + 1,
            )
        )
        await session.commit()
        if res.rowcount == 0:
            return None
        refreshed = (
            await session.execute(select(TaskQueueModel).where(TaskQueueModel.id == candidate.id))
        ).scalars().first()
        return refreshed


async def update_task_heartbeat(task_id: str) -> None:
    async with async_session() as session:
        await session.execute(
            update(TaskQueueModel)
            .where(TaskQueueModel.id == task_id, TaskQueueModel.status == "running")
            .values(heartbeat_at=datetime.utcnow())
        )
        await session.commit()


async def complete_task(task_id: str) -> None:
    async with async_session() as session:
        await session.execute(
            update(TaskQueueModel)
            .where(TaskQueueModel.id == task_id)
            .values(status="completed", finished_at=datetime.utcnow())
        )
        await session.commit()


async def fail_task(task_id: str, error: str) -> None:
    async with async_session() as session:
        task = (await session.execute(select(TaskQueueModel).where(TaskQueueModel.id == task_id))).scalars().first()
        if not task:
            return
        if (task.attempts or 1) < (task.max_attempts or 3):
            task.status = "queued"
            task.error = error[:400]
        else:
            task.status = "failed"
            task.error = error[:400]
            task.finished_at = datetime.utcnow()
        await session.commit()


async def recover_stale_tasks(stale_minutes: int = 5) -> int:
    """
    Reap orphaned 'running' tasks whose heartbeat expired (e.g. after container restart)
    so searches and sync logs never stay stuck in 'running' / 'processing' forever.
    """
    cutoff = datetime.utcnow() - timedelta(minutes=stale_minutes)
    recovered = 0
    async with async_session() as session:
        stale_tasks = (
            await session.execute(
                select(TaskQueueModel).where(
                    TaskQueueModel.status == "running",
                    TaskQueueModel.heartbeat_at < cutoff,
                )
            )
        ).scalars().all()

        for t in stale_tasks:
            recovered += 1
            if (t.attempts or 1) < (t.max_attempts or 3):
                t.status = "queued"
                t.error = "Recovered after worker restart"
            else:
                t.status = "failed"
                t.finished_at = datetime.utcnow()
                t.error = "Task timed out after worker restart"
                if t.task_type == "search" and (t.payload or {}).get("search_id"):
                    await session.execute(
                        update(SearchRequestModel)
                        .where(
                            SearchRequestModel.search_id == t.payload["search_id"],
                            SearchRequestModel.status.in_(["pending", "processing"]),
                        )
                        .values(status="failed", error="Worker restarted before completion")
                    )
                elif t.task_type == "portal_sync" and (t.payload or {}).get("sync_log_id"):
                    await session.execute(
                        update(SyncLogModel)
                        .where(
                            SyncLogModel.id == t.payload["sync_log_id"],
                            SyncLogModel.status == "running",
                        )
                        .values(status="failed", error="Worker restarted before completion", finished_at=datetime.utcnow())
                    )
        await session.commit()
    return recovered
