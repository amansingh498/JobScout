import asyncio
from datetime import datetime
from typing import List, Set, Dict
from sqlalchemy import select

from backend.database.database import async_session
from backend.database.models import SearchRequestModel, JobModel, JobPortalModel, SavedJobModel
from backend.schemas.job import Job, PortalQueryStatus
from backend.schemas.preferences import UserPreferences
from backend.services.portal_registry import ensure_portals_seeded
from backend.services.discovery_service import MultiPortalDiscoveryService
from backend.services.extraction_service import ExtractionService
from backend.services.missing_field_service import MissingFieldService
from backend.services.research_service import ResearchService
from backend.services.matching_service import MatchingService
from backend.services.ghost_job_service import GhostJobAuditorService
from backend.services.action_center_service import ActionCenterService
from backend.services.ranking_service import RankingService


async def run_job_research_agent(search_id: str, preferences: UserPreferences):
    """
    Main Autonomous Orchestrator:
    1. Seed/load enabled job portals & existing seen jobs from persistent DB
    2. Discover live jobs concurrently across 10 portals (sector-aware)
    3. Extract & deduplicate structured job listings
    4. Flag missing critical fields
    5. Run DB-cached + live web research concurrently
    6. Compute deterministic scores, real-age ghost job audits & dynamic action center blueprints
    7. Persist jobs to the `jobs` table, rank, and store search results
    """

    async def update_status(
        status: str,
        step_msg: str,
        step_idx: int,
        jobs: List[Job] = None,
        portals_queried: List[PortalQueryStatus] = None,
        new_jobs_count: int = 0,
        error: str = None,
    ):
        async with async_session() as session:
            stmt = select(SearchRequestModel).where(SearchRequestModel.search_id == search_id)
            record = (await session.execute(stmt)).scalars().first()
            if record:
                record.status = status
                record.current_step = step_msg
                record.step_index = step_idx
                record.sector = preferences.sector
                if portals_queried is not None:
                    record.portals_queried = [p.model_dump() for p in portals_queried]
                if jobs is not None:
                    record.jobs = [j.model_dump(mode="json") for j in jobs]
                    record.total_jobs_count = len(jobs)
                    record.new_jobs_count = new_jobs_count
                if error:
                    record.error = error
                await session.commit()

    try:
        # Step 1: Load portals & persistent seen keys
        await update_status("processing", "Initializing persistent DB & job portal connectors...", 1)
        portal_rows = await ensure_portals_seeded()
        enabled_portal_ids: Set[str] = {p.portal_id for p in portal_rows if p.enabled}

        existing_jobs_map: Dict[str, JobModel] = {}
        saved_status_map: Dict[str, str] = {}
        async with async_session() as session:
            search_row = (
                await session.execute(select(SearchRequestModel).where(SearchRequestModel.search_id == search_id))
            ).scalars().first()
            owner_user_id = search_row.user_id if search_row else None

            job_rows = (await session.execute(select(JobModel))).scalars().all()
            existing_jobs_map = {row.dedup_key: row for row in job_rows}
            saved_stmt = select(SavedJobModel)
            if owner_user_id:
                saved_stmt = saved_stmt.where(SavedJobModel.user_id == owner_user_id)
            saved_rows = (await session.execute(saved_stmt)).scalars().all()
            saved_status_map = {row.job_id: row.status for row in saved_rows}

        # Step 2: Multi-portal discovery
        role_summary = ", ".join(preferences.target_roles[:2]) or "All Roles"
        await update_status(
            "processing",
            f"Searching {len(preferences.portals) or len(enabled_portal_ids)} portals for '{role_summary}' ({preferences.sector})...",
            2,
        )
        discovery_service = MultiPortalDiscoveryService()
        raw_jobs, portal_statuses = await discovery_service.discover(
            prefs=preferences,
            enabled_portal_ids=enabled_portal_ids,
            seen_dedup_keys=set(existing_jobs_map.keys()),
            limit=18,
        )

        # Persist portal sync telemetry
        async with async_session() as session:
            now = datetime.utcnow()
            for ps in portal_statuses:
                row = (
                    await session.execute(select(JobPortalModel).where(JobPortalModel.portal_id == ps.portal_id))
                ).scalars().first()
                if row:
                    row.last_synced_at = now
                    row.last_status = ps.status
                    row.last_error = ps.error
                    if ps.jobs_found > 0:
                        row.total_jobs_fetched = (row.total_jobs_fetched or 0) + ps.jobs_found
            await session.commit()

        # Step 3: Extraction & Dedup (preserving existing DB timestamps / IDs)
        await update_status(
            "processing",
            f"Extracting structured fields from {len(raw_jobs)} listings across portals...",
            3,
            portals_queried=portal_statuses,
        )
        extractor = ExtractionService()
        extract_sem = asyncio.Semaphore(5)

        async def _extract_with_limit(rj):
            async with extract_sem:
                return await extractor.extract_job_data(rj)

        extracted_list = await asyncio.gather(*[_extract_with_limit(rj) for rj in raw_jobs])

        seen_keys = set()
        structured_jobs: List[Job] = []
        now = datetime.utcnow()
        new_jobs_count = 0

        for job in extracted_list:
            if job.dedup_key in seen_keys:
                continue
            seen_keys.add(job.dedup_key)

            existing = existing_jobs_map.get(job.dedup_key)
            if existing:
                job.id = existing.id
                job.first_seen_at = existing.first_seen_at or now
                job.last_seen_at = now
                job.seen_count = (existing.seen_count or 1) + 1
                job.is_new = False
                job.saved_status = saved_status_map.get(existing.id)
                # Preserve previously researched values if missing on re-fetch
                if not job.stipend_min and existing.stipend_min:
                    job.stipend_min = existing.stipend_min
                    job.stipend_max = existing.stipend_max
                if not job.salary_min and existing.salary_min:
                    job.salary_min = existing.salary_min
                    job.salary_max = existing.salary_max
                if not job.location and existing.location:
                    job.location = existing.location
                if not job.work_mode and existing.work_mode:
                    job.work_mode = existing.work_mode
            else:
                job.first_seen_at = now
                job.last_seen_at = now
                job.seen_count = 1
                job.is_new = True
                new_jobs_count += 1

            structured_jobs.append(job)

        # Step 4: Missing field detection
        await update_status(
            "processing",
            "Detecting missing compensation, location & work mode fields...",
            4,
            portals_queried=portal_statuses,
        )
        for job in structured_jobs:
            MissingFieldService.detect_missing_fields(job)

        # Step 5: Concurrent DB-cached + live web research
        await update_status(
            "processing",
            "Researching verified web evidence & checking persistent research cache...",
            5,
            portals_queried=portal_statuses,
        )
        researcher = ResearchService()
        research_sem = asyncio.Semaphore(5)

        async def _research_job(job: Job):
            if not job.missing_fields:
                return
            async with research_sem:
                try:
                    await asyncio.wait_for(researcher.research_missing_fields(job), timeout=10.0)
                except Exception as exc:
                    print(f"Warning: research skipped/timed out for {job.company}: {exc}")

        await asyncio.gather(*[_research_job(j) for j in structured_jobs])

        # Step 6: Deterministic Scoring, Real-Age Ghost Audit & Action Center Intelligence
        await update_status(
            "processing",
            "Calculating match scores, auditing ghost-job signals & building tailored Action Centers...",
            6,
            portals_queried=portal_statuses,
        )
        intel_sem = asyncio.Semaphore(5)

        async def _enrich_job(job: Job):
            MatchingService.calculate_match_score(job, preferences)
            GhostJobAuditorService.audit_job(job)
            async with intel_sem:
                await ActionCenterService.generate_intelligence(job, preferences)

        await asyncio.gather(*[_enrich_job(j) for j in structured_jobs])

        # Step 7: Rank & Persist all jobs to persistent `jobs` table
        await update_status(
            "processing",
            "Persisting discovered opportunities to database & ranking results...",
            7,
            portals_queried=portal_statuses,
        )
        ranked_jobs = RankingService.rank_jobs(structured_jobs)

        async with async_session() as session:
            for job in ranked_jobs:
                existing_row = (
                    await session.execute(select(JobModel).where(JobModel.dedup_key == job.dedup_key))
                ).scalars().first()
                if existing_row:
                    existing_row.last_seen_at = now
                    existing_row.seen_count = job.seen_count
                    existing_row.portal_id = job.portal_id
                    existing_row.portal_name = job.portal_name
                    existing_row.sector = job.sector
                    existing_row.description = job.description
                    existing_row.location = job.location
                    existing_row.work_mode = job.work_mode
                    existing_row.employment_type = job.employment_type
                    existing_row.salary_min = job.salary_min
                    existing_row.salary_max = job.salary_max
                    existing_row.stipend_min = job.stipend_min
                    existing_row.stipend_max = job.stipend_max
                    existing_row.currency = job.currency
                    existing_row.skills = job.skills
                    existing_row.missing_fields = job.missing_fields
                    existing_row.research_results = [r.model_dump(mode="json") for r in job.research_results]
                    existing_row.confidence_score = job.confidence_score
                    existing_row.ghost_audit = job.ghost_audit.model_dump(mode="json") if job.ghost_audit else None
                    existing_row.interview_blueprint = job.interview_blueprint.model_dump(mode="json") if job.interview_blueprint else None
                else:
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
                            research_results=[r.model_dump(mode="json") for r in job.research_results],
                            confidence_score=job.confidence_score,
                            ghost_audit=job.ghost_audit.model_dump(mode="json") if job.ghost_audit else None,
                            interview_blueprint=job.interview_blueprint.model_dump(mode="json") if job.interview_blueprint else None,
                            posted_at=job.posted_at,
                            first_seen_at=job.first_seen_at or now,
                            last_seen_at=job.last_seen_at or now,
                            seen_count=job.seen_count,
                            is_active=True,
                        )
                    )
            await session.commit()

        await update_status(
            "completed",
            f"Completed! Discovered {len(ranked_jobs)} jobs ({new_jobs_count} brand new in DB).",
            7,
            jobs=ranked_jobs,
            portals_queried=portal_statuses,
            new_jobs_count=new_jobs_count,
        )

    except Exception as e:
        print(f"Error in run_job_research_agent: {e}")
        await update_status("failed", "Failed to process search request", 0, error=str(e))
