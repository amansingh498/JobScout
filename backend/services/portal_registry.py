from typing import List, Dict, Any
from sqlalchemy import select
from backend.database.database import async_session
from backend.database.models import JobPortalModel


PORTAL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "portal_id": "remotive",
        "name": "Remotive",
        "category": "public_api",
        "base_url": "https://remotive.com/api/remote-jobs",
        "description": "Global remote jobs across Software, AI/Data, Design, Marketing, Sales, Finance & HR.",
        "sectors_supported": [
            "Software & IT", "AI & Data Science", "Product & Design",
            "Marketing & Growth", "Sales & Business Dev", "Finance & FinTech",
            "HR & People", "Legal & Compliance", "Operations & Supply Chain",
        ],
        "enabled": True,
    },
    {
        "portal_id": "jobicy",
        "name": "Jobicy",
        "category": "public_api",
        "base_url": "https://jobicy.com/api/v2/remote-jobs",
        "description": "Multi-industry remote job portal with native sector filtering (Healthcare, Finance, Dev, Marketing, Legal).",
        "sectors_supported": [
            "Software & IT", "AI & Data Science", "Product & Design",
            "Finance & FinTech", "Marketing & Growth", "Sales & Business Dev",
            "Healthcare & Biotech", "HR & People", "Legal & Compliance",
            "Education & EdTech", "Core Engineering", "Operations & Supply Chain",
        ],
        "enabled": True,
    },
    {
        "portal_id": "arbeitnow",
        "name": "Arbeitnow",
        "category": "public_api",
        "base_url": "https://www.arbeitnow.com/api/job-board-api",
        "description": "International & European job board featuring tech, business, finance, marketing, and engineering listings.",
        "sectors_supported": [
            "Software & IT", "AI & Data Science", "Product & Design",
            "Finance & FinTech", "Marketing & Growth", "Sales & Business Dev",
            "Operations & Supply Chain", "HR & People", "Core Engineering",
        ],
        "enabled": True,
    },
    {
        "portal_id": "workingnomads",
        "name": "Working Nomads",
        "category": "public_api",
        "base_url": "https://www.workingnomads.com/api/exposed_jobs/",
        "description": "Curated multi-sector remote listings across Development, Finance, Marketing, Design, Sales & Legal.",
        "sectors_supported": [
            "Software & IT", "AI & Data Science", "Product & Design",
            "Finance & FinTech", "Marketing & Growth", "Sales & Business Dev",
            "Operations & Supply Chain", "Healthcare & Biotech", "HR & People",
            "Legal & Compliance", "Education & EdTech",
        ],
        "enabled": True,
    },
    {
        "portal_id": "remoteok",
        "name": "RemoteOK",
        "category": "public_api",
        "base_url": "https://remoteok.com/api",
        "description": "High-volume remote job feed with salary ranges and tag-level skill metadata.",
        "sectors_supported": [
            "Software & IT", "AI & Data Science", "Product & Design",
            "Marketing & Growth", "Sales & Business Dev", "Finance & FinTech",
        ],
        "enabled": True,
    },
    {
        "portal_id": "himalayas",
        "name": "Himalayas",
        "category": "public_api",
        "base_url": "https://himalayas.app/jobs/api",
        "description": "Structured remote listings with salary bands, timezone restrictions, and category tags.",
        "sectors_supported": [
            "Software & IT", "AI & Data Science", "Product & Design",
            "Marketing & Growth", "Sales & Business Dev", "Finance & FinTech",
            "Operations & Supply Chain", "HR & People",
        ],
        "enabled": True,
    },
    {
        "portal_id": "weworkremotely",
        "name": "We Work Remotely",
        "category": "rss_feed",
        "base_url": "https://weworkremotely.com/remote-jobs.rss",
        "description": "Sector-segmented RSS job feeds covering Programming, Design, Marketing, Sales & Finance.",
        "sectors_supported": [
            "Software & IT", "AI & Data Science", "Product & Design",
            "Marketing & Growth", "Sales & Business Dev", "Finance & FinTech",
            "Operations & Supply Chain",
        ],
        "enabled": True,
    },
    {
        "portal_id": "greenhouse",
        "name": "Greenhouse ATS",
        "category": "ats_board",
        "base_url": "https://boards-api.greenhouse.io/v1/boards",
        "description": "Direct official company ATS job boards across FinTech, AI, EdTech, Healthcare & SaaS.",
        "sectors_supported": [
            "Software & IT", "AI & Data Science", "Product & Design",
            "Finance & FinTech", "Marketing & Growth", "Sales & Business Dev",
            "Operations & Supply Chain", "Healthcare & Biotech", "Education & EdTech",
            "Legal & Compliance", "HR & People",
        ],
        "enabled": True,
    },
    {
        "portal_id": "ashby",
        "name": "Ashby ATS",
        "category": "ats_board",
        "base_url": "https://api.ashbyhq.com/posting-api/job-board",
        "description": "Direct official company ATS boards (OpenAI, Linear, Ramp, Notion, Cohere, etc.) across all sectors.",
        "sectors_supported": [
            "Software & IT", "AI & Data Science", "Product & Design",
            "Finance & FinTech", "Marketing & Growth", "Sales & Business Dev",
            "Operations & Supply Chain", "Legal & Compliance", "HR & People",
        ],
        "enabled": True,
    },
    {
        "portal_id": "lever",
        "name": "Lever ATS",
        "category": "ats_board",
        "base_url": "https://api.lever.co/v0/postings",
        "description": "Direct official company ATS postings (Palantir, Zoox, Ro, Wealthfront) across Tech, Healthcare & Finance.",
        "sectors_supported": [
            "Software & IT", "AI & Data Science", "Product & Design",
            "Finance & FinTech", "Healthcare & Biotech", "Core Engineering",
            "Operations & Supply Chain", "Sales & Business Dev", "Legal & Compliance",
        ],
        "enabled": True,
    },
    {
        "portal_id": "web_portals",
        "name": "LinkedIn / Naukri / Indeed / Internshala Search",
        "category": "web_search",
        "base_url": "https://www.linkedin.com/jobs",
        "description": "Targeted web search across LinkedIn, Naukri, Indeed, Internshala, Wellfound & Glassdoor (requires Tavily/SerpAPI key).",
        "sectors_supported": [
            "Software & IT", "AI & Data Science", "Product & Design",
            "Finance & FinTech", "Marketing & Growth", "Sales & Business Dev",
            "Operations & Supply Chain", "Healthcare & Biotech", "HR & People",
            "Legal & Compliance", "Education & EdTech", "Core Engineering",
        ],
        "enabled": True,
    },
]


async def ensure_portals_seeded() -> List[JobPortalModel]:
    """Ensure active job portals exist in the persistent job_portals table."""
    valid_ids = {p["portal_id"] for p in PORTAL_DEFINITIONS}
    async with async_session() as session:
        stmt = select(JobPortalModel)
        existing_rows = (await session.execute(stmt)).scalars().all()
        existing_map = {row.portal_id: row for row in existing_rows}

        # Remove retired portals (e.g. themuse 403)
        for pid, row in list(existing_map.items()):
            if pid not in valid_ids:
                await session.delete(row)

        for p in PORTAL_DEFINITIONS:
            if p["portal_id"] not in existing_map:
                session.add(
                    JobPortalModel(
                        portal_id=p["portal_id"],
                        name=p["name"],
                        category=p["category"],
                        base_url=p["base_url"],
                        description=p["description"],
                        sectors_supported=p["sectors_supported"],
                        enabled=p["enabled"],
                    )
                )
            else:
                row = existing_map[p["portal_id"]]
                row.name = p["name"]
                row.category = p["category"]
                row.base_url = p["base_url"]
                row.description = p["description"]
                row.sectors_supported = p["sectors_supported"]

        await session.commit()
        rows = (await session.execute(select(JobPortalModel))).scalars().all()
        return list(rows)
