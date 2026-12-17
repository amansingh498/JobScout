from datetime import datetime
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text, JSON, UniqueConstraint
from backend.database.database import Base


class UserModel(Base):
    __tablename__ = "users"

    id = Column(String(64), primary_key=True, index=True)
    email = Column(String(256), unique=True, index=True, nullable=False)
    name = Column(String(128), nullable=False)
    hashed_password = Column(String(256), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class SearchRequestModel(Base):
    __tablename__ = "search_requests"

    search_id = Column(String(64), primary_key=True, index=True)
    user_id = Column(String(64), index=True, nullable=True)
    status = Column(String(32), default="pending")
    preferences = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)
    jobs = Column(JSON, default=list)
    error = Column(Text, nullable=True)
    current_step = Column(String(256), nullable=True)
    step_index = Column(Integer, default=0)
    sector = Column(String(64), nullable=True)
    portals_queried = Column(JSON, default=list)
    new_jobs_count = Column(Integer, default=0)
    total_jobs_count = Column(Integer, default=0)


class JobPortalModel(Base):
    __tablename__ = "job_portals"

    portal_id = Column(String(64), primary_key=True, index=True)
    name = Column(String(128), nullable=False)
    category = Column(String(32), nullable=False)  # public_api | rss_feed | ats_board | web_search
    base_url = Column(String(512), default="")
    description = Column(Text, default="")
    sectors_supported = Column(JSON, default=list)
    enabled = Column(Boolean, default=True)
    last_synced_at = Column(DateTime, nullable=True)
    total_jobs_fetched = Column(Integer, default=0)
    last_status = Column(String(32), default="ready")
    last_error = Column(Text, nullable=True)


class JobModel(Base):
    __tablename__ = "jobs"

    id = Column(String(64), primary_key=True, index=True)
    dedup_key = Column(String(64), unique=True, index=True, nullable=False)
    portal_id = Column(String(64), index=True, default="direct")
    portal_name = Column(String(128), default="Career Portal")
    sector = Column(String(64), index=True, default="Software & IT")
    title = Column(String(256), index=True, nullable=False)
    company = Column(String(128), index=True, nullable=False)
    description = Column(Text, default="")
    location = Column(String(128), nullable=True)
    work_mode = Column(String(32), nullable=True)
    employment_type = Column(String(64), nullable=True)
    salary_min = Column(Integer, nullable=True)
    salary_max = Column(Integer, nullable=True)
    stipend_min = Column(Integer, nullable=True)
    stipend_max = Column(Integer, nullable=True)
    currency = Column(String(16), default="INR")
    skills = Column(JSON, default=list)
    source_url = Column(String(1024), default="")
    missing_fields = Column(JSON, default=list)
    research_results = Column(JSON, default=list)
    confidence_score = Column(Float, nullable=True)
    ghost_audit = Column(JSON, nullable=True)
    interview_blueprint = Column(JSON, nullable=True)
    posted_at = Column(DateTime, nullable=True)
    first_seen_at = Column(DateTime, default=datetime.utcnow)
    last_seen_at = Column(DateTime, default=datetime.utcnow)
    seen_count = Column(Integer, default=1)
    is_active = Column(Boolean, default=True)


class SavedJobModel(Base):
    __tablename__ = "saved_jobs"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_saved_user_job"),)

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(String(64), index=True, nullable=True)
    job_id = Column(String(64), index=True, nullable=False)
    status = Column(String(32), default="saved")  # saved | applied | interviewing | offer | rejected
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ResearchCacheModel(Base):
    __tablename__ = "research_cache"

    cache_key = Column(String(256), primary_key=True, index=True)
    company = Column(String(128))
    role = Column(String(128))
    field = Column(String(64))
    evidence = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)


class CompanyIntelModel(Base):
    __tablename__ = "company_intel"

    cache_key = Column(String(256), primary_key=True, index=True)
    company = Column(String(128))
    sector = Column(String(64))
    interview_blueprint = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)


class AlertRuleModel(Base):
    __tablename__ = "alert_rules"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(String(64), index=True, nullable=True)
    name = Column(String(128), nullable=False)
    sector = Column(String(64), default="All Sectors")
    target_roles = Column(JSON, default=list)
    skills = Column(JSON, default=list)
    preferred_locations = Column(JSON, default=list)
    employment_type = Column(String(32), default="Any")
    remote_allowed = Column(Boolean, default=True)
    min_match_score = Column(Float, default=65.0)
    sync_interval_minutes = Column(Integer, default=60)
    enabled = Column(Boolean, default=True)
    last_run_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class JobAlertModel(Base):
    __tablename__ = "job_alerts"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(String(64), index=True, nullable=True)
    rule_id = Column(String(64), index=True, nullable=False)
    rule_name = Column(String(128), nullable=False)
    job_id = Column(String(64), index=True, nullable=False)
    dedup_key = Column(String(64), index=True, nullable=False)
    title = Column(String(256), nullable=False)
    company = Column(String(128), nullable=False)
    portal_name = Column(String(128), default="Career Portal")
    sector = Column(String(64), default="Software & IT")
    location = Column(String(128), nullable=True)
    work_mode = Column(String(32), nullable=True)
    match_score = Column(Float, default=0.0)
    source_url = Column(String(1024), default="")
    is_read = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class SyncLogModel(Base):
    __tablename__ = "sync_logs"

    id = Column(String(64), primary_key=True, index=True)
    trigger_type = Column(String(32), default="scheduled")  # scheduled | manual
    status = Column(String(32), default="running")  # running | completed | failed
    portals_synced = Column(Integer, default=0)
    jobs_fetched = Column(Integer, default=0)
    new_jobs_persisted = Column(Integer, default=0)
    alerts_generated = Column(Integer, default=0)
    error = Column(Text, nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)


class TaskQueueModel(Base):
    __tablename__ = "task_queue"

    id = Column(String(64), primary_key=True, index=True)
    task_type = Column(String(32), index=True, nullable=False)  # search | portal_sync
    payload = Column(JSON, default=dict)
    idempotency_key = Column(String(128), index=True, nullable=True)
    status = Column(String(32), index=True, default="queued")  # queued | running | completed | failed
    worker_id = Column(String(64), nullable=True)
    attempts = Column(Integer, default=0)
    max_attempts = Column(Integer, default=3)
    heartbeat_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    error = Column(Text, nullable=True)
