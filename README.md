# JobScout 🎯

Autonomous Multi-Portal & Sector-Wise Job Research Agent that discovers live listings across **11 job portals & ATS boards**, persists all jobs, portals, research evidence, and search history in a **SQLite / PostgreSQL database**, parses candidate resumes for ATS skill alignment, and runs a **real-age Ghost Job Legitimacy Audit** before ranking opportunities.

---

## 🚀 Key Features

1. **🌐 11 Live Job Portals & ATS Connectors**:
   - Concurrently queries **10 direct public API / RSS / ATS portals** out-of-the-box with zero extra search keys:
     - **Remotive**, **Jobicy**, **Arbeitnow**, **Working Nomads**, **RemoteOK**, **Himalayas**, **We Work Remotely**
     - **Greenhouse ATS**, **Ashby ATS**, **Lever ATS** (direct company career boards)
   - Plus **Web Job Portals** (`LinkedIn`, `Naukri`, `Indeed`, `Internshala`, `Wellfound`, `Glassdoor`) via Tavily / SerpAPI when a search API key is configured.
   - Enable or disable individual portals persistently from the UI or API.

2. **🗂️ 12 Industry Sectors (Sector-Wise Job Discovery)**:
   - Filter and classify roles across **All Sectors**, **Software & IT**, **AI & Data Science**, **Product & Design**, **Finance & FinTech**, **Marketing & Growth**, **Sales & Business Dev**, **Operations & Supply Chain**, **Healthcare & Biotech**, **HR & People**, **Legal & Compliance**, **Education & EdTech**, and **Core Engineering**.

3. **💾 Persistent Database & Explorer (`/explorer`)**:
   - Stores discovered jobs (`jobs`), portal sync telemetry (`job_portals`), saved/applied tracker statuses (`saved_jobs`), 7-day web research evidence cache (`research_cache`), company interview intelligence (`company_intel`), and past search runs (`search_requests`).
   - Tracks `first_seen_at`, `last_seen_at`, and `seen_count` per job, with a **Prioritize Unseen Jobs Only** toggle to avoid seeing stale repeats across searches.

4. **📄 Candidate Resume Upload & ATS Skill-Match Engine**:
   - Accepts PDF, TXT, and MD resumes via `POST /api/resume/parse`, extracts technical skills & suggested target roles, saves locally across sessions, and highlights **Matched Skills** vs **Skill Gaps**.

5. **🕵️ Real-Signal Ghost Job Auditor**:
   - Computes a **0–100% Legitimacy Score** using verified ATS/portal domains, actual listing age (`posted_at` / `first_seen_at`), persistent repeat-appearance count, compensation disclosure, and job description specificity.

6. **🎙️ Candidate Action Center (Interview Blueprint & Pitch Kit)**:
   - Generates tailored round-by-round interview strategies, likely technical/domain questions (cached in `company_intel` via Gemini `gemini-2.5-flash` or sector-aware templates), a 48-hour prep checklist, and copyable recruiter cold emails & LinkedIn DMs.

7. **🔍 Cached Autonomous Web Evidence & 100-Point Scoring**:
   - Detects missing `stipend`, `salary`, `work_mode`, and `location`, verifies them from posting pages or web search with deterministic source-type confidence tiers (*Confirmed ≥ 0.95, High ≥ 0.75, Medium ≥ 0.45, Low < 0.45*), and ranks deterministically (Role 30, Skills 25, Comp 20, Location 15, Mode 10).

---

## 🔌 Core API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/search` | Dispatch a multi-portal, sector-aware background search |
| `GET` | `/api/search` | List persistent search history |
| `GET` | `/api/search/{search_id}` | Poll live 7-step progress and ranked results |
| `DELETE` | `/api/search/{search_id}` | Delete a search history record |
| `GET` | `/api/jobs` | Browse & filter persisted jobs (`sector`, `portal_id`, `work_mode`, `saved_only`, `q`) |
| `POST` / `DELETE` | `/api/jobs/{job_id}/save` | Bookmark or update application status (`saved`, `applied`, `interviewing`, `offer`, `rejected`) |
| `GET` | `/api/jobs/portals` | List all 11 portals with sync counts and status |
| `PATCH` | `/api/jobs/portals/{portal_id}` | Enable or disable a portal persistently |
| `GET` | `/api/jobs/sectors` | List all 12 sectors with live DB job counts |
| `GET` | `/api/alerts` | List generated job alerts & unread count |
| `GET` / `POST` / `PATCH` / `DELETE` | `/api/alerts/rules` | Manage automated Watchlist Rules & sync intervals |
| `POST` | `/api/alerts/sync` | Trigger an immediate background portal sync |
| `GET` | `/api/alerts/sync-status` | Inspect active sync state & sync execution logs |
| `POST` | `/api/resume/parse` | Upload & parse a candidate resume |
| `GET` | `/api/health` | Service health check |

---

## 💻 Local Development

### Prerequisites
- Python 3.11+
- Node.js 18+

### 1. Configure Environment
Copy `.env.example` to `.env` (or `backend/.env`):
```bash
cp .env.example .env
```
All 10 direct portals and SQLite persistence work **without any API keys**. Adding `GEMINI_API_KEY` enables AI extraction and custom interview blueprints; adding `TAVILY_API_KEY` or `SERPAPI_API_KEY` enables LinkedIn/Naukri/Indeed/Internshala web search.

### 2. Backend (FastAPI)
From the repository root:
```bash
python -m venv backend/venv
backend\venv\Scripts\activate      # Windows (or source backend/venv/bin/activate on Linux/Mac)
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000
```

### 3. Frontend (Next.js)
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open **[http://localhost:3000](http://localhost:3000)** (Search at `/search`, Persistent DB Explorer & Portals at `/explorer`).

---

## 🌐 Cloud Deployment (Render + Vercel)

### Backend on Render
1. Create a **Web Service** on [render.com](https://render.com) connected to `amansingh498/JobScout`.
2. Configure:
   - **Root Directory**: `backend`
   - **Runtime**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`
3. Add optional environment variables (`DATABASE_URL` for PostgreSQL, `GEMINI_API_KEY`, `TAVILY_API_KEY`, `SERPAPI_API_KEY`).

### Frontend on Vercel
1. Import the repository on [vercel.com](https://vercel.com) with **Root Directory** set to `frontend` and **Framework Preset** `Next.js`.
2. Add `NEXT_PUBLIC_API_URL` pointing to your Render backend URL + `/api` (e.g. `https://jobscout-backend.onrender.com/api`).
3. Deploy.
