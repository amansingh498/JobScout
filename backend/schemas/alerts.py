from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class AlertRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    sector: str = Field(default="All Sectors")
    target_roles: List[str] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    preferred_locations: List[str] = Field(default_factory=list)
    employment_type: str = Field(default="Any")
    remote_allowed: bool = Field(default=True)
    min_match_score: float = Field(default=65.0, ge=0.0, le=100.0)
    sync_interval_minutes: int = Field(default=60, ge=5, le=1440)
    enabled: bool = Field(default=True)


class AlertRuleUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    sector: Optional[str] = None
    target_roles: Optional[List[str]] = None
    skills: Optional[List[str]] = None
    preferred_locations: Optional[List[str]] = None
    employment_type: Optional[str] = None
    remote_allowed: Optional[bool] = None
    min_match_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    sync_interval_minutes: Optional[int] = Field(default=None, ge=5, le=1440)
    enabled: Optional[bool] = None


class AlertRuleInfo(BaseModel):
    id: str
    name: str
    sector: str
    target_roles: List[str] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    preferred_locations: List[str] = Field(default_factory=list)
    employment_type: str = "Any"
    remote_allowed: bool = True
    min_match_score: float = 65.0
    sync_interval_minutes: int = 60
    enabled: bool = True
    last_run_at: Optional[datetime] = None
    created_at: datetime


class JobAlertInfo(BaseModel):
    id: str
    rule_id: str
    rule_name: str
    job_id: str
    dedup_key: str
    title: str
    company: str
    portal_name: str
    sector: str
    location: Optional[str] = None
    work_mode: Optional[str] = None
    match_score: float
    source_url: str
    is_read: bool = False
    created_at: datetime


class SyncLogInfo(BaseModel):
    id: str
    trigger_type: str
    status: str
    portals_synced: int = 0
    jobs_fetched: int = 0
    new_jobs_persisted: int = 0
    alerts_generated: int = 0
    error: Optional[str] = None
    started_at: datetime
    finished_at: Optional[datetime] = None
