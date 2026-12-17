from typing import Dict, Tuple
from backend.schemas.job import Job
from backend.schemas.preferences import UserPreferences
from backend.schemas.sectors import ALL_SECTORS_LABEL

ROLE_SYNONYMS = {
    "software engineer": ["software engineering", "swe", "sde", "developer", "backend", "frontend", "full stack", "fullstack"],
    "swe": ["software engineer", "software engineering", "sde", "developer"],
    "frontend": ["ui engineer", "react", "frontend developer", "web developer", "next.js"],
    "backend": ["backend developer", "api engineer", "server engineer", "platform engineer"],
    "full stack": ["fullstack", "full-stack", "software engineer", "web engineer"],
    "ml": ["machine learning", "ai", "data scientist", "deep learning", "llm"],
    "ai": ["artificial intelligence", "machine learning", "ml", "llm", "nlp", "data science"],
    "data analyst": ["analytics", "business intelligence", "data scientist", "sql analyst"],
    "product manager": ["product management", "apm", "product owner", "product lead"],
    "designer": ["product design", "ui/ux", "ux designer", "ui designer", "graphic designer"],
    "financial analyst": ["finance", "fp&a", "investment analyst", "accounting", "risk analyst"],
    "marketing": ["growth", "digital marketing", "seo", "content", "brand marketing"],
    "sales": ["business development", "bdr", "sdr", "account executive", "account manager"],
    "operations": ["supply chain", "logistics", "program manager", "project manager", "ops"],
    "hr": ["human resources", "recruiter", "talent acquisition", "people operations"],
    "legal": ["counsel", "attorney", "compliance", "paralegal", "privacy"],
}


class MatchingService:
    @staticmethod
    def _approx_inr_value(amount: int, currency: str) -> int:
        curr = (currency or "INR").upper()
        if curr == "USD":
            return amount * 84
        if curr == "EUR":
            return amount * 91
        if curr == "GBP":
            return amount * 106
        return amount

    @staticmethod
    def calculate_match_score(job: Job, prefs: UserPreferences) -> Tuple[float, Dict[str, float]]:
        """
        Deterministic 100-point match scoring:
        - Role match:       30
        - Skills match:     25
        - Compensation:     20
        - Location:         15
        - Work mode:        10
        """
        score_breakdown: Dict[str, float] = {
            "role_match": 0.0,
            "skills_match": 0.0,
            "compensation": 0.0,
            "location": 0.0,
            "work_mode": 0.0,
        }

        # 1. Role & Sector Match (30 pts)
        job_title = (job.title or "").lower()
        role_matched = False
        partial_role_match = False

        if not prefs.target_roles:
            score_breakdown["role_match"] = 30.0
        else:
            for target in prefs.target_roles:
                target_clean = target.lower().strip()
                if not target_clean:
                    continue
                if target_clean in job_title:
                    role_matched = True
                    break
                synonyms = ROLE_SYNONYMS.get(target_clean, [])
                if any(syn in job_title for syn in synonyms):
                    role_matched = True
                    break
                words = [w for w in target_clean.split() if len(w) >= 3 and w not in {"intern", "internship", "engineer"}]
                if words and any(w in job_title for w in words):
                    partial_role_match = True

            if role_matched:
                score_breakdown["role_match"] = 30.0
            elif partial_role_match:
                score_breakdown["role_match"] = 22.0
            elif prefs.sector != ALL_SECTORS_LABEL and job.sector == prefs.sector:
                score_breakdown["role_match"] = 18.0
            else:
                score_breakdown["role_match"] = 8.0

        # 2. Skills Match (25 pts)
        job_text_for_skills = f"{' '.join(job.skills)} {job.title} {job.description}".lower()
        if not prefs.skills:
            score_breakdown["skills_match"] = 25.0
        else:
            matched_count = 0
            for skill in prefs.skills:
                skill_clean = skill.lower().strip()
                if skill_clean and skill_clean in job_text_for_skills:
                    matched_count += 1
            ratio = matched_count / max(len(prefs.skills), 1)
            score_breakdown["skills_match"] = round(ratio * 25.0, 1)

        # 3. Compensation Match (20 pts)
        comp_val = job.stipend_min or job.stipend_max or job.salary_min or job.salary_max
        req_comp = prefs.min_stipend or prefs.min_salary
        if req_comp is None or req_comp == 0:
            score_breakdown["compensation"] = 20.0
        elif comp_val is not None:
            norm_comp = MatchingService._approx_inr_value(comp_val, job.currency)
            # If comparing monthly stipend threshold against annual salary, normalize annual to monthly
            if prefs.min_stipend and not job.stipend_min and job.salary_min:
                norm_comp = norm_comp // 12
            if norm_comp >= req_comp:
                score_breakdown["compensation"] = 20.0
            elif norm_comp >= req_comp * 0.75:
                score_breakdown["compensation"] = 14.0
            else:
                score_breakdown["compensation"] = 6.0
        else:
            score_breakdown["compensation"] = 10.0

        # 4. Location Match (15 pts)
        job_loc = (job.location or "").lower()
        job_mode = (job.work_mode or "").lower()
        if not prefs.preferred_locations:
            score_breakdown["location"] = 15.0
        else:
            loc_matched = False
            for pref_loc in prefs.preferred_locations:
                pl = pref_loc.lower().strip()
                if not pl:
                    continue
                if pl in job_loc or (job_loc and job_loc in pl) or (pl == "remote" and ("remote" in job_mode or "worldwide" in job_loc or "anywhere" in job_loc)):
                    loc_matched = True
                    break
            if not loc_matched and prefs.remote_allowed and ("remote" in job_mode or "remote" in job_loc):
                loc_matched = True
            score_breakdown["location"] = 15.0 if loc_matched else 4.0

        # 5. Work Mode Match (10 pts)
        if prefs.remote_allowed and "remote" in job_mode:
            score_breakdown["work_mode"] = 10.0
        elif "hybrid" in job_mode or "in-office" in job_mode:
            score_breakdown["work_mode"] = 8.0
        else:
            score_breakdown["work_mode"] = 5.0

        total_score = sum(score_breakdown.values())
        job.match_score = round(total_score, 1)
        job.score_breakdown = score_breakdown

        # 6. Resume Skill Alignment & Gap Analysis
        candidate_skills = prefs.resume_skills if prefs.resume_skills else prefs.skills
        if candidate_skills:
            cand_skills_lower = {s.lower().strip(): s for s in candidate_skills}
            job_skills_lower = {s.lower().strip(): s for s in job.skills}

            matched = []
            missing = []

            for js_low, js_orig in job_skills_lower.items():
                if any(cs_low in js_low or js_low in cs_low for cs_low in cand_skills_lower.keys()):
                    matched.append(js_orig)
                else:
                    missing.append(js_orig)

            job_desc_lower = (job.description or "").lower()
            for cs_low, cs_orig in cand_skills_lower.items():
                if cs_low in job_desc_lower and cs_orig not in matched:
                    matched.append(cs_orig)

            job.matched_skills = list(dict.fromkeys(matched))
            job.missing_skills_gap = list(dict.fromkeys(missing))

            total_target = max(len(job.skills), len(job.matched_skills), 1)
            job.resume_match_score = round(min(100.0, (len(job.matched_skills) / total_target) * 100.0), 1)
        else:
            job.matched_skills = job.skills[:3] if job.skills else []
            job.missing_skills_gap = job.skills[3:] if len(job.skills) > 3 else []
            job.resume_match_score = job.match_score

        return job.match_score, score_breakdown
