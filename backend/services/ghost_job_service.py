from datetime import datetime, timezone
from typing import Dict, Any, List
from backend.schemas.job import Job, GhostJobAudit


class GhostJobAuditorService:
    """
    Evaluates real signals from persistent DB tracking and portal metadata
    to identify Phantom / Ghost / Evergreen postings:
    1. Official Career Portal / ATS Authenticity vs Aggregator
    2. Real Listing Age from posted_at / first_seen_at
    3. Compensation Transparency
    4. Persistent Re-appearance Count (seen_count over time)
    5. Job Description & Skill Specificity
    """

    @staticmethod
    def audit_job(job: Job) -> GhostJobAudit:
        score = 88
        signals: List[Dict[str, Any]] = []
        url_l = (job.source_url or "").lower()

        # 1. Portal & Official ATS Domain Verification
        if job.portal_id in ("greenhouse", "lever") or any(
            k in url_l for k in ["boards.greenhouse.io", "jobs.lever.co", "careers.", "amazon.jobs", ".com/company", "/careers"]
        ):
            score += 8
            signals.append({
                "type": "positive",
                "label": "Direct ATS / Official Career Portal",
                "detail": f"Sourced directly from verified ATS or official {job.company} career portal ({job.portal_name}).",
            })
        elif job.portal_id in ("remotive", "jobicy", "arbeitnow", "themuse", "himalayas", "weworkremotely", "remoteok"):
            score += 3
            signals.append({
                "type": "positive",
                "label": f"Curated Job Portal ({job.portal_name})",
                "detail": f"Published via moderated job portal feed with structured employer metadata.",
            })
        elif job.portal_id == "offline_fallback":
            score -= 10
            signals.append({
                "type": "warning",
                "label": "Offline Catalog Fallback",
                "detail": "Live portals were unreachable; verify active status via the source link.",
            })
        else:
            score -= 4
            signals.append({
                "type": "neutral",
                "label": "Web Aggregator Discovery",
                "detail": f"Discovered via {job.portal_name}; verify direct requisition status before applying.",
            })

        # 2. Real Listing Age (posted_at or first_seen_at)
        now = datetime.utcnow()
        ref_date = job.posted_at or job.first_seen_at
        if ref_date:
            if ref_date.tzinfo is not None:
                ref_date = ref_date.astimezone(timezone.utc).replace(tzinfo=None)
            days_active = max(1, (now - ref_date).days)
        else:
            days_active = 1

        if days_active <= 14:
            score += 5
            signals.append({
                "type": "positive",
                "label": f"Fresh Listing ({days_active}d old)",
                "detail": "Posted or discovered within the last 14 days when recruiter review velocity is highest.",
            })
        elif days_active <= 35:
            signals.append({
                "type": "neutral",
                "label": f"Mid-Cycle Listing ({days_active}d old)",
                "detail": "Active within standard 2–5 week hiring window.",
            })
        else:
            score -= 20
            signals.append({
                "type": "risk",
                "label": f"Extended Duration ({days_active} days active)",
                "detail": "Open for >35 days. High likelihood of evergreen talent pooling or slow hiring loop.",
            })

        # 3. Compensation Transparency
        if job.stipend_min or job.salary_min:
            score += 4
            signals.append({
                "type": "positive",
                "label": "Compensation Disclosed",
                "detail": "Explicit salary/stipend range present, correlating with funded headcount approval.",
            })
        else:
            score -= 6
            signals.append({
                "type": "neutral",
                "label": "Compensation Undisclosed in JD",
                "detail": "Pay omitted from initial listing; check Research Evidence or confirm during recruiter screen.",
            })

        # 4. Persistent DB Evergreen Detection
        if job.seen_count >= 4 and days_active > 25:
            score -= 12
            signals.append({
                "type": "risk",
                "label": f"Repeatedly Observed ({job.seen_count} searches)",
                "detail": "Requisition has remained open across multiple discovery cycles over 25+ days.",
            })
        elif job.is_new:
            signals.append({
                "type": "positive",
                "label": "Newly Discovered in DB",
                "detail": "First appearance in your persistent JobScout catalog.",
            })

        # 5. JD Specificity
        if len(job.description or "") >= 100 and len(job.skills or []) >= 2:
            score += 3
            signals.append({
                "type": "positive",
                "label": "Detailed Role Specification",
                "detail": f"Includes concrete responsibilities and {len(job.skills)} identifiable skills.",
            })
        elif len(job.description or "") < 40:
            score -= 8
            signals.append({
                "type": "warning",
                "label": "Sparse Job Description",
                "detail": "Minimal JD snippet available; inspect the original posting link for full requirements.",
            })

        score = max(25, min(99, score))

        if score >= 85:
            verdict = "Active & High Intent"
            recommendation = "High legitimacy signals. Prioritize a direct application + tailored outreach."
        elif score >= 70:
            verdict = "Standard Active Posting"
            recommendation = "Safe to apply. Follow up with a concise message to the hiring team."
        elif score >= 50:
            verdict = "Evergreen / Slower Review"
            recommendation = "May be an ongoing pipeline or older listing. Seek a warm referral alongside applying."
        else:
            verdict = "High Ghost Risk"
            recommendation = "Stale or low-specificity posting. Prioritize fresher listings first."

        audit = GhostJobAudit(
            legitimacy_score=score,
            verdict=verdict,
            days_active=days_active,
            signals=signals,
            recommendation=recommendation,
        )
        job.ghost_audit = audit
        return audit
