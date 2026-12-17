import asyncio
import hashlib
import json
import os
from datetime import datetime
from typing import Dict, Any, Optional
from sqlalchemy import select
from google import genai
from google.genai import types

from backend.database.database import async_session
from backend.database.models import CompanyIntelModel
from backend.schemas.job import Job, InterviewBlueprint, InterviewRound, ApplicationPitch
from backend.schemas.preferences import UserPreferences


INTERVIEW_DATABASE: Dict[str, Dict[str, Any]] = {
    "google": {
        "rounds": [
            InterviewRound(round_name="Round 1: Online Assessment", focus="Algorithmic problem solving (Graphs, DP, Trees)", difficulty="Hard", tips="Focus on edge cases and optimal O(N) time complexity."),
            InterviewRound(round_name="Round 2: Data Structures & Live Coding", focus="Interactive coding, complexity analysis & clean architecture", difficulty="Hard", tips="Think out loud before coding; write clean production-style code."),
            InterviewRound(round_name="Round 3: Googliness & Leadership", focus="Collaboration, handling ambiguity & engineering ownership", difficulty="Medium", tips="Use the STAR method with concrete personal project examples."),
        ],
        "questions": [
            "Implement an LRU Cache with O(1) get and put operations.",
            "Given a stream of words, design an autocomplete trie system.",
            "Explain how you would handle race conditions in distributed indexing.",
        ],
        "focus": "Strong computer science fundamentals, scalability, and clean maintainable code.",
    },
    "microsoft": {
        "rounds": [
            InterviewRound(round_name="Round 1: Technical Screening", focus="Arrays, Strings, DP & debugging exercises", difficulty="Medium", tips="Test edge cases thoroughly (nulls, empty inputs, concurrency)."),
            InterviewRound(round_name="Round 2: System Architecture & LLD", focus="Object-oriented design, modularity & trade-off analysis", difficulty="Medium", tips="Clarify requirements and discuss scaling trade-offs first."),
            InterviewRound(round_name="Round 3: Hiring Manager & Fit", focus="Past projects, culture fit, resilience & learning velocity", difficulty="Easy", tips="Demonstrate growth mindset and customer empathy."),
        ],
        "questions": [
            "Design a thread-safe message queue in Python/C++.",
            "Find the lowest common ancestor in a Binary Tree with parent pointers.",
            "How do foundation models mitigate hallucinations in RAG pipelines?",
        ],
        "focus": "Product empathy, robust system architecture, and collaborative growth mindset.",
    },
    "razorpay": {
        "rounds": [
            InterviewRound(round_name="Round 1: Practical Domain Screening", focus="Fintech systems, frontend machine coding or SQL/risk modeling", difficulty="Medium", tips="Highlight reliability, idempotency, and clean edge-case handling."),
            InterviewRound(round_name="Round 2: Architecture & Problem Solving", focus="High-reliability payment flows, performance & data integrity", difficulty="Hard", tips="Discuss failure modes, retries, and latency budgets."),
            InterviewRound(round_name="Round 3: Engineering / Product Culture", focus="Merchant-first mentality & speed of execution", difficulty="Easy", tips="Show enthusiasm for payment infrastructure and ownership."),
        ],
        "questions": [
            "How do you ensure idempotency in high-throughput payment APIs?",
            "Design a reconciliation pipeline for millions of daily merchant transactions.",
            "How would you optimize Core Web Vitals on a checkout experience?",
        ],
        "focus": "Reliability, merchant-centric execution, and end-to-end ownership.",
    },
}


SECTOR_BLUEPRINT_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "AI & Data Science": {
        "rounds": [
            ("Round 1: Data & ML Fundamentals", "Python/SQL coding, probability, statistics & model evaluation metrics", "Medium", "Review precision/recall trade-offs, cross-validation, and SQL window functions."),
            ("Round 2: Applied ML / LLM Case Study", "End-to-end ML pipeline, feature engineering, RAG or model debugging", "Hard", "Discuss data leakage, evaluation harnesses, latency, and cost trade-offs."),
            ("Round 3: Research & Impact Fit", "Deep dive into past experiments, error analysis & team collaboration", "Medium", "Bring concrete metrics showing how your model improved a real outcome."),
        ],
        "questions": [
            "How do you evaluate and mitigate hallucination or drift in production models?",
            "Walk through how you handled class imbalance or noisy labels in a real dataset.",
            "Design an end-to-end data & inference pipeline with clear monitoring SLAs.",
        ],
        "focus": "Scientific rigor, reproducible experimentation, and production ML pragmatism.",
    },
    "Finance & FinTech": {
        "rounds": [
            ("Round 1: Quantitative & Domain Assessment", "Financial modeling, SQL/Excel analysis, accounting or risk fundamentals", "Medium", "Double-check unit economics, cash-flow logic, and sensitivity assumptions."),
            ("Round 2: Business Case & Risk Deep Dive", "Unit economics, fraud/credit risk scenarios, reconciliation & KPI design", "Hard", "Structure your assumptions clearly before running numbers."),
            ("Round 3: Stakeholder & Executive Fit", "Communication with leadership, regulatory awareness & ownership", "Easy", "Highlight measurable financial accuracy or cost savings you drove."),
        ],
        "questions": [
            "Walk through how you would investigate a sudden spike in payment chargebacks or variance.",
            "What key metrics define unit economics health for this business model?",
            "How do you balance growth speed against financial risk and compliance controls?",
        ],
        "focus": "Analytical precision, commercial judgment, and regulatory rigor.",
    },
    "Healthcare & Biotech": {
        "rounds": [
            ("Round 1: Domain & Technical Screening", "Clinical data workflows, bioinformatics / healthcare compliance (HIPAA)", "Medium", "Emphasize data privacy, auditability, and patient safety standards."),
            ("Round 2: Applied Case & Systems Review", "Designing reliable clinical/biotech pipelines or operational workflows", "Medium", "Discuss validation checks, edge cases, and cross-functional review."),
            ("Round 3: Cross-Functional Team Fit", "Collaborating with clinicians, scientists & regulatory stakeholders", "Easy", "Show empathy for patient outcomes and scientific accuracy."),
        ],
        "questions": [
            "How do you ensure strict data integrity and privacy (HIPAA/GDPR) in clinical datasets?",
            "Describe a complex biological or clinical workflow problem you helped streamline.",
            "How do you communicate technical findings clearly to non-technical medical partners?",
        ],
        "focus": "Patient-centric rigor, compliance awareness, and interdisciplinary collaboration.",
    },
    "Product & Design": {
        "rounds": [
            ("Round 1: Portfolio / Product Critique", "Walkthrough of 1–2 case studies focusing on user problem & trade-offs", "Medium", "Lead with the user pain point, constraints, and measurable impact."),
            ("Round 2: Live Design / Product Exercise", "System thinking, user flows, wireframing or prioritization exercise", "Medium", "Ask clarifying questions about persona, success metrics, and constraints."),
            ("Round 3: Cross-Functional Collaboration", "Working with engineering, research & stakeholders during ambiguity", "Easy", "Share how you resolved conflicting feedback using user evidence."),
        ],
        "questions": [
            "Critique a product you use daily—what would you improve first and how would you measure it?",
            "How do you balance accessibility, design system consistency, and shipping speed?",
            "Tell us about a design decision you changed after usability testing.",
        ],
        "focus": "User empathy, crisp product thinking, and measurable design outcomes.",
    },
    "Marketing & Growth": {
        "rounds": [
            ("Round 1: Channel & Funnel Assessment", "Acquisition funnels, SEO/SEM, attribution & campaign ROI analysis", "Medium", "Bring concrete CAC, LTV, conversion, and retention numbers from past work."),
            ("Round 2: Growth Experiment Case", "Designing a 30-day growth experiment with clear hypotheses & KPIs", "Medium", "Outline channel selection, messaging tests, and statistical guardrails."),
            ("Round 3: Brand & Cross-Team Fit", "Collaboration with product, sales & creative teams", "Easy", "Show customer insight and creative scrappiness."),
        ],
        "questions": [
            "How would you diagnose and fix a drop in trial-to-paid conversion?",
            "Which channel would you test first with a constrained budget, and why?",
            "How do you measure incremental lift vs vanity metrics across campaigns?",
        ],
        "focus": "Experiment velocity, data-backed attribution, and sharp customer messaging.",
    },
    "Sales & Business Dev": {
        "rounds": [
            ("Round 1: Recruiter & Discovery Screen", "Communication clarity, quota/pipeline mindset & territory research", "Easy", "Research the company's ICP and key value props beforehand."),
            ("Round 2: Mock Discovery / Pitch Roleplay", "Uncovering buyer pain, handling objections & framing ROI", "Medium", "Listen 60% of the time; ask open-ended qualification questions (MEDDPICC)."),
            ("Round 3: Sales Leadership Fit", "Coachability, resilience & closing discipline", "Medium", "Bring specific examples of turning around stalled deals."),
        ],
        "questions": [
            "How do you qualify a prospect quickly without sounding scripted?",
            "How would you handle the objection: 'We don't have budget until next quarter'?",
            "Walk through a complex multi-stakeholder deal or partnership you closed.",
        ],
        "focus": "Consultative discovery, coachability, and predictable pipeline execution.",
    },
}


class ActionCenterService:
    _gemini_client = None

    @classmethod
    def _get_client(cls):
        if cls._gemini_client is None:
            key = os.getenv("GEMINI_API_KEY", "").strip()
            if key and "your_" not in key:
                try:
                    cls._gemini_client = genai.Client(api_key=key)
                except Exception:
                    cls._gemini_client = None
        return cls._gemini_client

    @staticmethod
    def _intel_cache_key(company: str, sector: str, role: str) -> str:
        role_bucket = " ".join(role.lower().split()[:3])
        raw = f"{company.strip().lower()}|{sector.strip().lower()}|{role_bucket}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest()

    @classmethod
    async def generate_intelligence(cls, job: Job, prefs: UserPreferences):
        company_key = (job.company or "").lower().strip()
        blueprint: Optional[InterviewBlueprint] = None

        # 1. Check persisted company_intel cache first
        cache_key = cls._intel_cache_key(job.company, job.sector, job.title)
        try:
            async with async_session() as session:
                stmt = select(CompanyIntelModel).where(CompanyIntelModel.cache_key == cache_key)
                cached_row = (await session.execute(stmt)).scalars().first()
                if cached_row and cached_row.interview_blueprint:
                    blueprint = InterviewBlueprint(**cached_row.interview_blueprint)
        except Exception:
            pass

        # 2. Check curated repository if exact known company
        if blueprint is None:
            for k, v in INTERVIEW_DATABASE.items():
                if k in company_key:
                    blueprint = InterviewBlueprint(
                        rounds=v["rounds"],
                        top_technical_questions=v["questions"],
                        hiring_manager_focus=v["focus"],
                    )
                    break

        # 3. Use Gemini to synthesize role + company + JD specific blueprint dynamically
        client = cls._get_client()
        if blueprint is None and client and len(job.description or "") > 20:
            try:
                prompt = f"""Generate a realistic, specific interview preparation blueprint for this role.
Company: {job.company}
Role: {job.title}
Sector: {job.sector}
Skills: {', '.join(job.skills[:8])}
JD Excerpt: {(job.description or '')[:500]}

Return valid JSON only:
{{
  "hiring_manager_focus": "1 concise sentence specific to this company/role/sector",
  "rounds": [
    {{"round_name": "Round 1: ...", "focus": "...", "difficulty": "Easy|Medium|Hard", "tips": "..."}},
    {{"round_name": "Round 2: ...", "focus": "...", "difficulty": "Easy|Medium|Hard", "tips": "..."}},
    {{"round_name": "Round 3: ...", "focus": "...", "difficulty": "Easy|Medium|Hard", "tips": "..."}}
  ],
  "top_technical_questions": ["question 1", "question 2", "question 3"]
}}"""
                resp = await asyncio.to_thread(
                    client.models.generate_content,
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(response_mime_type="application/json"),
                )
                data = json.loads(resp.text)
                rounds = [InterviewRound(**r) for r in (data.get("rounds") or [])[:3]]
                questions = [str(q) for q in (data.get("top_technical_questions") or [])[:3]]
                focus = str(data.get("hiring_manager_focus") or "")
                if rounds and questions:
                    blueprint = InterviewBlueprint(
                        rounds=rounds,
                        top_technical_questions=questions,
                        hiring_manager_focus=focus,
                    )
                    try:
                        async with async_session() as session:
                            session.add(
                                CompanyIntelModel(
                                    cache_key=cache_key,
                                    company=job.company[:128],
                                    sector=job.sector[:64],
                                    interview_blueprint=blueprint.model_dump(),
                                    created_at=datetime.utcnow(),
                                )
                            )
                            await session.commit()
                    except Exception:
                        pass
            except Exception as exc:
                print(f"[ActionCenterService] Gemini blueprint fallback for {job.company}: {exc}")

        # 4. Sector-aware deterministic fallback
        if blueprint is None:
            tmpl = SECTOR_BLUEPRINT_TEMPLATES.get(job.sector)
            if tmpl:
                blueprint = InterviewBlueprint(
                    rounds=[
                        InterviewRound(round_name=r[0], focus=r[1], difficulty=r[2], tips=r[3])
                        for r in tmpl["rounds"]
                    ],
                    top_technical_questions=tmpl["questions"],
                    hiring_manager_focus=tmpl["focus"],
                )
            else:
                skills_str = ", ".join(job.skills[:3]) or job.sector
                blueprint = InterviewBlueprint(
                    rounds=[
                        InterviewRound(round_name="Round 1: Role & Domain Screening", focus=f"Core competencies for {job.title} ({job.sector})", difficulty="Medium", tips="Review fundamentals and prepare crisp examples of measurable outcomes."),
                        InterviewRound(round_name="Round 2: Practical Deep Dive", focus=f"Hands-on problem solving & architecture with {skills_str}", difficulty="Medium", tips="Explain trade-offs, assumptions, and verification steps out loud."),
                        InterviewRound(round_name="Round 3: Hiring Manager & Culture Fit", focus="Ownership, cross-functional communication & execution velocity", difficulty="Easy", tips="Prepare 2 STAR stories demonstrating problem ownership."),
                    ],
                    top_technical_questions=[
                        f"Walk through the most impactful project you delivered involving {job.skills[0] if job.skills else job.sector}.",
                        f"How would you handle a high-priority bottleneck in a {job.title} workflow?",
                        "How do you prioritize quality vs speed when shipping under tight deadlines?",
                    ],
                    hiring_manager_focus=f"Strong ownership, sector fluency in {job.sector}, and practical depth with {skills_str}.",
                )

        job.interview_blueprint = blueprint

        # 5. Tailored Application Pitch Kit
        cand_skills = job.matched_skills or prefs.resume_skills or prefs.skills or job.skills[:3]
        top_skills = ", ".join(cand_skills[:3]) if cand_skills else job.sector
        skill_gap_hint = job.missing_skills_gap[0] if job.missing_skills_gap else (job.skills[0] if job.skills else job.sector)

        cold_email = (
            f"Subject: {job.title} Application | {top_skills}\n\n"
            f"Hi {job.company} Hiring Team,\n\n"
            f"I saw the {job.title} opening ({job.portal_name}) and wanted to reach out directly. "
            f"With hands-on experience in {top_skills} within {job.sector}, I have delivered measurable projects aligned with your team's stack.\n\n"
            f"I would welcome the chance to discuss how I can contribute to {job.company}'s upcoming priorities.\n"
            f"Resume & Portfolio: [Portfolio / LinkedIn Link]\n\n"
            f"Best regards,\n[Your Name]"
        )

        linkedin_dm = (
            f"Hi! I came across the {job.title} role at {job.company}. "
            f"My background in {top_skills} aligns closely with what your {job.sector} team is building—would love to connect!"
        )

        elevator_pitch = (
            f"I specialize in {top_skills} within {job.sector}, focusing on reliable, high-impact execution. "
            f"I'm excited about {job.company}'s {job.title} role in {job.location or 'your team'}."
        )

        job.application_pitch = ApplicationPitch(
            cold_email=cold_email,
            linkedin_dm=linkedin_dm,
            elevator_pitch_30s=elevator_pitch,
            skills_to_highlight=cand_skills[:5],
            quick_prep_plan=[
                f"Review core concepts & edge cases in {skill_gap_hint}",
                f"Prepare 2 {job.sector} case stories tailored to {job.company}",
                "Run through the 3 likely interview questions in the Blueprint tab",
            ],
        )
