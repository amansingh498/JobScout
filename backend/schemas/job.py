from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
import hashlib
from backend.schemas.preferences import UserPreferences
from backend.schemas.research import ResearchEvidence


class InterviewRound(BaseModel):
    round_name: str
    focus: str
    difficulty: str  # Easy | Medium | Hard
    tips: str


class InterviewBlueprint(BaseModel):
    rounds: List[InterviewRound] = Field(default_factory=list)
    top_technical_questions: List[str] = Field(default_factory=list)
    hiring_manager_focus: str = ""


class ApplicationPitch(BaseModel):
    cold_email: str = ""
    linkedin_dm: str = ""
    elevator_pitch_30s: str = ""
    skills_to_highlight: List[str] = Field(default_factory=list)
    quick_prep_plan: List[str] = Field(default_factory=list)


class GhostJobAudit(BaseModel):
    legitimacy_score: int = Field(default=90, description="0-100% hiring legitimacy score")
    verdict: str = Field(
        default="Active & Verified",
        description="Active & High Intent | Standard Active Posting | Evergreen / Slower Review | High Ghost Risk",
    )
    days_active: int = Field(default=1, description="Days since posting was published or first observed")
    signals: List[Dict[str, Any]] = Field(default_factory=list, description="List of positive & risk indicators")
    recommendation: str = Field(default="Safe to apply", description="Actionable advice for the applicant")


class Job(BaseModel):
    id: str
    title: str
    company: str
    description: str = ""
    portal_id: str = "direct"
    portal_name: str = "Career Portal"
    sector: str = "Software & IT"
    location: Optional[str] = None
    work_mode: Optional[str] = None
    employment_type: Optional[str] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    stipend_min: Optional[int] = None
    stipend_max: Optional[int] = None
    currency: str = "INR"
    skills: List[str] = Field(default_factory=list)
    source_url: str = ""
    dedup_key: str = ""
    missing_fields: List[str] = Field(default_factory=list)
    research_results: List[ResearchEvidence] = Field(default_factory=list)
    match_score: Optional[float] = None
    confidence_score: Optional[float] = None
    score_breakdown: Optional[Dict[str, float]] = None
    ghost_audit: Optional[GhostJobAudit] = None
    interview_blueprint: Optional[InterviewBlueprint] = None
    application_pitch: Optional[ApplicationPitch] = None
    resume_match_score: Optional[float] = None
    matched_skills: List[str] = Field(default_factory=list)
    missing_skills_gap: List[str] = Field(default_factory=list)
    posted_at: Optional[datetime] = None
    first_seen_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    seen_count: int = 1
    is_new: bool = True
    saved_status: Optional[str] = None

    @staticmethod
    def generate_dedup_key(company: str, title: str, location: Optional[str], source_url: Optional[str] = None) -> str:
        norm_url = (source_url or "").strip().lower().split("?")[0].rstrip("/")
        raw = f"{company.strip().lower()}|{title.strip().lower()}|{(location or '').strip().lower()}|{norm_url}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest()


class PortalQueryStatus(BaseModel):
    portal_id: str
    portal_name: str
    category: str
    jobs_found: int = 0
    status: str = "ok"  # ok | empty | error | skipped
    error: Optional[str] = None


class SearchRequest(BaseModel):
    search_id: str
    status: str = "pending"  # pending | processing | completed | failed
    preferences: UserPreferences
    created_at: datetime = Field(default_factory=datetime.utcnow)
    jobs: List[Job] = Field(default_factory=list)
    error: Optional[str] = None
    current_step: Optional[str] = None
    total_steps: int = 7
    step_index: int = 0
    sector: str = "All Sectors"
    portals_queried: List[PortalQueryStatus] = Field(default_factory=list)
    new_jobs_count: int = 0
    total_jobs_count: int = 0


class PortalInfo(BaseModel):
    portal_id: str
    name: str
    category: str
    base_url: str
    description: str
    sectors_supported: List[str] = Field(default_factory=list)
    enabled: bool = True
    last_synced_at: Optional[datetime] = None
    total_jobs_fetched: int = 0
    last_status: str = "ready"
    last_error: Optional[str] = None


class SavedJobPayload(BaseModel):
    job_id: str
    status: str = "saved"  # saved | applied | interviewing | offer | rejected
    notes: str = ""


class SearchHistoryItem(BaseModel):
    search_id: str
    status: str
    sector: str = "All Sectors"
    target_roles: List[str] = Field(default_factory=list)
    preferred_locations: List[str] = Field(default_factory=list)
    employment_type: str = "Any"
    total_jobs_count: int = 0
    new_jobs_count: int = 0
    created_at: datetime
