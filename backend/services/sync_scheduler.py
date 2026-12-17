import asyncio
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
from sqlalchemy import select

from backend.database.database import async_session
from backend.database.models import (
    AlertRuleModel,
    JobAlertModel,
    JobModel,
    JobPortalModel,
    SyncLogModel,
)
from backend.schemas.job import Job
from backend.schemas.preferences import UserPreferences
from backend.services.discovery_service import MultiPortalDiscoveryService
from backend.services.extraction_service import ExtractionService
from backend.services.ghost_job_service import GhostJobAuditorService
from backend.services.matching_service import MatchingService
from backend.services.missing_field_service import MissingFieldService
from backend.services.portal_registry import ensure_portals_seeded


class SyncSchedulerService:
    """
    Background periodic portal sync & alert generation service.
    Runs inside FastAPI's lifespan without external broker dependencies.
    """

    def __init__(self):
        self._loop_task: Optional[asyncio.Task] = None
        self._active_sync_task: Optional[asyncio.Task] = None
        self._sync_lock = asyncio.Lock()
        self.is_syncing: bool = False
        self._stop_event = asyncio.Event()

    def start(self):
        if self._loop_task is None or self._loop_task.done():
            self._stop_event.clear()
            self._loop_task = asyncio.create_task(self._scheduler_loop())

    async def stop(self):
        self._stop_event.set()
        if self._loop_task and not self._loop_task.done():
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
        if self._active_sync_task and not self._active_sync_task.done():
            self._active_sync_task.cancel()
            try:
                await self._active_sync_task
            except asyncio.CancelledError:
                pass

    async def _scheduler_loop(self):
        """Checks every 60 seconds whether any enabled Watchlist Rule is due for sync."""
        try:
            await asyncio.sleep(15)
            while not self._stop_event.is_set():
                try:
                    due_ids = await self._get_due_rule_ids()
                    if due_ids and not self.is_syncing:
                        await self.run_sync(rule_ids=due_ids, trigger_type="scheduled")
                except Exception as exc:
                    print(f"[SyncScheduler] Loop check warning: {exc}")

                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=60.0)
                except asyncio.TimeoutError:
                    pass
        except asyncio.CancelledError:
            pass

    async def _get_due_rule_ids(self) -> List[str]:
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

    async def trigger_manual_sync(self, rule_id: Optional[str] = None) -> Dict[str, str]:
        from backend.services.task_queue import enqueue_sync_task

        if self.is_syncing:
            return {"status": "already_running", "message": "A portal sync is already in progress."}

        sync_id = str(uuid.uuid4())
        rule_ids = [rule_id] if rule_id else None
        qres = await enqueue_sync_task(
            rule_ids=rule_ids,
            trigger_type="manual",
            idempotency_key=f"manual-sync:{rule_id or 'all'}",
            sync_log_id=sync_id,
        )
        if not qres.get("enqueued"):
            return {"status": "already_running", "message": "A portal sync is already queued or running."}

        async with async_session() as session:
            session.add(
                SyncLogModel(
                    id=sync_id,
                    trigger_type="manual",
                    status="running",
                    started_at=datetime.utcnow(),
                )
            )
            await session.commit()

        return {"status": "queued", "sync_id": sync_id, "message": "Background portal sync queued."}

    @staticmethod
    def _rule_to_prefs(rule: AlertRuleModel) -> UserPreferences:
        return UserPreferences(
            target_roles=list(rule.target_roles or []),
            sector=rule.sector or "All Sectors",
            skills=list(rule.skills or []),
            preferred_locations=list(rule.preferred_locations or []),
            employment_type=rule.employment_type or "Any",
            remote_allowed=bool(rule.remote_allowed),
            exclude_seen=False,
        )

    async def run_sync(
        self,
        rule_ids: Optional[List[str]] = None,
        trigger_type: str = "scheduled",
        existing_sync_id: Optional[str] = None,
    ) -> str:
        async with self._sync_lock:
            self.is_syncing = True
            sync_id = existing_sync_id or str(uuid.uuid4())
            now = datetime.utcnow()

            async with async_session() as session:
                existing_log = (
                    await session.execute(select(SyncLogModel).where(SyncLogModel.id == sync_id))
                ).scalars().first()
                if not existing_log:
                    session.add(
                        SyncLogModel(
                            id=sync_id,
                            trigger_type=trigger_type,
                            status="running",
                            started_at=now,
                        )
                    )
                    await session.commit()

            try:
                portal_rows = await ensure_portals_seeded()
                enabled_portal_ids: Set[str] = {p.portal_id for p in portal_rows if p.enabled}

                async with async_session() as session:
                    if rule_ids:
                        target_rules = (
                            await session.execute(select(AlertRuleModel).where(AlertRuleModel.id.in_(rule_ids)))
                        ).scalars().all()
                    else:
                        target_rules = (
                            await session.execute(select(AlertRuleModel).where(AlertRuleModel.enabled.is_(True)))
                        ).scalars().all()

                    all_enabled_rules = (
                        await session.execute(select(AlertRuleModel).where(AlertRuleModel.enabled.is_(True)))
                    ).scalars().all()

                    existing_jobs = (await session.execute(select(JobModel))).scalars().all()
                    existing_map: Dict[str, JobModel] = {j.dedup_key: j for j in existing_jobs}

                    existing_alerts = (
                        await session.execute(select(JobAlertModel.rule_id, JobAlertModel.dedup_key))
                    ).all()
                    alerted_pairs: Set[tuple] = {(r_id, d_key) for r_id, d_key in existing_alerts}

                prefs_batches: List[UserPreferences] = []
                if target_rules:
                    # Deduplicate identical sector+roles queries if needed
                    for rule in target_rules:
                        prefs_batches.append(self._rule_to_prefs(rule))
                else:
                    prefs_batches.append(
                        UserPreferences(
                            target_roles=[],
                            sector="All Sectors",
                            preferred_locations=["Remote"],
                            employment_type="Any",
                            remote_allowed=True,
                        )
                    )

                discovery = MultiPortalDiscoveryService()
                extractor = ExtractionService()

                discovered_jobs_by_dkey: Dict[str, Job] = {}
                portals_with_hits: Set[str] = set()
                portal_totals: Dict[str, tuple] = {}

                for prefs in prefs_batches:
                    raw_jobs, portal_statuses = await discovery.discover(
                        prefs=prefs,
                        enabled_portal_ids=enabled_portal_ids,
                        seen_dedup_keys=set(existing_map.keys()),
                        limit=30,
                    )
                    for ps in portal_statuses:
                        if ps.jobs_found > 0:
                            portals_with_hits.add(ps.portal_id)
                        portal_totals[ps.portal_id] = (ps.status, ps.error, ps.jobs_found)

                    for rj in raw_jobs:
                        # Use fast heuristic extraction in background sweeps to preserve LLM quota
                        job = extractor._heuristic_extract(rj)
                        if job.dedup_key not in discovered_jobs_by_dkey:
                            MissingFieldService.detect_missing_fields(job)
                            discovered_jobs_by_dkey[job.dedup_key] = job

                # Persist portal sync telemetry & upsert jobs
                new_jobs_persisted = 0
                alerts_generated = 0
                persisted_jobs_list: List[Job] = []

                async with async_session() as session:
                    for pid, (p_status, p_err, p_count) in portal_totals.items():
                        prow = (
                            await session.execute(select(JobPortalModel).where(JobPortalModel.portal_id == pid))
                        ).scalars().first()
                        if prow:
                            prow.last_synced_at = now
                            prow.last_status = p_status
                            prow.last_error = p_err
                            if p_count > 0:
                                prow.total_jobs_fetched = (prow.total_jobs_fetched or 0) + p_count

                    for dkey, job in discovered_jobs_by_dkey.items():
                        existing_row = (
                            await session.execute(select(JobModel).where(JobModel.dedup_key == dkey))
                        ).scalars().first()

                        if existing_row:
                            job.id = existing_row.id
                            job.first_seen_at = existing_row.first_seen_at or now
                            job.last_seen_at = now
                            job.seen_count = (existing_row.seen_count or 1) + 1
                            job.is_new = False
                            GhostJobAuditorService.audit_job(job)

                            existing_row.last_seen_at = now
                            existing_row.seen_count = job.seen_count
                            existing_row.ghost_audit = job.ghost_audit.model_dump(mode="json") if job.ghost_audit else None
                        else:
                            job.first_seen_at = now
                            job.last_seen_at = now
                            job.seen_count = 1
                            job.is_new = True
                            GhostJobAuditorService.audit_job(job)
                            new_jobs_persisted += 1

                            session.add(
                                JobModel(
                                    id=job.id,
                                    dedup_key=job.dedup_key,
                                    portal_id=job.portal_id,
                                    portal_name=job.portal_name,
                                    sector=job.sector,
                                    title=job.title[:256],
                                    company=job.company[:128],
                                    description=job.description,
                                    location=job.location[:128] if job.location else None,
                                    work_mode=job.work_mode,
                                    employment_type=job.employment_type,
                                    salary_min=job.salary_min,
                                    salary_max=job.salary_max,
                                    stipend_min=job.stipend_min,
                                    stipend_max=job.stipend_max,
                                    currency=job.currency,
                                    skills=job.skills,
                                    source_url=job.source_url[:1024],
                                    missing_fields=job.missing_fields,
                                    research_results=[],
                                    confidence_score=1.0 if not job.missing_fields else 0.75,
                                    ghost_audit=job.ghost_audit.model_dump(mode="json") if job.ghost_audit else None,
                                    posted_at=job.posted_at,
                                    first_seen_at=now,
                                    last_seen_at=now,
                                    seen_count=1,
                                    is_active=True,
                                )
                            )
                        persisted_jobs_list.append(job)

                    # Evaluate all enabled Watchlist Rules against newly fetched jobs
                    rules_to_evaluate = target_rules if rule_ids else all_enabled_rules
                    for rule in rules_to_evaluate:
                        rule_prefs = self._rule_to_prefs(rule)
                        for job in persisted_jobs_list:
                            if rule.sector and rule.sector != "All Sectors" and job.sector != rule.sector:
                                continue
                            if (rule.id, job.dedup_key) in alerted_pairs:
                                continue

                            score, _ = MatchingService.calculate_match_score(job, rule_prefs)
                            if score >= (rule.min_match_score or 65.0):
                                alerted_pairs.add((rule.id, job.dedup_key))
                                alerts_generated += 1
                                session.add(
                                    JobAlertModel(
                                        id=str(uuid.uuid4()),
                                        user_id=rule.user_id,
                                        rule_id=rule.id,
                                        rule_name=rule.name,
                                        job_id=job.id,
                                        dedup_key=job.dedup_key,
                                        title=job.title[:256],
                                        company=job.company[:128],
                                        portal_name=job.portal_name,
                                        sector=job.sector,
                                        location=job.location[:128] if job.location else None,
                                        work_mode=job.work_mode,
                                        match_score=score,
                                        source_url=job.source_url[:1024],
                                        is_read=False,
                                        created_at=now,
                                    )
                                )

                        # Update rule.last_run_at
                        db_rule = (
                            await session.execute(select(AlertRuleModel).where(AlertRuleModel.id == rule.id))
                        ).scalars().first()
                        if db_rule:
                            db_rule.last_run_at = now

                    sync_row = (
                        await session.execute(select(SyncLogModel).where(SyncLogModel.id == sync_id))
                    ).scalars().first()
                    if sync_row:
                        sync_row.status = "completed"
                        sync_row.portals_synced = len(portals_with_hits)
                        sync_row.jobs_fetched = len(persisted_jobs_list)
                        sync_row.new_jobs_persisted = new_jobs_persisted
                        sync_row.alerts_generated = alerts_generated
                        sync_row.finished_at = datetime.utcnow()

                    await session.commit()

                return sync_id

            except Exception as exc:
                async with async_session() as session:
                    sync_row = (
                        await session.execute(select(SyncLogModel).where(SyncLogModel.id == sync_id))
                    ).scalars().first()
                    if sync_row:
                        sync_row.status = "failed"
                        sync_row.error = str(exc)[:400]
                        sync_row.finished_at = datetime.utcnow()
                        await session.commit()
                print(f"[SyncScheduler] Sync error: {exc}")
                return sync_id
            finally:
                self.is_syncing = False


sync_scheduler = SyncSchedulerService()
