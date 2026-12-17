"""Initial production schema with users, jobs, portals, alerts, and persistent task queue

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-17
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("email", sa.String(256), nullable=False, unique=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("hashed_password", sa.String(256), nullable=False),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("created_at", sa.DateTime()),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "search_requests",
        sa.Column("search_id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(64)),
        sa.Column("status", sa.String(32), default="pending"),
        sa.Column("preferences", sa.JSON()),
        sa.Column("created_at", sa.DateTime()),
        sa.Column("jobs", sa.JSON()),
        sa.Column("error", sa.Text()),
        sa.Column("current_step", sa.String(256)),
        sa.Column("step_index", sa.Integer(), default=0),
        sa.Column("sector", sa.String(64)),
        sa.Column("portals_queried", sa.JSON()),
        sa.Column("new_jobs_count", sa.Integer(), default=0),
        sa.Column("total_jobs_count", sa.Integer(), default=0),
    )
    op.create_index("ix_search_requests_user_id", "search_requests", ["user_id"])

    op.create_table(
        "job_portals",
        sa.Column("portal_id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("base_url", sa.String(512)),
        sa.Column("description", sa.Text()),
        sa.Column("sectors_supported", sa.JSON()),
        sa.Column("enabled", sa.Boolean(), default=True),
        sa.Column("last_synced_at", sa.DateTime()),
        sa.Column("total_jobs_fetched", sa.Integer(), default=0),
        sa.Column("last_status", sa.String(32)),
        sa.Column("last_error", sa.Text()),
    )

    op.create_table(
        "jobs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("dedup_key", sa.String(64), nullable=False, unique=True),
        sa.Column("portal_id", sa.String(64)),
        sa.Column("portal_name", sa.String(128)),
        sa.Column("sector", sa.String(64)),
        sa.Column("title", sa.String(256), nullable=False),
        sa.Column("company", sa.String(128), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("location", sa.String(128)),
        sa.Column("work_mode", sa.String(32)),
        sa.Column("employment_type", sa.String(64)),
        sa.Column("salary_min", sa.Integer()),
        sa.Column("salary_max", sa.Integer()),
        sa.Column("stipend_min", sa.Integer()),
        sa.Column("stipend_max", sa.Integer()),
        sa.Column("currency", sa.String(16)),
        sa.Column("skills", sa.JSON()),
        sa.Column("source_url", sa.String(1024)),
        sa.Column("missing_fields", sa.JSON()),
        sa.Column("research_results", sa.JSON()),
        sa.Column("confidence_score", sa.Float()),
        sa.Column("ghost_audit", sa.JSON()),
        sa.Column("interview_blueprint", sa.JSON()),
        sa.Column("posted_at", sa.DateTime()),
        sa.Column("first_seen_at", sa.DateTime()),
        sa.Column("last_seen_at", sa.DateTime()),
        sa.Column("seen_count", sa.Integer(), default=1),
        sa.Column("is_active", sa.Boolean(), default=True),
    )
    op.create_index("ix_jobs_dedup_key", "jobs", ["dedup_key"], unique=True)
    op.create_index("ix_jobs_sector", "jobs", ["sector"])
    op.create_index("ix_jobs_portal_id", "jobs", ["portal_id"])

    op.create_table(
        "saved_jobs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(64)),
        sa.Column("job_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), default="saved"),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime()),
        sa.Column("updated_at", sa.DateTime()),
        sa.UniqueConstraint("user_id", "job_id", name="uq_saved_user_job"),
    )
    op.create_index("ix_saved_jobs_user_id", "saved_jobs", ["user_id"])

    op.create_table(
        "research_cache",
        sa.Column("cache_key", sa.String(256), primary_key=True),
        sa.Column("company", sa.String(128)),
        sa.Column("role", sa.String(128)),
        sa.Column("field", sa.String(64)),
        sa.Column("evidence", sa.JSON()),
        sa.Column("created_at", sa.DateTime()),
    )

    op.create_table(
        "company_intel",
        sa.Column("cache_key", sa.String(256), primary_key=True),
        sa.Column("company", sa.String(128)),
        sa.Column("sector", sa.String(64)),
        sa.Column("interview_blueprint", sa.JSON()),
        sa.Column("created_at", sa.DateTime()),
    )

    op.create_table(
        "alert_rules",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(64)),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("sector", sa.String(64)),
        sa.Column("target_roles", sa.JSON()),
        sa.Column("skills", sa.JSON()),
        sa.Column("preferred_locations", sa.JSON()),
        sa.Column("employment_type", sa.String(32)),
        sa.Column("remote_allowed", sa.Boolean(), default=True),
        sa.Column("min_match_score", sa.Float(), default=65.0),
        sa.Column("sync_interval_minutes", sa.Integer(), default=60),
        sa.Column("enabled", sa.Boolean(), default=True),
        sa.Column("last_run_at", sa.DateTime()),
        sa.Column("created_at", sa.DateTime()),
    )
    op.create_index("ix_alert_rules_user_id", "alert_rules", ["user_id"])

    op.create_table(
        "job_alerts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(64)),
        sa.Column("rule_id", sa.String(64), nullable=False),
        sa.Column("rule_name", sa.String(128), nullable=False),
        sa.Column("job_id", sa.String(64), nullable=False),
        sa.Column("dedup_key", sa.String(64), nullable=False),
        sa.Column("title", sa.String(256), nullable=False),
        sa.Column("company", sa.String(128), nullable=False),
        sa.Column("portal_name", sa.String(128)),
        sa.Column("sector", sa.String(64)),
        sa.Column("location", sa.String(128)),
        sa.Column("work_mode", sa.String(32)),
        sa.Column("match_score", sa.Float()),
        sa.Column("source_url", sa.String(1024)),
        sa.Column("is_read", sa.Boolean(), default=False),
        sa.Column("created_at", sa.DateTime()),
    )
    op.create_index("ix_job_alerts_user_id", "job_alerts", ["user_id"])
    op.create_index("ix_job_alerts_rule_id", "job_alerts", ["rule_id"])

    op.create_table(
        "sync_logs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("trigger_type", sa.String(32)),
        sa.Column("status", sa.String(32)),
        sa.Column("portals_synced", sa.Integer(), default=0),
        sa.Column("jobs_fetched", sa.Integer(), default=0),
        sa.Column("new_jobs_persisted", sa.Integer(), default=0),
        sa.Column("alerts_generated", sa.Integer(), default=0),
        sa.Column("error", sa.Text()),
        sa.Column("started_at", sa.DateTime()),
        sa.Column("finished_at", sa.DateTime()),
    )

    op.create_table(
        "task_queue",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("task_type", sa.String(32), nullable=False),
        sa.Column("payload", sa.JSON()),
        sa.Column("idempotency_key", sa.String(128)),
        sa.Column("status", sa.String(32), default="queued"),
        sa.Column("worker_id", sa.String(64)),
        sa.Column("attempts", sa.Integer(), default=0),
        sa.Column("max_attempts", sa.Integer(), default=3),
        sa.Column("heartbeat_at", sa.DateTime()),
        sa.Column("created_at", sa.DateTime()),
        sa.Column("started_at", sa.DateTime()),
        sa.Column("finished_at", sa.DateTime()),
        sa.Column("error", sa.Text()),
    )
    op.create_index("ix_task_queue_status", "task_queue", ["status"])
    op.create_index("ix_task_queue_idempotency_key", "task_queue", ["idempotency_key"])


def downgrade() -> None:
    for tbl in [
        "task_queue", "sync_logs", "job_alerts", "alert_rules",
        "company_intel", "research_cache", "saved_jobs", "jobs",
        "job_portals", "search_requests", "users",
    ]:
        op.drop_table(tbl)
