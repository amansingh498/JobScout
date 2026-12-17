import re
from typing import Dict, List, Optional, Pattern

ALL_SECTORS_LABEL = "All Sectors"

SECTOR_DEFINITIONS: Dict[str, Dict[str, object]] = {
    "Software & IT": {
        "description": "Software engineering, backend, frontend, full-stack, DevOps, cloud, QA & cybersecurity",
        "keywords": [
            "software", "swe", "sde", "developer", "backend", "frontend", "full stack", "fullstack",
            "full-stack", "devops", "cloud", "sre", "platform engineer", "qa", "cybersecurity",
            "infosec", "mobile engineer", "android", "ios", "react", "python", "java", "golang",
            "typescript", "kubernetes", "rails",
        ],
        "remotive_slug": "software-dev",
        "jobicy_slug": "dev",
        "wwr_slug": "remote-programming-jobs",
    },
    "AI & Data Science": {
        "description": "Machine learning, AI engineering, LLMs, data science, data engineering & BI analytics",
        "keywords": [
            "ai", "artificial intelligence", "machine learning", "ml", "deep learning",
            "data scientist", "data science", "data analyst", "data engineer", "analytics",
            "llm", "llms", "nlp", "computer vision", "pytorch", "tensorflow", "mlops",
            "business intelligence", "etl", "rag",
        ],
        "remotive_slug": "data",
        "jobicy_slug": "data-science",
        "wwr_slug": "remote-programming-jobs",
    },
    "Product & Design": {
        "description": "Product management, UI/UX design, product design, UX research & brand design",
        "keywords": [
            "product manager", "product management", "apm", "ui", "ux", "ui/ux", "product design",
            "product designer", "figma", "graphic design", "visual design", "interaction design",
            "design system", "ux research",
        ],
        "remotive_slug": "design",
        "jobicy_slug": "design-multimedia",
        "wwr_slug": "remote-design-jobs",
    },
    "Finance & FinTech": {
        "description": "Financial analysis, accounting, investment banking, fintech, audit, risk & corporate finance",
        "keywords": [
            "finance", "financial", "accounting", "accountant", "fintech", "investment", "banking",
            "equity", "audit", "tax", "treasury", "quant", "risk analyst", "fp&a",
            "chartered accountant", "wealth", "credit", "payments", "payroll",
        ],
        "remotive_slug": "finance-legal",
        "jobicy_slug": "finance",
        "wwr_slug": "remote-finance-legal-jobs",
    },
    "Marketing & Growth": {
        "description": "Digital marketing, SEO, growth, content strategy, brand & performance marketing",
        "keywords": [
            "marketing", "growth", "seo", "sem", "content marketing", "social media", "brand",
            "copywriter", "digital marketing", "performance marketing", "demand gen", "campaign",
            "communications",
        ],
        "remotive_slug": "marketing",
        "jobicy_slug": "marketing",
        "wwr_slug": "remote-sales-and-marketing-jobs",
    },
    "Sales & Business Dev": {
        "description": "Account executives, SDR/BDR, enterprise sales, partnerships & customer success",
        "keywords": [
            "sales", "business development", "bdr", "sdr", "account executive", "account manager",
            "partnerships", "revenue", "customer success", "client partner", "inside sales",
            "solutions engineer", "sales engineer",
        ],
        "remotive_slug": "sales-business",
        "jobicy_slug": "business",
        "wwr_slug": "remote-sales-and-marketing-jobs",
    },
    "Operations & Supply Chain": {
        "description": "Operations, logistics, supply chain, procurement, strategy & program management",
        "keywords": [
            "operations", "supply chain", "logistics", "procurement", "inventory", "program manager",
            "project manager", "strategy", "chief of staff", "warehouse", "fulfillment",
        ],
        "remotive_slug": "all-others",
        "jobicy_slug": "admin",
        "wwr_slug": "remote-management-and-finance-jobs",
    },
    "Healthcare & Biotech": {
        "description": "Clinical research, biotech, healthcare operations, bioinformatics, pharma & medical",
        "keywords": [
            "healthcare", "medical", "clinical", "biotech", "pharma", "pharmaceutical", "nursing",
            "bioinformatics", "life sciences", "genomics", "hospital", "telehealth", "epidemiology",
            "patient", "physician", "clinician",
        ],
        "remotive_slug": "all-others",
        "jobicy_slug": "healthcare",
        "wwr_slug": "remote-jobs",
    },
    "HR & People": {
        "description": "Human resources, technical recruiting, talent acquisition, people ops & L&D",
        "keywords": [
            "human resources", "hr", "recruiter", "recruiting", "talent acquisition",
            "people operations", "people ops", "compensation & benefits", "learning & development",
            "hrbp", "people partner",
        ],
        "remotive_slug": "hr",
        "jobicy_slug": "hr",
        "wwr_slug": "remote-jobs",
    },
    "Legal & Compliance": {
        "description": "Corporate counsel, regulatory compliance, contract law, privacy & paralegal",
        "keywords": [
            "legal", "counsel", "attorney", "lawyer", "compliance", "paralegal", "regulatory",
            "privacy", "gdpr", "contracts", "intellectual property", "governance",
        ],
        "remotive_slug": "finance-legal",
        "jobicy_slug": "legal",
        "wwr_slug": "remote-finance-legal-jobs",
    },
    "Education & EdTech": {
        "description": "Teaching, curriculum design, instructional design, academic research & EdTech",
        "keywords": [
            "education", "edtech", "teacher", "instructor", "curriculum", "instructional design",
            "tutor", "professor", "lecturer", "learning experience", "training",
        ],
        "remotive_slug": "all-others",
        "jobicy_slug": "education",
        "wwr_slug": "remote-jobs",
    },
    "Core Engineering": {
        "description": "Mechanical, electrical, civil, embedded systems, robotics, CAD & manufacturing",
        "keywords": [
            "mechanical", "electrical", "civil", "structural", "embedded", "firmware", "hardware",
            "robotics", "cad", "solidworks", "autocad", "manufacturing", "automotive", "vlsi", "pcb",
            "aerospace", "semiconductor", "mechatronics",
        ],
        "remotive_slug": "all-others",
        "jobicy_slug": "engineering",
        "wwr_slug": "remote-jobs",
    },
}

_COMPILED_PATTERNS: Dict[str, List[Pattern[str]]] = {
    sector: [re.compile(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", re.IGNORECASE) for kw in meta["keywords"]]
    for sector, meta in SECTOR_DEFINITIONS.items()
}


def list_sectors() -> List[Dict[str, object]]:
    items = [
        {
            "name": ALL_SECTORS_LABEL,
            "description": "Discover roles across all industries and job portals",
            "keywords": [],
        }
    ]
    for name, meta in SECTOR_DEFINITIONS.items():
        items.append(
            {
                "name": name,
                "description": meta["description"],
                "keywords": list(meta["keywords"])[:6],
            }
        )
    return items


def classify_sector(
    title: str,
    description: str = "",
    category_hint: Optional[str] = None,
    requested_sector: Optional[str] = None,
) -> str:
    """Deterministically classify a job listing into a canonical industry sector using word boundaries."""
    title_s = title or ""
    hint_s = category_hint or ""
    desc_s = (description or "")[:900]

    best_sector = None
    best_score = 0

    for sector_name, patterns in _COMPILED_PATTERNS.items():
        score = 0
        for pat in patterns:
            if pat.search(title_s):
                score += 5
            if hint_s and pat.search(hint_s):
                score += 3
            if pat.search(desc_s):
                score += 1
        if score > best_score:
            best_score = score
            best_sector = sector_name

    if best_sector and best_score >= 2:
        return best_sector

    if requested_sector and requested_sector in SECTOR_DEFINITIONS:
        return requested_sector

    return "Software & IT"


def get_sector_metadata(sector: str) -> Optional[Dict[str, object]]:
    return SECTOR_DEFINITIONS.get(sector)
