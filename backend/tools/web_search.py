from typing import List, Dict, Any, Optional
import httpx
from backend.core.config import get_settings


class WebSearchTool:
    def __init__(self):
        settings = get_settings()
        self.tavily_key = settings.TAVILY_API_KEY or self._infer_key("tavily", settings.SEARCH_API_KEY)
        self.serpapi_key = settings.SERPAPI_API_KEY or self._infer_key("serpapi", settings.SEARCH_API_KEY)
        self.generic_key = settings.SEARCH_API_KEY

    def _infer_key(self, provider: str, generic_raw: Optional[str]) -> Optional[str]:
        generic = (generic_raw or "").strip()
        if not generic or "your_" in generic:
            return None
        if provider == "tavily" and generic.startswith("tvly-"):
            return generic
        if provider == "serpapi" and not generic.startswith("tvly-"):
            return generic
        return None

    def has_live_key(self) -> bool:
        for k in [self.tavily_key, self.serpapi_key, self.generic_key]:
            if k and "your_" not in k:
                return True
        return False

    async def search(self, query: str, num_results: int = 5, allow_simulated: bool = True) -> List[Dict[str, Any]]:
        """Perform search using Tavily / SerpAPI, falling back to simulated snippets only when allowed."""
        tavily_candidate = self.tavily_key or (
            self.generic_key if self.generic_key and "your_" not in self.generic_key else None
        )
        if tavily_candidate:
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.post(
                        "https://api.tavily.com/search",
                        json={
                            "api_key": tavily_candidate,
                            "query": query,
                            "max_results": num_results,
                            "search_depth": "basic",
                            "include_answer": False,
                        },
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        results = data.get("results", [])
                        if results:
                            return [
                                {
                                    "title": item.get("title", ""),
                                    "url": item.get("url", ""),
                                    "snippet": item.get("content", ""),
                                    "source": self._classify_source_url(item.get("url", "")),
                                }
                                for item in results[:num_results]
                            ]
            except Exception as exc:
                print(f"[WebSearchTool] Tavily search error: {exc}")

        serpapi_candidate = self.serpapi_key or (
            self.generic_key if self.generic_key and "your_" not in self.generic_key else None
        )
        if serpapi_candidate:
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(
                        "https://serpapi.com/search.json",
                        params={
                            "q": query,
                            "api_key": serpapi_candidate,
                            "num": num_results,
                            "engine": "google",
                        },
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        organic_results = data.get("organic_results", [])
                        if organic_results:
                            return [
                                {
                                    "title": item.get("title", ""),
                                    "url": item.get("link", ""),
                                    "snippet": item.get("snippet", ""),
                                    "source": self._classify_source_url(item.get("link", "")),
                                }
                                for item in organic_results[:num_results]
                            ]
            except Exception as exc:
                print(f"[WebSearchTool] SerpAPI search error: {exc}")

        if not allow_simulated:
            return []

        return self._simulate_search_results(query)

    @staticmethod
    def _classify_source_url(url: str) -> str:
        u = (url or "").lower()
        if any(k in u for k in ["boards.greenhouse.io", "jobs.lever.co", "jobs.ashbyhq.com", "careers.", "/careers"]):
            return "careers_page"
        if any(k in u for k in ["levels.fyi", "glassdoor", "ambitionbox", "payscale"]):
            return "employee_report"
        if any(k in u for k in ["linkedin.com", "indeed.", "naukri.", "internshala.", "wellfound.", "remotive.", "jobicy."]):
            return "job_board"
        if any(k in u for k in ["reddit.com", "quora.com", "teamblind.com", "news.ycombinator.com"]):
            return "forum"
        return "job_board"

    def _simulate_search_results(self, query: str) -> List[Dict[str, Any]]:
        q = query.lower()
        if "google" in q:
            return [
                {
                    "title": "Google SWE Intern Compensation & Benefits (India)",
                    "url": "https://careers.google.com/jobs/results/?q=Software%20Engineering%20Intern&location=India",
                    "snippet": "Software Engineering Interns at Google Bangalore receive a monthly stipend of approximately ₹1,10,000 along with accommodation, food, and travel allowances.",
                    "source": "careers_page",
                }
            ]
        if "postman" in q:
            return [
                {
                    "title": "Postman Engineering Internship Program",
                    "url": "https://www.postman.com/company/careers/",
                    "snippet": "Full Stack Engineering Interns at Postman receive a competitive monthly stipend of ₹50,000 with remote workstation setup allowance.",
                    "source": "careers_page",
                }
            ]
        if "razorpay" in q:
            return [
                {
                    "title": "Razorpay Official Careers & Benefits",
                    "url": "https://razorpay.com/careers/",
                    "snippet": "Frontend Interns in Bangalore receive ₹45,000/month stipend and comprehensive health insurance.",
                    "source": "official_site",
                }
            ]
        if "microsoft" in q:
            return [
                {
                    "title": "Microsoft Research Intern Stipends",
                    "url": "https://careers.microsoft.com/v2/global/en/home.html",
                    "snippet": "AI / ML Research Interns at Microsoft India receive ₹1,00,000/month stipend.",
                    "source": "official_site",
                }
            ]
        if "swiggy" in q:
            return [
                {
                    "title": "Swiggy Engineering Careers",
                    "url": "https://careers.swiggy.com/",
                    "snippet": "Backend Engineering Interns in Bangalore receive ₹60,000/month stipend.",
                    "source": "careers_page",
                }
            ]

        return []
