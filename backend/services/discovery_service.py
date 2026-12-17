import asyncio
import html
import random
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import List, Dict, Any, Optional, Set, Tuple
import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from backend.core.logging import logger
from backend.schemas.preferences import UserPreferences
from backend.schemas.job import PortalQueryStatus
from backend.schemas.sectors import ALL_SECTORS_LABEL, classify_sector, get_sector_metadata
from backend.tools.web_search import WebSearchTool


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)


class PortalCircuitBreaker:
    """Trips after consecutive portal failures so dead boards don't stall searches."""

    def __init__(self, failure_threshold: int = 3, reset_seconds: int = 600):
        self._failures: Dict[str, int] = {}
        self._open_until: Dict[str, float] = {}
        self._threshold = failure_threshold
        self._reset_seconds = reset_seconds

    def is_open(self, portal_id: str) -> bool:
        return time.monotonic() < self._open_until.get(portal_id, 0.0)

    def record_success(self, portal_id: str) -> None:
        self._failures[portal_id] = 0
        self._open_until.pop(portal_id, None)

    def record_failure(self, portal_id: str) -> None:
        cnt = self._failures.get(portal_id, 0) + 1
        self._failures[portal_id] = cnt
        if cnt >= self._threshold:
            self._open_until[portal_id] = time.monotonic() + self._reset_seconds
            logger.warning(f"Portal circuit opened for {portal_id} ({self._reset_seconds}s)")

    def reset_all(self) -> None:
        self._failures.clear()
        self._open_until.clear()


_PORTAL_CIRCUITS = PortalCircuitBreaker()


async def http_get_with_retry(
    client: httpx.AsyncClient,
    url: str,
    params: Optional[Dict[str, Any]] = None,
    max_retries: int = 2,
) -> httpx.Response:
    """GET with exponential backoff + jitter on 429 / 5xx / transient network errors."""
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            resp = await client.get(url, params=params)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                backoff = (0.6 * (2 ** attempt)) + random.uniform(0.05, 0.25)
                await asyncio.sleep(backoff)
                continue
            resp.raise_for_status()
            return resp
        except Exception as exc:
            last_exc = exc
            if attempt < max_retries:
                backoff = (0.6 * (2 ** attempt)) + random.uniform(0.05, 0.25)
                await asyncio.sleep(backoff)
                continue
            raise last_exc
    raise last_exc  # pragma: no cover


class RawJob(BaseModel):
    title: str
    company: str
    raw_text: str
    source_url: str
    portal_id: str = "direct"
    portal_name: str = "Career Portal"
    sector: str = "Software & IT"
    location: str = ""
    work_mode: Optional[str] = None
    employment_type: str = ""
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    stipend_min: Optional[int] = None
    stipend_max: Optional[int] = None
    currency: str = "USD"
    skills: List[str] = Field(default_factory=list)
    posted_at: Optional[datetime] = None


def _clean_html(raw_html: str, max_len: int = 2500) -> str:
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    if "<" in unescaped and ">" in unescaped:
        soup = BeautifulSoup(unescaped, "html.parser")
        text = soup.get_text(separator=" ", strip=True)
    else:
        text = unescaped
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len]


def _parse_iso_or_rfc_date(val: Any) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, (int, float)):
        try:
            return datetime.fromtimestamp(float(val), tz=timezone.utc).replace(tzinfo=None)
        except Exception:
            return None
    s = str(val).strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        pass
    try:
        dt = parsedate_to_datetime(s)
        return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        return None


def _normalize_employment_type(raw_type: Any, title: str = "") -> str:
    combined = f"{raw_type or ''} {title}".lower()
    if any(k in combined for k in ["intern", "internship", "co-op", "trainee", "apprentice"]):
        return "Internship"
    if any(k in combined for k in ["contract", "freelance", "temporary", "part-time", "part_time"]):
        return "Contract"
    if any(k in combined for k in ["full-time", "full_time", "full time", "permanent", "fulltime"]):
        return "Full-time"
    return "Full-time" if raw_type else ""


def _parse_salary_string(salary_str: str) -> Tuple[Optional[int], Optional[int], str]:
    if not salary_str:
        return None, None, "USD"
    currency = "INR" if ("₹" in salary_str or "inr" in salary_str.lower() or "rs" in salary_str.lower()) else "USD"
    if "€" in salary_str or "eur" in salary_str.lower():
        currency = "EUR"
    elif "£" in salary_str or "gbp" in salary_str.lower():
        currency = "GBP"

    nums = re.findall(r"(\d[\d,]*)\s*(k|K)?", salary_str)
    parsed: List[int] = []
    for num_str, k_suffix in nums:
        try:
            val = int(num_str.replace(",", ""))
            if k_suffix:
                val *= 1000
            if val >= 500:
                parsed.append(val)
        except ValueError:
            continue
    if not parsed:
        return None, None, currency
    if len(parsed) == 1:
        return parsed[0], parsed[0], currency
    return min(parsed[0], parsed[1]), max(parsed[0], parsed[1]), currency


class SearchProvider(ABC):
    portal_id: str = "base"
    portal_name: str = "Base Portal"
    category: str = "public_api"

    @abstractmethod
    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        pass


class RemotivePortalAdapter(SearchProvider):
    portal_id = "remotive"
    portal_name = "Remotive"
    category = "public_api"

    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        params: Dict[str, Any] = {"limit": 40}
        meta = get_sector_metadata(prefs.sector)
        if meta and meta.get("remotive_slug") and meta["remotive_slug"] != "all-others":
            params["category"] = meta["remotive_slug"]

        async with httpx.AsyncClient(timeout=12.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            resp = await http_get_with_retry(client, "https://remotive.com/api/remote-jobs", params=params)
            data = resp.json()

        jobs: List[RawJob] = []
        for item in data.get("jobs", [])[:40]:
            title = item.get("title", "")
            company = item.get("company_name", "Unknown")
            desc = _clean_html(item.get("description", ""))
            cat = item.get("category", "")
            sal_min, sal_max, curr = _parse_salary_string(item.get("salary", ""))
            emp_type = _normalize_employment_type(item.get("job_type", ""), title)
            jobs.append(
                RawJob(
                    title=title,
                    company=company,
                    raw_text=desc,
                    source_url=item.get("url", ""),
                    portal_id=self.portal_id,
                    portal_name=self.portal_name,
                    sector=classify_sector(title, desc, cat, prefs.sector),
                    location=item.get("candidate_required_location") or "Remote",
                    work_mode="Remote",
                    employment_type=emp_type,
                    salary_min=sal_min if emp_type != "Internship" else None,
                    salary_max=sal_max if emp_type != "Internship" else None,
                    stipend_min=sal_min if emp_type == "Internship" else None,
                    stipend_max=sal_max if emp_type == "Internship" else None,
                    currency=curr,
                    skills=list(item.get("tags") or [])[:12],
                    posted_at=_parse_iso_or_rfc_date(item.get("publication_date")),
                )
            )
        return jobs


class JobicyPortalAdapter(SearchProvider):
    portal_id = "jobicy"
    portal_name = "Jobicy"
    category = "public_api"

    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        params: Dict[str, Any] = {"count": 30}
        meta = get_sector_metadata(prefs.sector)
        if meta and meta.get("jobicy_slug"):
            params["industry"] = meta["jobicy_slug"]

        async with httpx.AsyncClient(timeout=12.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            resp = await http_get_with_retry(client, "https://jobicy.com/api/v2/remote-jobs", params=params)
            data = resp.json()

        jobs: List[RawJob] = []
        for item in data.get("jobs", [])[:30]:
            title = item.get("jobTitle", "")
            company = item.get("companyName", "Unknown")
            desc = _clean_html(item.get("jobDescription") or item.get("jobExcerpt") or "")
            industry = ", ".join(item.get("jobIndustry") or []) if isinstance(item.get("jobIndustry"), list) else str(item.get("jobIndustry") or "")
            job_type_raw = ", ".join(item.get("jobType") or []) if isinstance(item.get("jobType"), list) else str(item.get("jobType") or "")
            emp_type = _normalize_employment_type(job_type_raw, title)
            sal_min = int(item["annualSalaryMin"]) if str(item.get("annualSalaryMin") or "").isdigit() else None
            sal_max = int(item["annualSalaryMax"]) if str(item.get("annualSalaryMax") or "").isdigit() else None
            jobs.append(
                RawJob(
                    title=title,
                    company=company,
                    raw_text=desc,
                    source_url=item.get("url", ""),
                    portal_id=self.portal_id,
                    portal_name=self.portal_name,
                    sector=classify_sector(title, desc, industry, prefs.sector),
                    location=item.get("jobGeo") or "Remote",
                    work_mode="Remote",
                    employment_type=emp_type,
                    salary_min=sal_min,
                    salary_max=sal_max,
                    currency=item.get("salaryCurrency") or "USD",
                    posted_at=_parse_iso_or_rfc_date(item.get("pubDate")),
                )
            )
        return jobs


class ArbeitnowPortalAdapter(SearchProvider):
    portal_id = "arbeitnow"
    portal_name = "Arbeitnow"
    category = "public_api"

    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        async with httpx.AsyncClient(timeout=14.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            resp = await http_get_with_retry(client, "https://www.arbeitnow.com/api/job-board-api")
            data = resp.json()

        jobs: List[RawJob] = []
        for item in data.get("data", [])[:50]:
            title = item.get("title", "")
            company = item.get("company_name", "Unknown")
            desc = _clean_html(item.get("description", ""))
            tags = list(item.get("tags") or [])
            job_types = ", ".join(item.get("job_types") or [])
            is_remote = bool(item.get("remote"))
            jobs.append(
                RawJob(
                    title=title,
                    company=company,
                    raw_text=desc,
                    source_url=item.get("url", ""),
                    portal_id=self.portal_id,
                    portal_name=self.portal_name,
                    sector=classify_sector(title, desc, " ".join(tags), prefs.sector),
                    location=item.get("location") or ("Remote" if is_remote else ""),
                    work_mode="Remote" if is_remote else "In-office",
                    employment_type=_normalize_employment_type(job_types, title),
                    skills=tags[:10],
                    posted_at=_parse_iso_or_rfc_date(item.get("created_at")),
                )
            )
        return jobs


class WorkingNomadsPortalAdapter(SearchProvider):
    portal_id = "workingnomads"
    portal_name = "Working Nomads"
    category = "public_api"

    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        async with httpx.AsyncClient(timeout=12.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            resp = await http_get_with_retry(client, "https://www.workingnomads.com/api/exposed_jobs/")
            data = resp.json()

        items = data if isinstance(data, list) else []
        jobs: List[RawJob] = []
        for item in items[:50]:
            title = item.get("title", "")
            company = item.get("company_name", "Unknown")
            desc = _clean_html(item.get("description", ""))
            cat = item.get("category_name", "")
            tags_raw = item.get("tags") or ""
            skills = [t.strip() for t in tags_raw.split(",") if t.strip()][:10] if isinstance(tags_raw, str) else []
            jobs.append(
                RawJob(
                    title=title,
                    company=company,
                    raw_text=desc,
                    source_url=item.get("url", ""),
                    portal_id=self.portal_id,
                    portal_name=self.portal_name,
                    sector=classify_sector(title, desc, f"{cat} {' '.join(skills)}", prefs.sector),
                    location=item.get("location") or "Remote",
                    work_mode="Remote",
                    employment_type=_normalize_employment_type("", title),
                    skills=skills,
                    posted_at=_parse_iso_or_rfc_date(item.get("pub_date")),
                )
            )
        return jobs


class RemoteOKPortalAdapter(SearchProvider):
    portal_id = "remoteok"
    portal_name = "RemoteOK"
    category = "public_api"

    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        async with httpx.AsyncClient(timeout=12.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            resp = await http_get_with_retry(client, "https://remoteok.com/api")
            data = resp.json()

        items = data[1:] if isinstance(data, list) and len(data) > 1 else []
        jobs: List[RawJob] = []
        for item in items[:50]:
            if not isinstance(item, dict) or not item.get("position"):
                continue
            title = item.get("position", "")
            company = item.get("company", "Unknown")
            desc = _clean_html(item.get("description", ""))
            tags = [str(t) for t in (item.get("tags") or [])]
            sal_min = item.get("salary_min") if isinstance(item.get("salary_min"), int) and item.get("salary_min", 0) > 0 else None
            sal_max = item.get("salary_max") if isinstance(item.get("salary_max"), int) and item.get("salary_max", 0) > 0 else None
            jobs.append(
                RawJob(
                    title=title,
                    company=company,
                    raw_text=desc,
                    source_url=item.get("apply_url") or item.get("url") or "",
                    portal_id=self.portal_id,
                    portal_name=self.portal_name,
                    sector=classify_sector(title, desc, " ".join(tags), prefs.sector),
                    location=item.get("location") or "Remote",
                    work_mode="Remote",
                    employment_type=_normalize_employment_type("", title),
                    salary_min=sal_min,
                    salary_max=sal_max,
                    currency="USD",
                    skills=tags[:10],
                    posted_at=_parse_iso_or_rfc_date(item.get("date")),
                )
            )
        return jobs


class HimalayasPortalAdapter(SearchProvider):
    portal_id = "himalayas"
    portal_name = "Himalayas"
    category = "public_api"

    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        async with httpx.AsyncClient(timeout=12.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            resp = await http_get_with_retry(client, "https://himalayas.app/jobs/api", params={"limit": 30})
            data = resp.json()

        jobs: List[RawJob] = []
        for item in data.get("jobs", [])[:30]:
            title = item.get("title", "")
            company = item.get("companyName", "Unknown")
            desc = _clean_html(item.get("description") or item.get("excerpt") or "")
            cats = list(item.get("categories") or []) + list(item.get("parentCategories") or [])
            locs = list(item.get("locationRestrictions") or [])
            sal_min = item.get("minSalary") if isinstance(item.get("minSalary"), int) else None
            sal_max = item.get("maxSalary") if isinstance(item.get("maxSalary"), int) else None
            jobs.append(
                RawJob(
                    title=title,
                    company=company,
                    raw_text=desc,
                    source_url=item.get("applicationLink") or item.get("guid") or "",
                    portal_id=self.portal_id,
                    portal_name=self.portal_name,
                    sector=classify_sector(title, desc, " ".join(cats), prefs.sector),
                    location=", ".join(locs[:2]) if locs else "Remote",
                    work_mode="Remote",
                    employment_type=_normalize_employment_type(item.get("employmentType", ""), title),
                    salary_min=sal_min,
                    salary_max=sal_max,
                    currency=item.get("currency") or "USD",
                    skills=[c.replace("-", " ").title() for c in cats[:6]],
                    posted_at=_parse_iso_or_rfc_date(item.get("pubDate")),
                )
            )
        return jobs


class WeWorkRemotelyPortalAdapter(SearchProvider):
    portal_id = "weworkremotely"
    portal_name = "We Work Remotely"
    category = "rss_feed"

    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        meta = get_sector_metadata(prefs.sector)
        slug = meta.get("wwr_slug") if meta else "remote-jobs"
        url = f"https://weworkremotely.com/categories/{slug}.rss" if slug != "remote-jobs" else "https://weworkremotely.com/remote-jobs.rss"

        async with httpx.AsyncClient(timeout=12.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            resp = await http_get_with_retry(client, url)
            xml_text = resp.text

        root = ET.fromstring(xml_text)
        jobs: List[RawJob] = []
        for item in root.findall("./channel/item")[:25]:
            raw_title = (item.findtext("title") or "").strip()
            if ":" in raw_title:
                company, title = [p.strip() for p in raw_title.split(":", 1)]
            else:
                company, title = "Remote Company", raw_title
            desc = _clean_html(item.findtext("description") or "")
            region = (item.findtext("region") or "").strip()
            category = (item.findtext("category") or "").strip()
            jobs.append(
                RawJob(
                    title=title,
                    company=company,
                    raw_text=desc,
                    source_url=(item.findtext("link") or "").strip(),
                    portal_id=self.portal_id,
                    portal_name=self.portal_name,
                    sector=classify_sector(title, desc, category, prefs.sector),
                    location=region or "Remote",
                    work_mode="Remote",
                    employment_type=_normalize_employment_type(item.findtext("type") or "", title),
                    posted_at=_parse_iso_or_rfc_date(item.findtext("pubDate")),
                )
            )
        return jobs


GREENHOUSE_BOARDS_BY_SECTOR: Dict[str, List[Tuple[str, str]]] = {
    "Software & IT": [("figma", "Figma"), ("datadog", "Datadog"), ("discord", "Discord"), ("stripe", "Stripe")],
    "AI & Data Science": [("anthropic", "Anthropic"), ("scaleai", "Scale AI"), ("databricks", "Databricks")],
    "Product & Design": [("figma", "Figma"), ("airbnb", "Airbnb"), ("discord", "Discord")],
    "Finance & FinTech": [("stripe", "Stripe"), ("coinbase", "Coinbase"), ("brex", "Brex")],
    "Marketing & Growth": [("hubspot", "HubSpot"), ("figma", "Figma"), ("airbnb", "Airbnb")],
    "Sales & Business Dev": [("stripe", "Stripe"), ("datadog", "Datadog"), ("hubspot", "HubSpot")],
    "Operations & Supply Chain": [("airbnb", "Airbnb"), ("stripe", "Stripe"), ("brex", "Brex")],
    "Healthcare & Biotech": [("tempus", "Tempus"), ("recursion", "Recursion")],
    "HR & People": [("stripe", "Stripe"), ("figma", "Figma"), ("coursera", "Coursera")],
    "Legal & Compliance": [("coinbase", "Coinbase"), ("stripe", "Stripe"), ("anthropic", "Anthropic")],
    "Education & EdTech": [("coursera", "Coursera"), ("duolingo", "Duolingo"), ("khanacademy", "Khan Academy")],
    "Core Engineering": [("anduril", "Anduril"), ("verkada", "Verkada"), ("zipline", "Zipline")],
}


class GreenhousePortalAdapter(SearchProvider):
    portal_id = "greenhouse"
    portal_name = "Greenhouse ATS"
    category = "ats_board"

    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        boards = GREENHOUSE_BOARDS_BY_SECTOR.get(
            prefs.sector,
            [("stripe", "Stripe"), ("anthropic", "Anthropic"), ("figma", "Figma"), ("coursera", "Coursera")],
        )[:4]

        async def _fetch_board(client: httpx.AsyncClient, slug: str, company_name: str) -> List[RawJob]:
            try:
                resp = await client.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", params={"content": "true"})
                if resp.status_code != 200:
                    return []
                data = resp.json()
                out: List[RawJob] = []
                for item in data.get("jobs", [])[:15]:
                    title = item.get("title", "")
                    loc = (item.get("location") or {}).get("name", "")
                    desc = _clean_html(item.get("content", ""))
                    depts = " ".join(d.get("name", "") for d in (item.get("departments") or []))
                    out.append(
                        RawJob(
                            title=title,
                            company=company_name,
                            raw_text=desc,
                            source_url=item.get("absolute_url", ""),
                            portal_id=self.portal_id,
                            portal_name=f"{self.portal_name} ({company_name})",
                            sector=classify_sector(title, desc, depts, prefs.sector),
                            location=loc,
                            work_mode="Remote" if "remote" in loc.lower() else ("Hybrid" if "hybrid" in desc.lower() else None),
                            employment_type=_normalize_employment_type("", title),
                            posted_at=_parse_iso_or_rfc_date(item.get("updated_at")),
                        )
                    )
                return out
            except Exception:
                return []

        async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
            batches = await asyncio.gather(*[_fetch_board(client, slug, cname) for slug, cname in boards])

        return [j for batch in batches for j in batch]


ASHBY_BOARDS_BY_SECTOR: Dict[str, List[Tuple[str, str]]] = {
    "Software & IT": [("linear", "Linear"), ("ramp", "Ramp"), ("openai", "OpenAI")],
    "AI & Data Science": [("openai", "OpenAI"), ("cohere", "Cohere"), ("ramp", "Ramp")],
    "Product & Design": [("linear", "Linear"), ("notion", "Notion"), ("ramp", "Ramp")],
    "Finance & FinTech": [("ramp", "Ramp"), ("deel", "Deel")],
    "Marketing & Growth": [("notion", "Notion"), ("deel", "Deel"), ("ramp", "Ramp")],
    "Sales & Business Dev": [("ramp", "Ramp"), ("deel", "Deel"), ("linear", "Linear")],
    "Operations & Supply Chain": [("ramp", "Ramp"), ("openai", "OpenAI")],
    "HR & People": [("deel", "Deel"), ("openai", "OpenAI"), ("ramp", "Ramp")],
    "Legal & Compliance": [("openai", "OpenAI"), ("ramp", "Ramp"), ("deel", "Deel")],
}


class AshbyPortalAdapter(SearchProvider):
    portal_id = "ashby"
    portal_name = "Ashby ATS"
    category = "ats_board"

    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        boards = ASHBY_BOARDS_BY_SECTOR.get(
            prefs.sector,
            [("linear", "Linear"), ("ramp", "Ramp"), ("openai", "OpenAI")],
        )[:3]

        async def _fetch_board(client: httpx.AsyncClient, slug: str, company_name: str) -> List[RawJob]:
            try:
                resp = await client.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
                if resp.status_code != 200:
                    return []
                data = resp.json()
                out: List[RawJob] = []
                for item in data.get("jobs", [])[:15]:
                    if item.get("isListed") is False:
                        continue
                    title = item.get("title", "")
                    loc = item.get("location") or ""
                    dept = f"{item.get('department', '')} {item.get('team', '')}".strip()
                    desc = _clean_html(item.get("descriptionPlain") or item.get("descriptionHtml") or "")
                    is_remote = bool(item.get("isRemote")) or "remote" in (item.get("workplaceType") or "").lower()
                    work_mode = "Remote" if is_remote else (item.get("workplaceType") or None)
                    out.append(
                        RawJob(
                            title=title,
                            company=company_name,
                            raw_text=desc,
                            source_url=item.get("jobUrl") or item.get("applyUrl") or "",
                            portal_id=self.portal_id,
                            portal_name=f"{self.portal_name} ({company_name})",
                            sector=classify_sector(title, desc, dept, prefs.sector),
                            location=loc or ("Remote" if is_remote else ""),
                            work_mode=work_mode,
                            employment_type=_normalize_employment_type(item.get("employmentType", ""), title),
                            posted_at=_parse_iso_or_rfc_date(item.get("publishedAt")),
                        )
                    )
                return out
            except Exception:
                return []

        async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
            batches = await asyncio.gather(*[_fetch_board(client, slug, cname) for slug, cname in boards])

        return [j for batch in batches for j in batch]


LEVER_BOARDS_BY_SECTOR: Dict[str, List[Tuple[str, str]]] = {
    "Software & IT": [("palantir", "Palantir"), ("zoox", "Zoox")],
    "AI & Data Science": [("palantir", "Palantir"), ("zoox", "Zoox")],
    "Finance & FinTech": [("wealthfront", "Wealthfront"), ("palantir", "Palantir")],
    "Healthcare & Biotech": [("ro", "Ro")],
    "Core Engineering": [("zoox", "Zoox"), ("palantir", "Palantir")],
    "Operations & Supply Chain": [("zoox", "Zoox"), ("ro", "Ro"), ("palantir", "Palantir")],
    "Sales & Business Dev": [("palantir", "Palantir")],
    "Legal & Compliance": [("palantir", "Palantir"), ("ro", "Ro")],
}


class LeverPortalAdapter(SearchProvider):
    portal_id = "lever"
    portal_name = "Lever ATS"
    category = "ats_board"

    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        boards = LEVER_BOARDS_BY_SECTOR.get(
            prefs.sector,
            [("palantir", "Palantir"), ("ro", "Ro"), ("wealthfront", "Wealthfront")],
        )[:3]

        async def _fetch_board(client: httpx.AsyncClient, slug: str, company_name: str) -> List[RawJob]:
            try:
                resp = await client.get(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"})
                if resp.status_code != 200:
                    return []
                items = resp.json()
                if not isinstance(items, list):
                    return []
                out: List[RawJob] = []
                for item in items[:15]:
                    title = item.get("text", "")
                    cats = item.get("categories") or {}
                    loc = cats.get("location", "")
                    dept = f"{cats.get('department', '')} {cats.get('team', '')}".strip()
                    desc = _clean_html(item.get("descriptionPlain") or item.get("description") or "")
                    workplace = item.get("workplaceType") or ""
                    out.append(
                        RawJob(
                            title=title,
                            company=company_name,
                            raw_text=desc,
                            source_url=item.get("hostedUrl") or item.get("applyUrl") or "",
                            portal_id=self.portal_id,
                            portal_name=f"{self.portal_name} ({company_name})",
                            sector=classify_sector(title, desc, dept, prefs.sector),
                            location=loc,
                            work_mode=workplace.title() if workplace and workplace.lower() != "unspecified" else ("Remote" if "remote" in loc.lower() else None),
                            employment_type=_normalize_employment_type(cats.get("commitment", ""), title),
                            posted_at=_parse_iso_or_rfc_date(item.get("createdAt") / 1000 if item.get("createdAt") else None),
                        )
                    )
                return out
            except Exception:
                return []

        async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
            batches = await asyncio.gather(*[_fetch_board(client, slug, cname) for slug, cname in boards])

        return [j for batch in batches for j in batch]


class WebPortalsSearchAdapter(SearchProvider):
    portal_id = "web_portals"
    portal_name = "LinkedIn / Naukri / Indeed / Internshala Search"
    category = "web_search"

    def __init__(self):
        self.search_tool = WebSearchTool()

    async def fetch_jobs(self, prefs: UserPreferences) -> List[RawJob]:
        if not self.search_tool.has_live_key():
            return []

        roles = " ".join(prefs.target_roles[:2]) or "Jobs"
        sector_part = "" if prefs.sector == ALL_SECTORS_LABEL else prefs.sector
        loc_part = " ".join(prefs.preferred_locations[:2])
        emp_part = "" if prefs.employment_type == "Any" else prefs.employment_type
        portal_sites = (
            "site:linkedin.com/jobs OR site:indeed.com OR site:naukri.com "
            "OR site:internshala.com OR site:wellfound.com OR site:glassdoor.com"
        )
        query = f"{roles} {sector_part} {emp_part} {loc_part} hiring {portal_sites}".strip()
        results = await self.search_tool.search(query, num_results=8, allow_simulated=False)

        raw_jobs: List[RawJob] = []
        for r in results:
            title_raw = r.get("title", "").strip()
            url = r.get("url", "")
            snippet = _clean_html(r.get("snippet", ""))
            if not title_raw or not url:
                continue

            company = self._extract_company_from_title_or_url(title_raw, url)
            clean_title = title_raw.split(" - ")[0].split(" | ")[0].strip()[:120]
            sub_portal = self._detect_subportal(url)
            loc_guess = self._detect_location(f"{title_raw} {snippet}", prefs.preferred_locations)
            emp_guess = _normalize_employment_type(prefs.employment_type if prefs.employment_type != "Any" else "", f"{title_raw} {snippet}")

            raw_jobs.append(
                RawJob(
                    title=clean_title,
                    company=company,
                    raw_text=snippet,
                    source_url=url,
                    portal_id=self.portal_id,
                    portal_name=sub_portal,
                    sector=classify_sector(clean_title, snippet, prefs.sector, prefs.sector),
                    location=loc_guess,
                    work_mode="Remote" if "remote" in f"{title_raw} {snippet}".lower() else None,
                    employment_type=emp_guess,
                )
            )
        return raw_jobs

    @staticmethod
    def _detect_subportal(url: str) -> str:
        u = url.lower()
        if "linkedin.com" in u:
            return "LinkedIn Jobs"
        if "naukri.com" in u:
            return "Naukri"
        if "indeed." in u:
            return "Indeed"
        if "internshala.com" in u:
            return "Internshala"
        if "wellfound.com" in u:
            return "Wellfound"
        if "glassdoor." in u:
            return "Glassdoor"
        return "Web Job Search"

    @staticmethod
    def _extract_company_from_title_or_url(title: str, url: str) -> str:
        for sep in [" - ", " | ", " at ", " @ "]:
            if sep in title:
                parts = [p.strip() for p in title.split(sep)]
                if len(parts) >= 2 and parts[1] and not any(b in parts[1].lower() for b in ["linkedin", "indeed", "naukri", "glassdoor", "internshala"]):
                    return parts[1][:60]
        domain = urllib.parse.urlparse(url).netloc.replace("www.", "").split(".")[0]
        return domain.title() if domain else "Verified Employer"

    @staticmethod
    def _detect_location(text: str, preferred_locations: List[str]) -> str:
        low = text.lower()
        for loc in preferred_locations + ["Bangalore", "Bengaluru", "Hyderabad", "Mumbai", "Pune", "Delhi", "Remote", "New York", "San Francisco", "London", "Berlin"]:
            if loc.lower() in low:
                return loc
        return ""


OFFLINE_SECTOR_CATALOG: List[Dict[str, Any]] = [
    {
        "title": "Software Engineering Intern",
        "company": "Google",
        "sector": "Software & IT",
        "skills": ["Python", "C++", "Go", "Algorithms", "Distributed Systems"],
        "location": "Bangalore",
        "work_mode": "Hybrid",
        "employment_type": "Internship",
        "raw_text": "Google is hiring Software Engineering Interns. Build scalable distributed systems and cloud infrastructure. Skills: Python, C++, Go, Algorithms.",
        "source_url": "https://careers.google.com/jobs/results/?q=Software%20Engineering%20Intern&location=India",
    },
    {
        "title": "AI / ML Research Intern",
        "company": "Microsoft Research",
        "sector": "AI & Data Science",
        "skills": ["Python", "PyTorch", "Deep Learning", "Transformers", "NLP", "LLMs"],
        "location": "Bangalore",
        "work_mode": "Hybrid",
        "employment_type": "Internship",
        "stipend_min": 100000,
        "raw_text": "Microsoft Research India is seeking Machine Learning Interns for multimodal reasoning LLMs. Skills: Python, PyTorch, Deep Learning, LLMs. Stipend: ₹1,00,000 / month.",
        "source_url": "https://careers.microsoft.com/v2/global/en/home.html",
    },
    {
        "title": "Full Stack Engineer",
        "company": "Postman",
        "sector": "Software & IT",
        "skills": ["React", "TypeScript", "Node.js", "PostgreSQL", "Docker"],
        "location": "Remote",
        "work_mode": "Remote",
        "employment_type": "Full-time",
        "raw_text": "Postman is hiring Full Stack Engineers to build API tooling and collaborative developer platforms. Skills: React, TypeScript, Node.js, PostgreSQL.",
        "source_url": "https://www.postman.com/company/careers/",
    },
    {
        "title": "Product Designer (UI/UX)",
        "company": "Figma",
        "sector": "Product & Design",
        "skills": ["Figma", "Design Systems", "UI/UX", "Prototyping", "User Research"],
        "location": "Remote",
        "work_mode": "Remote",
        "employment_type": "Full-time",
        "raw_text": "Figma is hiring Product Designers to craft collaborative design tools and component libraries. Skills: Figma, Design Systems, Prototyping, User Research.",
        "source_url": "https://www.figma.com/careers/",
    },
    {
        "title": "FinTech Risk & Financial Analyst",
        "company": "Razorpay",
        "sector": "Finance & FinTech",
        "skills": ["Financial Modeling", "SQL", "Python", "Risk Analysis", "Payments"],
        "location": "Bangalore",
        "work_mode": "Hybrid",
        "employment_type": "Full-time",
        "raw_text": "Razorpay is hiring Financial & Risk Analysts to model merchant payment flows, reconciliation, and credit underwriting. Skills: Financial Modeling, SQL, Risk Analysis.",
        "source_url": "https://razorpay.com/careers/",
    },
    {
        "title": "Growth & Performance Marketing Specialist",
        "company": "CRED",
        "sector": "Marketing & Growth",
        "skills": ["SEO", "Performance Marketing", "Growth Analytics", "Content Strategy", "CRM"],
        "location": "Bangalore",
        "work_mode": "In-office",
        "employment_type": "Full-time",
        "raw_text": "CRED is hiring Growth Marketing Specialists to drive member acquisition and lifecycle retention campaigns. Skills: SEO, Performance Marketing, Growth Analytics.",
        "source_url": "https://cred.club/careers",
    },
    {
        "title": "Clinical Bioinformatics & Healthcare Data Analyst",
        "company": "Tempus",
        "sector": "Healthcare & Biotech",
        "skills": ["Bioinformatics", "Python", "Genomics", "Clinical Data", "SQL"],
        "location": "Remote",
        "work_mode": "Remote",
        "employment_type": "Full-time",
        "raw_text": "Tempus is looking for Healthcare Data & Bioinformatics Analysts to accelerate precision medicine insights. Skills: Bioinformatics, Python, Genomics, SQL.",
        "source_url": "https://www.tempus.com/careers/",
    },
    {
        "title": "Enterprise Account Executive",
        "company": "Stripe",
        "sector": "Sales & Business Dev",
        "skills": ["Enterprise Sales", "B2B SaaS", "Negotiation", "Pipeline Management"],
        "location": "Mumbai",
        "work_mode": "Hybrid",
        "employment_type": "Full-time",
        "raw_text": "Stripe is hiring Enterprise Account Executives to partner with fast-growing commerce leaders. Skills: Enterprise Sales, B2B SaaS, Negotiation.",
        "source_url": "https://stripe.com/jobs",
    },
    {
        "title": "Supply Chain & Marketplace Operations Manager",
        "company": "Swiggy",
        "sector": "Operations & Supply Chain",
        "skills": ["Operations", "Supply Chain", "SQL", "Excel", "Logistics"],
        "location": "Bangalore",
        "work_mode": "In-office",
        "employment_type": "Full-time",
        "raw_text": "Swiggy is hiring Operations Managers to optimize dark-store fulfillment and last-mile delivery SLAs. Skills: Operations, Supply Chain, Logistics, SQL.",
        "source_url": "https://careers.swiggy.com/",
    },
    {
        "title": "Technical Recruiter & People Operations Partner",
        "company": "Atlassian",
        "sector": "HR & People",
        "skills": ["Technical Recruiting", "Talent Acquisition", "Employer Branding", "HRIS"],
        "location": "Remote",
        "work_mode": "Remote",
        "employment_type": "Full-time",
        "raw_text": "Atlassian is hiring Technical Recruiters to scale distributed engineering teams globally. Skills: Technical Recruiting, Talent Acquisition, HRIS.",
        "source_url": "https://www.atlassian.com/company/careers",
    },
    {
        "title": "Privacy & AI Regulatory Legal Counsel",
        "company": "Anthropic",
        "sector": "Legal & Compliance",
        "skills": ["Privacy Law", "GDPR", "AI Compliance", "Contract Negotiation"],
        "location": "Remote",
        "work_mode": "Remote",
        "employment_type": "Full-time",
        "raw_text": "Anthropic seeks Legal Counsel to advise on global AI governance, data privacy, and enterprise commercial agreements. Skills: Privacy Law, GDPR, AI Compliance.",
        "source_url": "https://www.anthropic.com/careers",
    },
    {
        "title": "Embedded Robotics & Firmware Engineer",
        "company": "Zipline",
        "sector": "Core Engineering",
        "skills": ["Embedded C", "C++", "RTOS", "Robotics", "PCB", "Hardware"],
        "location": "Remote",
        "work_mode": "Hybrid",
        "employment_type": "Full-time",
        "raw_text": "Zipline is hiring Embedded Firmware Engineers for autonomous aerial logistics hardware. Skills: Embedded C, C++, RTOS, Robotics.",
        "source_url": "https://www.flyzipline.com/careers",
    },
]


class MultiPortalDiscoveryService:
    """
    Queries 10+ job portals concurrently, normalizes sector & metadata,
    filters by user preferences, diversifies across portals, and avoids stale repeats.
    """

    def __init__(self):
        self.adapters: Dict[str, SearchProvider] = {
            "remotive": RemotivePortalAdapter(),
            "jobicy": JobicyPortalAdapter(),
            "arbeitnow": ArbeitnowPortalAdapter(),
            "workingnomads": WorkingNomadsPortalAdapter(),
            "remoteok": RemoteOKPortalAdapter(),
            "himalayas": HimalayasPortalAdapter(),
            "weworkremotely": WeWorkRemotelyPortalAdapter(),
            "greenhouse": GreenhousePortalAdapter(),
            "ashby": AshbyPortalAdapter(),
            "lever": LeverPortalAdapter(),
            "web_portals": WebPortalsSearchAdapter(),
        }

    async def discover(
        self,
        prefs: UserPreferences,
        enabled_portal_ids: Optional[Set[str]] = None,
        seen_dedup_keys: Optional[Set[str]] = None,
        limit: int = 20,
    ) -> Tuple[List[RawJob], List[PortalQueryStatus]]:
        selected_ids = list(prefs.portals) if prefs.portals else list(self.adapters.keys())
        if enabled_portal_ids is not None:
            selected_ids = [pid for pid in selected_ids if pid in enabled_portal_ids]

        portal_statuses: List[PortalQueryStatus] = []
        active_adapters = [self.adapters[pid] for pid in selected_ids if pid in self.adapters]

        async def _run_adapter(adapter: SearchProvider) -> Tuple[PortalQueryStatus, List[RawJob]]:
            if _PORTAL_CIRCUITS.is_open(adapter.portal_id):
                return (
                    PortalQueryStatus(
                        portal_id=adapter.portal_id,
                        portal_name=adapter.portal_name,
                        category=adapter.category,
                        jobs_found=0,
                        status="skipped",
                        error="Circuit breaker open after repeated failures",
                    ),
                    [],
                )

            try:
                async with portal_sem:
                    jobs = await asyncio.wait_for(adapter.fetch_jobs(prefs), timeout=16.0)
                _PORTAL_CIRCUITS.record_success(adapter.portal_id)
                status = PortalQueryStatus(
                    portal_id=adapter.portal_id,
                    portal_name=adapter.portal_name,
                    category=adapter.category,
                    jobs_found=len(jobs),
                    status="ok" if jobs else "empty",
                )
                return status, jobs
            except Exception as exc:
                _PORTAL_CIRCUITS.record_failure(adapter.portal_id)
                err_msg = str(exc).strip() or type(exc).__name__
                status = PortalQueryStatus(
                    portal_id=adapter.portal_id,
                    portal_name=adapter.portal_name,
                    category=adapter.category,
                    jobs_found=0,
                    status="error",
                    error=err_msg[:180],
                )
                return status, []

        portal_sem = asyncio.Semaphore(6)
        results = await asyncio.gather(
            *[_run_adapter(ad) for ad in active_adapters],
            return_exceptions=True,
        )
        all_candidates: List[RawJob] = []
        for res in results:
            if isinstance(res, Exception):
                logger.warning(f"Portal adapter exception: {res}")
                continue
            status, portal_jobs = res
            portal_statuses.append(status)
            all_candidates.extend(portal_jobs)

        if not all_candidates:
            all_candidates = self._offline_fallback(prefs)
            portal_statuses.append(
                PortalQueryStatus(
                    portal_id="offline_fallback",
                    portal_name="Offline Sector Catalog",
                    category="fallback",
                    jobs_found=len(all_candidates),
                    status="ok",
                )
            )

        filtered = self._rank_and_diversify_candidates(
            all_candidates, prefs, seen_dedup_keys or set(), limit=limit
        )
        return filtered, portal_statuses

    def _offline_fallback(self, prefs: UserPreferences) -> List[RawJob]:
        out: List[RawJob] = []
        for item in OFFLINE_SECTOR_CATALOG:
            if prefs.sector != ALL_SECTORS_LABEL and item["sector"] != prefs.sector:
                continue
            out.append(
                RawJob(
                    title=item["title"],
                    company=item["company"],
                    raw_text=item["raw_text"],
                    source_url=item["source_url"],
                    portal_id="offline_fallback",
                    portal_name="Offline Sector Catalog",
                    sector=item["sector"],
                    location=item["location"],
                    work_mode=item["work_mode"],
                    employment_type=item["employment_type"],
                    stipend_min=item.get("stipend_min"),
                    stipend_max=item.get("stipend_min"),
                    skills=item["skills"],
                )
            )
        if not out:
            for item in OFFLINE_SECTOR_CATALOG[:6]:
                out.append(
                    RawJob(
                        title=item["title"],
                        company=item["company"],
                        raw_text=item["raw_text"],
                        source_url=item["source_url"],
                        portal_id="offline_fallback",
                        portal_name="Offline Sector Catalog",
                        sector=item["sector"],
                        location=item["location"],
                        work_mode=item["work_mode"],
                        employment_type=item["employment_type"],
                        stipend_min=item.get("stipend_min"),
                        stipend_max=item.get("stipend_min"),
                        skills=item["skills"],
                    )
                )
        return out

    def _rank_and_diversify_candidates(
        self,
        candidates: List[RawJob],
        prefs: UserPreferences,
        seen_dedup_keys: Set[str],
        limit: int = 20,
    ) -> List[RawJob]:
        from backend.schemas.job import Job

        role_tokens = [
            w.lower()
            for r in prefs.target_roles
            for w in re.split(r"[\s/,&-]+", r)
            if len(w) >= 2 and w.lower() not in {"and", "the", "for", "intern", "internship", "job"}
        ]
        skill_tokens = [s.lower().strip() for s in prefs.skills if s.strip()]
        loc_tokens = [loc.lower().strip() for loc in prefs.preferred_locations if loc.strip()]
        req_emp = (prefs.employment_type or "Any").lower()

        scored: List[Tuple[float, RawJob]] = []
        seen_local: Set[str] = set()

        for job in candidates:
            if not job.title or not job.company:
                continue
            dkey = Job.generate_dedup_key(job.company, job.title, job.location, job.source_url)
            if dkey in seen_local:
                continue
            seen_local.add(dkey)

            title_l = job.title.lower()
            text_l = f"{job.title} {job.raw_text[:800]} {' '.join(job.skills)}".lower()
            score = 0.0

            if prefs.sector != ALL_SECTORS_LABEL:
                if job.sector == prefs.sector:
                    score += 28.0
                else:
                    score -= 12.0

            for role in prefs.target_roles:
                if role.lower().strip() in title_l:
                    score += 30.0
            for tok in role_tokens:
                if tok in title_l:
                    score += 10.0
                elif tok in text_l:
                    score += 3.0

            for sk in skill_tokens:
                if sk in text_l:
                    score += 6.0

            job_emp = (job.employment_type or "").lower()
            if req_emp != "any":
                if req_emp in job_emp or (req_emp == "internship" and "intern" in title_l):
                    score += 14.0
                elif job_emp and req_emp not in job_emp:
                    score -= 6.0

            job_loc_l = (job.location or "").lower()
            if prefs.remote_allowed and ("remote" in job_loc_l or (job.work_mode or "").lower() == "remote"):
                score += 6.0
            for loc in loc_tokens:
                if loc in job_loc_l:
                    score += 10.0

            is_seen_before = dkey in seen_dedup_keys
            if is_seen_before:
                score -= 40.0 if prefs.exclude_seen else 4.0
            else:
                score += 8.0

            if job.salary_min or job.stipend_min:
                score += 3.0
            if job.posted_at:
                score += 2.0

            scored.append((score, job))

        if prefs.sector != ALL_SECTORS_LABEL:
            sector_only = [(s, j) for s, j in scored if j.sector == prefs.sector or s >= 24.0]
            if len(sector_only) >= 4:
                scored = sector_only

        scored.sort(key=lambda x: x[0], reverse=True)

        selected: List[RawJob] = []
        portal_counts: Dict[str, int] = {}
        overflow: List[RawJob] = []

        for _, job in scored:
            pcount = portal_counts.get(job.portal_id, 0)
            if pcount < 4:
                selected.append(job)
                portal_counts[job.portal_id] = pcount + 1
                if len(selected) >= limit:
                    break
            else:
                overflow.append(job)

        if len(selected) < limit:
            for job in overflow:
                selected.append(job)
                if len(selected) >= limit:
                    break

        return selected
