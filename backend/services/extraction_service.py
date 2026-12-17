import asyncio
import json
import os
import re
import uuid
from typing import Any, Dict, List, Optional
from google import genai
from google.genai import types
from backend.schemas.job import Job
from backend.schemas.sectors import classify_sector
from backend.services.discovery_service import RawJob
from backend.services.resume_service import extract_skills_from_text


class ExtractionService:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        self.client = None
        if self.api_key and "your_" not in self.api_key:
            try:
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:
                print(f"Warning: Failed to initialize Gemini Client: {e}")

    async def extract_job_data(self, raw_job: RawJob) -> Job:
        """Extract structured fields from raw JD text while preserving portal-verified metadata."""
        if self.client and len(raw_job.raw_text or "") > 40:
            try:
                prompt = f"""You are a precise job description parser.
Extract structured JSON from this Job Description. Return ONLY valid JSON.

Fields:
- title (string)
- company (string)
- description (concise 1-2 sentence summary string, max 240 chars)
- location (string or null; DO NOT guess a city if not mentioned)
- work_mode ("In-office" | "Remote" | "Hybrid" | null)
- employment_type ("Internship" | "Full-time" | "Contract" | null)
- salary_min (annual integer or null)
- salary_max (annual integer or null)
- stipend_min (monthly stipend integer or null)
- stipend_max (monthly stipend integer or null)
- currency ("INR" | "USD" | "EUR" | "GBP")
- skills (list of concise skill strings, max 10)

Metadata from Portal ({raw_job.portal_name}):
Company: {raw_job.company}
Title: {raw_job.title}
Portal Location: {raw_job.location or "Unknown"}
Portal Work Mode: {raw_job.work_mode or "Unknown"}
Portal Employment Type: {raw_job.employment_type or "Unknown"}
Text:
{raw_job.raw_text[:2200]}
"""
                response = await asyncio.to_thread(
                    self.client.models.generate_content,
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(response_mime_type="application/json"),
                )
                data = json.loads(response.text)
                if isinstance(data, dict):
                    return self._create_job_instance(data, raw_job)
            except Exception as err:
                print(f"Extraction via Gemini failed, falling back to heuristic parser: {err}")

        return self._heuristic_extract(raw_job)

    def _heuristic_extract(self, raw_job: RawJob) -> Job:
        text = raw_job.raw_text or ""
        text_low = text.lower()
        title_low = (raw_job.title or "").lower()

        location: Optional[str] = raw_job.location.strip() if raw_job.location else None
        if not location:
            for city in [
                "Bangalore", "Bengaluru", "Hyderabad", "Mumbai", "Pune", "Delhi NCR", "Chennai",
                "San Francisco", "New York", "London", "Berlin", "Singapore", "Toronto", "Remote",
            ]:
                if city.lower() in text_low or city.lower() in title_low:
                    location = city
                    break

        work_mode = raw_job.work_mode
        if not work_mode:
            if "hybrid" in text_low or "hybrid" in title_low:
                work_mode = "Hybrid"
            elif "remote" in text_low or "remote" in title_low or (location and "remote" in location.lower()):
                work_mode = "Remote"
            elif any(k in text_low for k in ["in-office", "on-site", "onsite", "in office"]):
                work_mode = "In-office"

        emp_type = raw_job.employment_type
        if not emp_type:
            if any(k in title_low or k in text_low[:400] for k in ["intern", "internship", "trainee"]):
                emp_type = "Internship"
            elif any(k in title_low or k in text_low[:400] for k in ["contract", "freelance", "part-time"]):
                emp_type = "Contract"
            elif any(k in title_low or k in text_low[:400] for k in ["full-time", "full time", "permanent"]):
                emp_type = "Full-time"

        currency = raw_job.currency or ("INR" if ("₹" in text or "rs." in text_low or "lpa" in text_low) else "USD")
        stipend_min, stipend_max = raw_job.stipend_min, raw_job.stipend_max
        salary_min, salary_max = raw_job.salary_min, raw_job.salary_max

        if stipend_min is None and salary_min is None:
            comp_match = re.search(
                r"(?:₹|Rs\.?|\$|€|£)\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(k|lpa|lakh)?(?:\s*[-–to]+\s*(?:₹|Rs\.?|\$|€|£)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(k|lpa|lakh)?)?",
                text,
                re.IGNORECASE,
            )
            if comp_match:
                val1 = self._parse_comp_num(comp_match.group(1), comp_match.group(2))
                val2 = self._parse_comp_num(comp_match.group(3), comp_match.group(4)) if comp_match.group(3) else val1
                if val1:
                    if (emp_type == "Internship") or any(m in text_low for m in ["/month", "/mo", "per month", "stipend"]):
                        stipend_min, stipend_max = val1, val2 or val1
                    else:
                        salary_min, salary_max = val1, val2 or val1

        skills: List[str] = list(raw_job.skills or [])
        skills_match = re.search(r"Skills:\s*([^.\n\r]+)", text, re.IGNORECASE)
        if skills_match:
            for s in skills_match.group(1).split(","):
                cleaned = s.strip().rstrip(".")
                if cleaned and len(cleaned) <= 35 and not any(
                    bad in cleaned.lower() for bad in ["compensation", "stipend", "location", "₹", "$", "month", "/mo"]
                ):
                    skills.append(cleaned)

        if len(skills) < 3:
            skills.extend(extract_skills_from_text(f"{raw_job.title} {text}"))

        dedup_skills = list(dict.fromkeys(s.strip() for s in skills if s and len(s.strip()) <= 35))[:10]

        data = {
            "title": raw_job.title,
            "company": raw_job.company,
            "description": (text[:240] + "...") if len(text) > 240 else text,
            "location": location,
            "work_mode": work_mode,
            "employment_type": emp_type,
            "salary_min": salary_min,
            "salary_max": salary_max,
            "stipend_min": stipend_min,
            "stipend_max": stipend_max,
            "currency": currency,
            "skills": dedup_skills,
        }
        return self._create_job_instance(data, raw_job)

    @staticmethod
    def _parse_comp_num(num_str: Optional[str], unit: Optional[str]) -> Optional[int]:
        if not num_str:
            return None
        try:
            val = float(num_str.replace(",", ""))
            u = (unit or "").lower()
            if u == "k":
                val *= 1000
            elif u in ("lpa", "lakh"):
                val *= 100000
            return int(val) if val >= 500 else None
        except ValueError:
            return None

    def _create_job_instance(self, data: Dict[str, Any], raw_job: RawJob) -> Job:
        job_id = str(uuid.uuid4())
        company = (data.get("company") or raw_job.company).strip()
        title = (data.get("title") or raw_job.title).strip()
        location = data.get("location") or (raw_job.location or None)
        description = data.get("description") or (raw_job.raw_text[:240] if raw_job.raw_text else "")

        skills = list(dict.fromkeys([*(raw_job.skills or []), *(data.get("skills") or [])]))[:12]
        dedup_key = Job.generate_dedup_key(company, title, location, raw_job.source_url)
        sector = raw_job.sector or classify_sector(title, raw_job.raw_text)

        return Job(
            id=job_id,
            title=title,
            company=company,
            description=description,
            portal_id=raw_job.portal_id,
            portal_name=raw_job.portal_name,
            sector=sector,
            location=location,
            work_mode=data.get("work_mode") or raw_job.work_mode,
            employment_type=data.get("employment_type") or raw_job.employment_type or None,
            salary_min=data.get("salary_min") or raw_job.salary_min,
            salary_max=data.get("salary_max") or raw_job.salary_max,
            stipend_min=data.get("stipend_min") or raw_job.stipend_min,
            stipend_max=data.get("stipend_max") or raw_job.stipend_max,
            currency=data.get("currency") or raw_job.currency or "USD",
            skills=skills,
            source_url=raw_job.source_url,
            dedup_key=dedup_key,
            missing_fields=[],
            research_results=[],
            posted_at=raw_job.posted_at,
        )
