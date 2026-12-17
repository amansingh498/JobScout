import asyncio
import hashlib
import json
import os
import re
from datetime import datetime, timedelta
from typing import List, Optional
from sqlalchemy import select
from google import genai
from google.genai import types

from backend.database.database import async_session
from backend.database.models import ResearchCacheModel
from backend.schemas.job import Job
from backend.schemas.research import ResearchEvidence, get_confidence_for_source, get_confidence_tier
from backend.tools.web_search import WebSearchTool
from backend.tools.web_reader import WebReaderTool

CACHE_TTL_DAYS = 7


class ResearchService:
    def __init__(self):
        self.search_tool = WebSearchTool()
        self.reader_tool = WebReaderTool()
        self.api_key = os.getenv("GEMINI_API_KEY")
        self.client = None
        if self.api_key and "your_" not in self.api_key:
            try:
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:
                print(f"Gemini client in ResearchService failed: {e}")

    async def research_missing_fields(self, job: Job) -> List[ResearchEvidence]:
        """Research all missing critical fields for a given job using DB cache + web search."""
        evidences: List[ResearchEvidence] = []
        for field in job.missing_fields:
            evidence = await self.research_field(job.company, job.title, field, job.source_url)
            if evidence:
                evidences.append(evidence)
                self._apply_evidence_to_job(job, evidence)

        job.research_results = evidences
        return evidences

    @staticmethod
    def _build_cache_key(company: str, role: str, field: str) -> str:
        raw = f"{company.strip().lower()}|{role.strip().lower()}|{field.strip().lower()}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest()

    async def _get_cached_evidence(self, cache_key: str) -> Optional[ResearchEvidence]:
        try:
            async with async_session() as session:
                stmt = select(ResearchCacheModel).where(ResearchCacheModel.cache_key == cache_key)
                row = (await session.execute(stmt)).scalars().first()
                if row and row.evidence:
                    if row.created_at and (datetime.utcnow() - row.created_at) < timedelta(days=CACHE_TTL_DAYS):
                        data = row.evidence[0] if isinstance(row.evidence, list) else row.evidence
                        return ResearchEvidence(**data)
        except Exception as exc:
            print(f"[ResearchService] Cache read warning: {exc}")
        return None

    async def _save_cached_evidence(self, cache_key: str, company: str, role: str, field: str, evidence: ResearchEvidence):
        try:
            async with async_session() as session:
                stmt = select(ResearchCacheModel).where(ResearchCacheModel.cache_key == cache_key)
                row = (await session.execute(stmt)).scalars().first()
                payload = evidence.model_dump()
                if row:
                    row.evidence = payload
                    row.created_at = datetime.utcnow()
                else:
                    session.add(
                        ResearchCacheModel(
                            cache_key=cache_key,
                            company=company[:128],
                            role=role[:128],
                            field=field[:64],
                            evidence=payload,
                            created_at=datetime.utcnow(),
                        )
                    )
                await session.commit()
        except Exception as exc:
            print(f"[ResearchService] Cache write warning: {exc}")

    async def research_field(
        self, company: str, role: str, field: str, source_url: str = ""
    ) -> Optional[ResearchEvidence]:
        cache_key = self._build_cache_key(company, role, field)
        cached = await self._get_cached_evidence(cache_key)
        if cached:
            return cached

        # 1. Try reading the official job posting URL directly if location/work_mode/salary might be there
        if source_url and source_url.startswith("http"):
            page_text = await self.reader_tool.read_page(source_url)
            if page_text:
                extracted = await self._extract_field_value(field, page_text[:2500], company, role)
                if extracted:
                    src_type = self.search_tool._classify_source_url(source_url)
                    conf = get_confidence_for_source(src_type)
                    evidence = ResearchEvidence(
                        field=field,
                        value=extracted,
                        source_url=source_url,
                        source_name=f"{company} Listing Page",
                        source_type=src_type,
                        confidence=conf,
                        confidence_tier=get_confidence_tier(conf),
                    )
                    await self._save_cached_evidence(cache_key, company, role, field, evidence)
                    return evidence

        # 2. Search web for external verification (Glassdoor / Levels.fyi / Careers / AmbitionBox)
        field_hint = {
            "stipend": "monthly stipend compensation",
            "salary": "annual salary compensation package",
            "work_mode": "remote hybrid in-office work policy",
            "location": "office location city",
        }.get(field, field)

        query = f"{company} {role} {field_hint}"
        results = await self.search_tool.search(query, num_results=3, allow_simulated=True)

        found_evidence = None
        if results:
            for res in results:
                snippet = res.get("snippet", "")
                url = res.get("url", "")
                source_type = res.get("source", "unknown")
                source_name = res.get("title", f"{company} Source")

                extracted_value = await self._extract_field_value(field, snippet, company, role)
                if extracted_value:
                    confidence = get_confidence_for_source(source_type)
                    found_evidence = ResearchEvidence(
                        field=field,
                        value=extracted_value,
                        source_url=url,
                        source_name=source_name,
                        source_type=source_type,
                        confidence=confidence,
                        confidence_tier=get_confidence_tier(confidence),
                    )
                    break

        if not found_evidence:
            found_evidence = ResearchEvidence(
                field=field,
                value="Not disclosed",
                source_url="",
                source_name="Web Search Exhausted",
                source_type="unknown",
                confidence=0.20,
                confidence_tier="Low",
            )

        await self._save_cached_evidence(cache_key, company, role, field, found_evidence)
        return found_evidence

    async def _extract_field_value(self, field: str, text: str, company: str, role: str) -> Optional[str]:
        if field in ["stipend", "salary"]:
            match = re.search(
                r"(?:₹|Rs\.?|\$|€|£)\s*[0-9][0-9,]*(?:\.[0-9]+)?(?:\s*(?:k|lpa|lakh|per month|/month|/mo|/yr|/year))?",
                text,
                re.IGNORECASE,
            )
            if match:
                return match.group(0).strip()
        elif field == "work_mode":
            low = text.lower()
            if "hybrid" in low:
                return "Hybrid"
            if "remote" in low:
                return "Remote"
            if "in-office" in low or "on-site" in low or "onsite" in low:
                return "In-office"
        elif field == "location":
            for loc in [
                "Bangalore", "Bengaluru", "Hyderabad", "Pune", "Mumbai", "Delhi NCR", "Chennai",
                "New York", "San Francisco", "London", "Berlin", "Singapore", "Remote",
            ]:
                if loc.lower() in text.lower():
                    return loc

        if self.client and len(text) > 25:
            try:
                prompt = f"""Extract the exact '{field}' value for {company} - {role} from the text below.
Return JSON: {{"value": "..."}} or {{"value": null}} if not explicitly stated. Never guess.
Text:
{text[:1800]}
"""
                resp = await asyncio.to_thread(
                    self.client.models.generate_content,
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(response_mime_type="application/json"),
                )
                data = json.loads(resp.text)
                if data.get("value"):
                    return str(data["value"])
            except Exception:
                pass

        return None

    def _apply_evidence_to_job(self, job: Job, evidence: ResearchEvidence):
        if not evidence.value or evidence.value in ["Not disclosed", "None", "null"]:
            return

        if evidence.field in ("stipend", "salary"):
            digits = re.findall(r"\d+(?:\.\d+)?", evidence.value.replace(",", ""))
            if digits:
                val = float(digits[0])
                low = evidence.value.lower()
                if "k" in low and val < 1000:
                    val *= 1000
                elif ("lpa" in low or "lakh" in low) and val < 1000:
                    val *= 100000
                int_val = int(val)
                if int_val >= 500:
                    if evidence.field == "stipend":
                        job.stipend_min = int_val
                        job.stipend_max = int_val
                    else:
                        job.salary_min = int_val
                        job.salary_max = int_val
                    if "₹" in evidence.value or "rs" in low or "lpa" in low:
                        job.currency = "INR"
                    elif "$" in evidence.value:
                        job.currency = "USD"
                    elif "€" in evidence.value:
                        job.currency = "EUR"
        elif evidence.field == "work_mode":
            job.work_mode = evidence.value
        elif evidence.field == "location":
            job.location = evidence.value
