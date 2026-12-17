import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, desc, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.security import get_current_user, get_optional_user
from backend.database.database import get_db
from backend.database.models import JobModel, JobPortalModel, SavedJobModel, UserModel
from backend.schemas.job import (
    Job,
    PortalInfo,
    SavedJobPayload,
    GhostJobAudit,
    InterviewBlueprint,
)
from backend.schemas.research import ResearchEvidence
from backend.schemas.sectors import ALL_SECTORS_LABEL, list_sectors
from backend.services.portal_registry import ensure_portals_seeded

router = APIRouter(prefix="/jobs", tags=["jobs"])


class PortalTogglePayload(BaseModel):
    enabled: bool


def _model_to_job(row: JobModel, saved_status: Optional[str] = None) -> Job:
    return Job(
        id=row.id,
        title=row.title,
        company=row.company,
        description=row.description or "",
        portal_id=row.portal_id or "direct",
        portal_name=row.portal_name or "Career Portal",
        sector=row.sector or "Software & IT",
        location=row.location,
        work_mode=row.work_mode,
        employment_type=row.employment_type,
        salary_min=row.salary_min,
        salary_max=row.salary_max,
        stipend_min=row.stipend_min,
        stipend_max=row.stipend_max,
        currency=row.currency or "INR",
        skills=row.skills or [],
        source_url=row.source_url or "",
        dedup_key=row.dedup_key,
        missing_fields=row.missing_fields or [],
        research_results=[ResearchEvidence(**ev) for ev in (row.research_results or [])],
        confidence_score=row.confidence_score,
        ghost_audit=GhostJobAudit(**row.ghost_audit) if row.ghost_audit else None,
        interview_blueprint=InterviewBlueprint(**row.interview_blueprint) if row.interview_blueprint else None,
        posted_at=row.posted_at,
        first_seen_at=row.first_seen_at,
        last_seen_at=row.last_seen_at,
        seen_count=row.seen_count or 1,
        is_new=(row.seen_count or 1) == 1,
        saved_status=saved_status,
    )


@router.get("/portals", response_model=List[PortalInfo])
async def get_portals(db: AsyncSession = Depends(get_db)):
    rows = await ensure_portals_seeded()
    counts_stmt = select(JobModel.portal_id, func.count(JobModel.id)).group_by(JobModel.portal_id)
    counts = dict((await db.execute(counts_stmt)).all())

    return [
        PortalInfo(
            portal_id=p.portal_id,
            name=p.name,
            category=p.category,
            base_url=p.base_url or "",
            description=p.description or "",
            sectors_supported=p.sectors_supported or [],
            enabled=bool(p.enabled),
            last_synced_at=p.last_synced_at,
            total_jobs_fetched=counts.get(p.portal_id, p.total_jobs_fetched or 0),
            last_status=p.last_status or "ready",
            last_error=p.last_error,
        )
        for p in rows
    ]


@router.patch("/portals/{portal_id}", response_model=PortalInfo)
async def toggle_portal(
    portal_id: str,
    payload: PortalTogglePayload,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await ensure_portals_seeded()
    stmt = select(JobPortalModel).where(JobPortalModel.portal_id == portal_id)
    portal = (await db.execute(stmt)).scalars().first()
    if not portal:
        raise HTTPException(status_code=404, detail="Job portal not found")

    portal.enabled = payload.enabled
    await db.commit()
    await db.refresh(portal)

    return PortalInfo(
        portal_id=portal.portal_id,
        name=portal.name,
        category=portal.category,
        base_url=portal.base_url or "",
        description=portal.description or "",
        sectors_supported=portal.sectors_supported or [],
        enabled=bool(portal.enabled),
        last_synced_at=portal.last_synced_at,
        total_jobs_fetched=portal.total_jobs_fetched or 0,
        last_status=portal.last_status or "ready",
        last_error=portal.last_error,
    )


@router.get("/sectors", response_model=List[Dict[str, Any]])
async def get_sectors_with_counts(db: AsyncSession = Depends(get_db)):
    counts_stmt = select(JobModel.sector, func.count(JobModel.id)).group_by(JobModel.sector)
    counts = dict((await db.execute(counts_stmt)).all())
    total_all = sum(counts.values())

    sectors = list_sectors()
    for s in sectors:
        if s["name"] == ALL_SECTORS_LABEL:
            s["job_count"] = total_all
        else:
            s["job_count"] = counts.get(s["name"], 0)
    return sectors


@router.get("", response_model=Dict[str, Any])
@router.get("/", response_model=Dict[str, Any])
async def list_persisted_jobs(
    sector: Optional[str] = Query(default=None),
    portal_id: Optional[str] = Query(default=None),
    work_mode: Optional[str] = Query(default=None),
    employment_type: Optional[str] = Query(default=None),
    saved_only: bool = Query(default=False),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    optional_user: Optional[UserModel] = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    saved_map: Dict[str, str] = {}
    if saved_only and not optional_user:
        raise HTTPException(status_code=401, detail="Sign in required to filter saved jobs")

    if optional_user:
        saved_rows = (
            await db.execute(select(SavedJobModel).where(SavedJobModel.user_id == optional_user.id))
        ).scalars().all()
        saved_map = {s.job_id: s.status for s in saved_rows}

    stmt = select(JobModel)

    if sector and sector != ALL_SECTORS_LABEL:
        stmt = stmt.where(JobModel.sector == sector)
    if portal_id and portal_id != "all":
        stmt = stmt.where(JobModel.portal_id == portal_id)
    if work_mode and work_mode.lower() != "all":
        stmt = stmt.where(func.lower(JobModel.work_mode).contains(work_mode.lower()))
    if employment_type and employment_type.lower() != "any":
        stmt = stmt.where(func.lower(JobModel.employment_type).contains(employment_type.lower()))
    if saved_only:
        if not saved_map:
            return {"total": 0, "jobs": [], "sector_counts": {}, "portal_counts": {}}
        stmt = stmt.where(JobModel.id.in_(list(saved_map.keys())))
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                JobModel.title.ilike(pat),
                JobModel.company.ilike(pat),
                JobModel.description.ilike(pat),
                JobModel.location.ilike(pat),
            )
        )

    stmt = stmt.order_by(desc(JobModel.last_seen_at), desc(JobModel.first_seen_at))
    all_matching = (await db.execute(stmt)).scalars().all()
    total = len(all_matching)
    page_rows = all_matching[offset : offset + limit]

    sector_counts = dict(
        (await db.execute(select(JobModel.sector, func.count(JobModel.id)).group_by(JobModel.sector))).all()
    )
    portal_counts = dict(
        (await db.execute(select(JobModel.portal_id, func.count(JobModel.id)).group_by(JobModel.portal_id))).all()
    )

    return {
        "total": total,
        "jobs": [_model_to_job(r, saved_map.get(r.id)).model_dump(mode="json") for r in page_rows],
        "sector_counts": sector_counts,
        "portal_counts": portal_counts,
    }


@router.post("/{job_id}/save", response_model=dict)
async def save_or_update_job(
    job_id: str,
    payload: SavedJobPayload,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job_row = (await db.execute(select(JobModel).where(JobModel.id == job_id))).scalars().first()
    if not job_row:
        raise HTTPException(status_code=404, detail="Job not found in persistent database")

    stmt = select(SavedJobModel).where(
        SavedJobModel.job_id == job_id,
        SavedJobModel.user_id == current_user.id,
    )
    saved = (await db.execute(stmt)).scalars().first()
    if saved:
        saved.status = payload.status
        saved.notes = payload.notes
        saved.updated_at = datetime.utcnow()
    else:
        saved = SavedJobModel(
            id=str(uuid.uuid4()),
            user_id=current_user.id,
            job_id=job_id,
            status=payload.status,
            notes=payload.notes,
        )
        db.add(saved)
    await db.commit()
    return {"saved": True, "job_id": job_id, "status": saved.status}


@router.delete("/{job_id}/save", response_model=dict)
async def unsave_job(
    job_id: str,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(SavedJobModel).where(
        SavedJobModel.job_id == job_id,
        SavedJobModel.user_id == current_user.id,
    )
    saved = (await db.execute(stmt)).scalars().first()
    if not saved:
        return {"removed": False, "job_id": job_id}
    await db.delete(saved)
    await db.commit()
    return {"removed": True, "job_id": job_id}
