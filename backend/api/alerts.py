import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, desc, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.rate_limit import rate_limit
from backend.core.security import get_current_user
from backend.database.database import get_db
from backend.database.models import AlertRuleModel, JobAlertModel, SyncLogModel, TaskQueueModel, UserModel
from backend.schemas.alerts import (
    AlertRuleCreate,
    AlertRuleUpdate,
    AlertRuleInfo,
    JobAlertInfo,
    SyncLogInfo,
)
from backend.services.sync_scheduler import sync_scheduler

router = APIRouter(prefix="/alerts", tags=["alerts"])


def _rule_to_info(r: AlertRuleModel) -> AlertRuleInfo:
    return AlertRuleInfo(
        id=r.id,
        name=r.name,
        sector=r.sector or "All Sectors",
        target_roles=r.target_roles or [],
        skills=r.skills or [],
        preferred_locations=r.preferred_locations or [],
        employment_type=r.employment_type or "Any",
        remote_allowed=bool(r.remote_allowed),
        min_match_score=r.min_match_score or 65.0,
        sync_interval_minutes=r.sync_interval_minutes or 60,
        enabled=bool(r.enabled),
        last_run_at=r.last_run_at,
        created_at=r.created_at,
    )


def _alert_to_info(a: JobAlertModel) -> JobAlertInfo:
    return JobAlertInfo(
        id=a.id,
        rule_id=a.rule_id,
        rule_name=a.rule_name,
        job_id=a.job_id,
        dedup_key=a.dedup_key,
        title=a.title,
        company=a.company,
        portal_name=a.portal_name or "Career Portal",
        sector=a.sector or "Software & IT",
        location=a.location,
        work_mode=a.work_mode,
        match_score=a.match_score or 0.0,
        source_url=a.source_url or "",
        is_read=bool(a.is_read),
        created_at=a.created_at,
    )


@router.get("", response_model=Dict[str, Any])
@router.get("/", response_model=Dict[str, Any])
async def list_alerts(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    unread_count = (
        await db.execute(
            select(func.count(JobAlertModel.id)).where(
                JobAlertModel.user_id == current_user.id,
                JobAlertModel.is_read.is_(False),
            )
        )
    ).scalar() or 0

    stmt = select(JobAlertModel).where(JobAlertModel.user_id == current_user.id)
    if unread_only:
        stmt = stmt.where(JobAlertModel.is_read.is_(False))
    stmt = stmt.order_by(desc(JobAlertModel.created_at)).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()

    return {
        "unread_count": unread_count,
        "total": len(rows),
        "alerts": [_alert_to_info(a).model_dump(mode="json") for a in rows],
    }


@router.post("/read-all", response_model=dict)
async def mark_all_alerts_read(
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        update(JobAlertModel).where(JobAlertModel.user_id == current_user.id).values(is_read=True)
    )
    await db.commit()
    return {"marked_all_read": True}


@router.get("/rules", response_model=List[AlertRuleInfo])
async def list_alert_rules(
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(AlertRuleModel)
            .where(AlertRuleModel.user_id == current_user.id)
            .order_by(desc(AlertRuleModel.created_at))
        )
    ).scalars().all()
    return [_rule_to_info(r) for r in rows]


@router.post("/rules", response_model=AlertRuleInfo)
async def create_alert_rule(
    payload: AlertRuleCreate,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rule = AlertRuleModel(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        name=payload.name.strip(),
        sector=payload.sector,
        target_roles=[r.strip() for r in payload.target_roles if r.strip()],
        skills=[s.strip() for s in payload.skills if s.strip()],
        preferred_locations=[loc.strip() for loc in payload.preferred_locations if loc.strip()],
        employment_type=payload.employment_type,
        remote_allowed=payload.remote_allowed,
        min_match_score=payload.min_match_score,
        sync_interval_minutes=payload.sync_interval_minutes,
        enabled=payload.enabled,
        created_at=datetime.utcnow(),
    )
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return _rule_to_info(rule)


@router.patch("/rules/{rule_id}", response_model=AlertRuleInfo)
async def update_alert_rule(
    rule_id: str,
    payload: AlertRuleUpdate,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rule = (
        await db.execute(
            select(AlertRuleModel).where(
                AlertRuleModel.id == rule_id,
                AlertRuleModel.user_id == current_user.id,
            )
        )
    ).scalars().first()
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found")

    update_data = payload.model_dump(exclude_unset=True)
    for k, v in update_data.items():
        setattr(rule, k, v)
    await db.commit()
    await db.refresh(rule)
    return _rule_to_info(rule)


@router.delete("/rules/{rule_id}", response_model=dict)
async def delete_alert_rule(
    rule_id: str,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rule = (
        await db.execute(
            select(AlertRuleModel).where(
                AlertRuleModel.id == rule_id,
                AlertRuleModel.user_id == current_user.id,
            )
        )
    ).scalars().first()
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    await db.execute(
        delete(JobAlertModel).where(
            JobAlertModel.rule_id == rule_id,
            JobAlertModel.user_id == current_user.id,
        )
    )
    await db.delete(rule)
    await db.commit()
    return {"deleted": True, "rule_id": rule_id}


@router.post("/sync", response_model=dict, dependencies=[Depends(rate_limit(strict=True))])
async def trigger_portal_sync(
    rule_id: Optional[str] = Query(default=None),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if rule_id:
        owned = (
            await db.execute(
                select(AlertRuleModel).where(
                    AlertRuleModel.id == rule_id,
                    AlertRuleModel.user_id == current_user.id,
                )
            )
        ).scalars().first()
        if not owned:
            raise HTTPException(status_code=404, detail="Alert rule not found")

    return await sync_scheduler.trigger_manual_sync(rule_id=rule_id)


@router.get("/sync-status", response_model=Dict[str, Any])
async def get_sync_status(
    limit: int = Query(default=15, ge=1, le=50),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    active_task = (
        await db.execute(
            select(TaskQueueModel.id).where(
                TaskQueueModel.task_type == "portal_sync",
                TaskQueueModel.status.in_(["queued", "running"]),
            )
        )
    ).first()
    rows = (await db.execute(select(SyncLogModel).order_by(desc(SyncLogModel.started_at)).limit(limit))).scalars().all()
    logs = [
        SyncLogInfo(
            id=r.id,
            trigger_type=r.trigger_type,
            status=r.status,
            portals_synced=r.portals_synced or 0,
            jobs_fetched=r.jobs_fetched or 0,
            new_jobs_persisted=r.new_jobs_persisted or 0,
            alerts_generated=r.alerts_generated or 0,
            error=r.error,
            started_at=r.started_at,
            finished_at=r.finished_at,
        ).model_dump(mode="json")
        for r in rows
    ]
    return {
        "is_syncing": bool(active_task) or sync_scheduler.is_syncing,
        "logs": logs,
    }


@router.post("/{alert_id}/read", response_model=dict)
async def mark_alert_read(
    alert_id: str,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    alert = (
        await db.execute(
            select(JobAlertModel).where(
                JobAlertModel.id == alert_id,
                JobAlertModel.user_id == current_user.id,
            )
        )
    ).scalars().first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.is_read = True
    await db.commit()
    return {"marked_read": True, "alert_id": alert_id}


@router.delete("/{alert_id}", response_model=dict)
async def delete_alert(
    alert_id: str,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    alert = (
        await db.execute(
            select(JobAlertModel).where(
                JobAlertModel.id == alert_id,
                JobAlertModel.user_id == current_user.id,
            )
        )
    ).scalars().first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    await db.delete(alert)
    await db.commit()
    return {"deleted": True, "alert_id": alert_id}
