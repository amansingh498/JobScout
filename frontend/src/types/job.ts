export interface AuthUser {
  id: string;
  email: string;
  name: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: AuthUser;
}

export interface UserPreferences {
  target_roles: string[];
  sector: string;
  portals?: string[];
  exclude_seen?: boolean;
  min_salary?: number | null;
  min_stipend?: number | null;
  preferred_locations: string[];
  remote_allowed: boolean;
  skills: string[];
  employment_type: string;
  resume_text?: string | null;
  resume_skills?: string[];
  resume_filename?: string | null;
}

export interface ResumeParseResult {
  filename: string;
  resume_text: string;
  skills: string[];
  suggested_roles: string[];
  word_count: number;
}

export interface ResearchEvidence {
  field: string;
  value: string;
  source_url: string;
  source_name: string;
  source_type: 'official_site' | 'careers_page' | 'placement_page' | 'job_board' | 'employee_report' | 'forum' | 'unknown';
  confidence: number;
  confidence_tier?: 'Confirmed' | 'High' | 'Medium' | 'Low';
}

export interface GhostJobSignal {
  type: 'positive' | 'warning' | 'risk' | 'neutral';
  label: string;
  detail: string;
}

export interface GhostJobAudit {
  legitimacy_score: number;
  verdict: string;
  days_active: number;
  signals: GhostJobSignal[];
  recommendation: string;
}

export interface InterviewRound {
  round_name: string;
  focus: string;
  difficulty: 'Easy' | 'Medium' | 'Hard' | string;
  tips: string;
}

export interface InterviewBlueprint {
  rounds: InterviewRound[];
  top_technical_questions: string[];
  hiring_manager_focus: string;
}

export interface ApplicationPitch {
  cold_email: string;
  linkedin_dm: string;
  elevator_pitch_30s: string;
  skills_to_highlight: string[];
  quick_prep_plan: string[];
}

export interface Job {
  id: string;
  title: string;
  company: string;
  description: string;
  portal_id?: string;
  portal_name?: string;
  sector?: string;
  location?: string | null;
  work_mode?: string | null;
  employment_type?: string | null;
  salary_min?: number | null;
  salary_max?: number | null;
  stipend_min?: number | null;
  stipend_max?: number | null;
  currency?: string;
  skills: string[];
  source_url: string;
  dedup_key: string;
  missing_fields: string[];
  research_results: ResearchEvidence[];
  match_score?: number | null;
  confidence_score?: number | null;
  score_breakdown?: {
    role_match: number;
    skills_match: number;
    compensation: number;
    location: number;
    work_mode: number;
  } | null;
  ghost_audit?: GhostJobAudit | null;
  interview_blueprint?: InterviewBlueprint | null;
  application_pitch?: ApplicationPitch | null;
  resume_match_score?: number | null;
  matched_skills?: string[];
  missing_skills_gap?: string[];
  posted_at?: string | null;
  first_seen_at?: string | null;
  last_seen_at?: string | null;
  seen_count?: number;
  is_new?: boolean;
  saved_status?: string | null;
}

export interface PortalQueryStatus {
  portal_id: string;
  portal_name: string;
  category: string;
  jobs_found: number;
  status: string;
  error?: string | null;
}

export interface SearchRequest {
  search_id: string;
  status: 'pending' | 'processing' | 'completed' | 'failed';
  preferences: UserPreferences;
  created_at: string;
  jobs: Job[];
  error?: string | null;
  current_step?: string | null;
  total_steps: number;
  step_index: number;
  sector?: string;
  portals_queried?: PortalQueryStatus[];
  new_jobs_count?: number;
  total_jobs_count?: number;
}

export interface PortalInfo {
  portal_id: string;
  name: string;
  category: string;
  base_url: string;
  description: string;
  sectors_supported: string[];
  enabled: boolean;
  last_synced_at?: string | null;
  total_jobs_fetched: number;
  last_status: string;
  last_error?: string | null;
}

export interface SectorInfo {
  name: string;
  description: string;
  keywords: string[];
  job_count: number;
}

export interface SearchHistoryItem {
  search_id: string;
  status: string;
  sector: string;
  target_roles: string[];
  preferred_locations: string[];
  employment_type: string;
  total_jobs_count: number;
  new_jobs_count: number;
  created_at: string;
}

export interface PersistedJobsResponse {
  total: number;
  jobs: Job[];
  sector_counts: Record<string, number>;
  portal_counts: Record<string, number>;
}

export interface AlertRuleCreate {
  name: string;
  sector: string;
  target_roles: string[];
  skills: string[];
  preferred_locations: string[];
  employment_type: string;
  remote_allowed: boolean;
  min_match_score: number;
  sync_interval_minutes: number;
  enabled: boolean;
}

export interface AlertRuleInfo extends AlertRuleCreate {
  id: string;
  last_run_at?: string | null;
  created_at: string;
}

export interface JobAlertInfo {
  id: string;
  rule_id: string;
  rule_name: string;
  job_id: string;
  dedup_key: string;
  title: string;
  company: string;
  portal_name: string;
  sector: string;
  location?: string | null;
  work_mode?: string | null;
  match_score: number;
  source_url: string;
  is_read: boolean;
  created_at: string;
}

export interface SyncLogInfo {
  id: string;
  trigger_type: string;
  status: string;
  portals_synced: number;
  jobs_fetched: number;
  new_jobs_persisted: number;
  alerts_generated: number;
  error?: string | null;
  started_at: string;
  finished_at?: string | null;
}

export interface AlertsListResponse {
  unread_count: number;
  total: number;
  alerts: JobAlertInfo[];
}

export interface SyncStatusResponse {
  is_syncing: boolean;
  logs: SyncLogInfo[];
}
