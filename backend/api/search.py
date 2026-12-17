import uuid
from typing import List
from fastapi import APIRouter, BackgroundTasks, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from backend.schemas.preferences import UserPreferences
from backend.schemas.job import SearchRequest, Job, PortalQueryStatus, SearchHistoryItem
from backend.database.database import get_db
from backend.database.models import SearchRequestModel, SavedJobModel
from backend.services.agent_orchestrator import run_job_research_agent

router = APIRouter(prefix="/search", tags=["search"])


@router.post("", response_model=dict)
@router.post("/", response_model=dict)
async def create_search(
    preferences: UserPreferences,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    search_id = str(uuid.uuid4())
    search_record = SearchRequestModel(
        search_id=search_id,
        status="pending",
        preferences=preferences.model_dump(),
        jobs=[],
        current_step="Request queued for multi-portal autonomous research...",
        step_index=0,
        sector=preferences.sector,
        portals_queried=[],
        new_jobs_count=0,
        total_jobs_count=0,
    )
    db.add(search_record)
    await db.commit()

    background_tasks.add_task(run_job_research_agent, search_id, preferences)

    return {
        "search_id": search_id,
        "status": "processing",
        "message": "Multi-portal job research agent dispatched",
    }


@router.get("", response_model=List[SearchHistoryItem])
@router.get("/", response_model=List[SearchHistoryItem])
async def list_search_history(limit: int = 20, db: AsyncSession = Depends(get_db)):
    stmt = select(SearchRequestModel).order_by(desc(SearchRequestModel.created_at)).limit(limit)
    records = (await db.execute(stmt)).scalars().all()
    history: List[SearchHistoryItem] = []
    for r in records:
        prefs = r.preferences or {}
        history.append(
            SearchHistoryItem(
                search_id=r.search_id,
                status=r.status,
                sector=r.sector or prefs.get("sector") or "All Sectors",
                target_roles=prefs.get("target_roles") or [],
                preferred_locations=prefs.get("preferred_locations") or [],
                employment_type=prefs.get("employment_type") or "Any",
                total_jobs_count=r.total_jobs_count or len(r.jobs or []),
                new_jobs_count=r.new_jobs_count or 0,
                created_at=r.created_at,
            )
        )
    return history


@router.get("/{search_id}", response_model=SearchRequest)
async def get_search_status(search_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(SearchRequestModel).where(SearchRequestModel.search_id == search_id)
    record = (await db.execute(stmt)).scalars().first()

    if not record:
        raise HTTPException(status_code=404, detail="Search request not found")

    saved_rows = (await db.execute(select(SavedJobModel))).scalars().all()
    saved_map = {s.job_id: s.status for s in saved_rows}

    jobs: List[Job] = []
    for j_dict in record.jobs or []:
        job = Job(**j_dict)
        if job.id in saved_map:
            job.saved_status = saved_map[job.id]
        jobs.append(job)

    portals_queried = [PortalQueryStatus(**p) for p in (record.portals_queried or [])]

    return SearchRequest(
        search_id=record.search_id,
        status=record.status,
        preferences=UserPreferences(**(record.preferences or {})),
        created_at=record.created_at,
        jobs=jobs,
        error=record.error,
        current_step=record.current_step,
        step_index=record.step_index,
        sector=record.sector or (record.preferences or {}).get("sector") or "All Sectors",
        portals_queried=portals_queried,
        new_jobs_count=record.new_jobs_count or 0,
        total_jobs_count=record.total_jobs_count or len(jobs),
    )


@router.delete("/{search_id}", response_model=dict)
async def delete_search_history(search_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(SearchRequestModel).where(SearchRequestModel.search_id == search_id)
    record = (await db.execute(stmt)).scalars().first()
    if not record:
        raise HTTPException(status_code=404, detail="Search request not found")
    await db.delete(record)
    await db.commit()
    return {"deleted": True, "search_id": search_id}
