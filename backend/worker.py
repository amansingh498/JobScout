import asyncio
import os
import signal
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy import select
from backend.core.logging import logger
from backend.database.database import async_session, init_db
from backend.database.models import AlertRuleModel
from backend.schemas.preferences import UserPreferences
from backend.services.agent_orchestrator import run_job_research_agent
from backend.services.portal_registry import ensure_portals_seeded
from backend.services.sync_scheduler import sync_scheduler
from backend.services.task_queue import (
    claim_next_task,
    complete_task,
    enqueue_sync_task,
    fail_task,
    recover_stale_tasks,
    update_task_heartbeat,
)


class PersistentWorker:
    """
    Dedicated background queue worker + due-rule scheduler.
    Run standalone in production (`python -m backend.worker`) or in-process in dev.
    """

    def __init__(self):
        self.worker_id = f"worker-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self._stop_event = asyncio.Event()
        self._consumer_task: Optional[asyncio.Task] = None
        self._scheduler_task: Optional[asyncio.Task] = None

    def start_background(self):
        self._stop_event.clear()
        if self._consumer_task is None or self._consumer_task.done():
            self._consumer_task = asyncio.create_task(self._consume_loop())
        if self._scheduler_task is None or self._scheduler_task.done():
            self._scheduler_task = asyncio.create_task(self._schedule_loop())

    async def stop(self):
        self._stop_event.set()
        for t in (self._consumer_task, self._scheduler_task):
            if t and not t.done():
                t.cancel()
                try:
                    await t
                except asyncio.CancelledError:
                    pass

    async def _heartbeat_loop(self, task_id: str, stop_hb: asyncio.Event):
        while not stop_hb.is_set():
            try:
                await asyncio.wait_for(stop_hb.wait(), timeout=15.0)
            except asyncio.TimeoutError:
                try:
                    await update_task_heartbeat(task_id)
                except Exception:
                    pass

    async def _process_one(self) -> bool:
        task = await claim_next_task(self.worker_id)
        if not task:
            return False

        stop_hb = asyncio.Event()
        hb_task = asyncio.create_task(self._heartbeat_loop(task.id, stop_hb))
        try:
            payload = task.payload or {}
            if task.task_type == "search":
                prefs = UserPreferences(**payload["preferences"])
                await run_job_research_agent(payload["search_id"], prefs)
            elif task.task_type == "portal_sync":
                await sync_scheduler.run_sync(
                    rule_ids=payload.get("rule_ids"),
                    trigger_type=payload.get("trigger_type", "scheduled"),
                    existing_sync_id=payload.get("sync_log_id"),
                )
            await complete_task(task.id)
        except Exception as exc:
            logger.error(f"Worker task {task.id} ({task.task_type}) failed: {exc}")
            await fail_task(task.id, str(exc))
        finally:
            stop_hb.set()
            hb_task.cancel()
            try:
                await hb_task
            except asyncio.CancelledError:
                pass
        return True

    async def _consume_loop(self):
        await asyncio.sleep(1)
        try:
            recovered = await recover_stale_tasks()
            if recovered:
                logger.info(f"Recovered {recovered} stale tasks from previous worker session")
        except Exception as exc:
            logger.warning(f"Stale task recovery warning: {exc}")

        last_recover = datetime.utcnow()
        while not self._stop_event.is_set():
            try:
                did_work = await self._process_one()
                if (datetime.utcnow() - last_recover) > timedelta(minutes=2):
                    await recover_stale_tasks()
                    last_recover = datetime.utcnow()
                if not did_work:
                    try:
                        await asyncio.wait_for(self._stop_event.wait(), timeout=1.0)
                    except asyncio.TimeoutError:
                        pass
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning(f"Worker consume loop error: {exc}")
                await asyncio.sleep(2.0)

    async def _schedule_loop(self):
        await asyncio.sleep(15)
        while not self._stop_event.is_set():
            try:
                due_ids = await self._get_due_rule_ids()
                if due_ids:
                    minute_bucket = datetime.utcnow().strftime("%Y%m%d%H%M")
                    await enqueue_sync_task(
                        rule_ids=due_ids,
                        trigger_type="scheduled",
                        idempotency_key=f"scheduled-sync:{minute_bucket}",
                    )
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning(f"Worker schedule loop error: {exc}")

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=60.0)
            except asyncio.TimeoutError:
                pass

    @staticmethod
    async def _get_due_rule_ids() -> List[str]:
        now = datetime.utcnow()
        due: List[str] = []
        async with async_session() as session:
            rules = (
                await session.execute(select(AlertRuleModel).where(AlertRuleModel.enabled.is_(True)))
            ).scalars().all()
            for r in rules:
                interval = max(5, r.sync_interval_minutes or 60)
                if r.last_run_at is None or (now - r.last_run_at) >= timedelta(minutes=interval):
                    due.append(r.id)
        return due


in_process_worker = PersistentWorker()


async def run_standalone_worker():
    await init_db()
    await ensure_portals_seeded()
    worker = PersistentWorker()
    logger.info(f"Starting standalone JobScout worker ({worker.worker_id})")

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, worker._stop_event.set)
        except NotImplementedError:
            pass

    worker.start_background()
    await worker._stop_event.wait()
    await worker.stop()


if __name__ == "__main__":
    asyncio.run(run_standalone_worker())
