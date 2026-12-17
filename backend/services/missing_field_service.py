from typing import List
from backend.schemas.job import Job

CRITICAL_FIELDS = ["stipend", "salary", "location", "work_mode"]


class MissingFieldService:
    @staticmethod
    def detect_missing_fields(job: Job) -> List[str]:
        missing = []

        emp_lower = (job.employment_type or "").lower()
        title_lower = (job.title or "").lower()
        is_internship = emp_lower == "internship" or "intern" in title_lower

        has_stipend = job.stipend_min is not None or job.stipend_max is not None
        has_salary = job.salary_min is not None or job.salary_max is not None

        if is_internship:
            if not has_stipend and not has_salary:
                missing.append("stipend")
        else:
            if not has_salary and not has_stipend:
                missing.append("salary")

        if not job.location or job.location.strip().lower() in ["unknown", "not specified", ""]:
            missing.append("location")

        if not job.work_mode or job.work_mode.strip().lower() in ["unknown", "not specified", ""]:
            missing.append("work_mode")

        job.missing_fields = missing
        return missing
