import io
import re
from typing import List, Dict, Any

SKILL_DISPLAY_MAP = {
    "aws": "AWS",
    "gcp": "GCP",
    "sql": "SQL",
    "html": "HTML",
    "css": "CSS",
    "nlp": "NLP",
    "llm": "LLM",
    "ci/cd": "CI/CD",
    "react": "React",
    "next.js": "Next.js",
    "node.js": "Node.js",
    "vue": "Vue.js",
    "typescript": "TypeScript",
    "javascript": "JavaScript",
    "python": "Python",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "fastapi": "FastAPI",
    "postgresql": "PostgreSQL",
    "mongodb": "MongoDB",
    "tailwind css": "Tailwind CSS",
}

COMMON_TECH_SKILLS = [
    "python", "javascript", "typescript", "react", "next.js", "vue", "angular", "node.js",
    "express", "fastapi", "django", "flask", "spring boot", "java", "c++", "c#", ".net",
    "golang", "rust", "sql", "postgresql", "mysql", "mongodb", "redis", "elasticsearch",
    "docker", "kubernetes", "aws", "azure", "gcp", "terraform", "ci/cd", "git", "github",
    "html", "css", "tailwind css", "graphql", "rest api", "microservices", "kafka",
    "pytorch", "tensorflow", "scikit-learn", "deep learning", "machine learning", "nlp",
    "computer vision", "llm", "transformers", "langchain", "pandas", "numpy",
    "flutter", "react native", "swift", "kotlin", "android", "ios", "solidity", "web3"
]

def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extracts raw text from PDF bytes using pypdf."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(file_bytes))
        extracted_text = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                extracted_text.append(text)
        return "\n".join(extracted_text)
    except Exception as e:
        print(f"[ResumeService] PDF parsing error: {e}")
        # Fallback raw byte decode
        try:
            return file_bytes.decode('utf-8', errors='ignore')
        except Exception:
            return ""

def extract_skills_from_text(text: str) -> List[str]:
    """Deterministically extracts technical skills and tools from resume text."""
    lower_text = text.lower()
    found_skills = set()

    for skill in COMMON_TECH_SKILLS:
        # Match as word boundary or surrounded by punctuation/spaces
        escaped_skill = re.escape(skill)
        pattern = r'(?:\b|(?<=[^a-zA-Z0-9]))' + escaped_skill + r'(?:\b|(?=[^a-zA-Z0-9]))'
        if re.search(pattern, lower_text):
            found_skills.add(skill.title() if len(skill) > 3 and not skill.isupper() else skill.upper() if len(skill) <= 3 else skill)

    formatted = [SKILL_DISPLAY_MAP.get(s.lower(), s.title()) for s in sorted(found_skills)]
    return formatted

def suggest_roles_from_skills(skills: List[str]) -> List[str]:
    """Suggests relevant job titles based on extracted skills."""
    skills_lower = [s.lower() for s in skills]
    suggested = []

    if any(s in skills_lower for s in ["pytorch", "tensorflow", "deep learning", "machine learning", "nlp", "llm", "transformers"]):
        suggested.append("AI / Machine Learning Engineer")
        suggested.append("AI Research Intern")

    if any(s in skills_lower for s in ["react", "next.js", "vue", "javascript", "typescript", "html", "css"]):
        if any(s in skills_lower for s in ["node.js", "express", "fastapi", "django", "postgresql", "mongodb", "sql"]):
            suggested.append("Full Stack Developer")
            suggested.append("Software Engineering Intern")
        else:
            suggested.append("Frontend Developer")

    if any(s in skills_lower for s in ["docker", "kubernetes", "aws", "terraform", "ci/cd"]):
        suggested.append("DevOps & Cloud Engineer")

    if any(s in skills_lower for s in ["flutter", "react native", "swift", "kotlin", "android", "ios"]):
        suggested.append("Mobile App Developer")

    if not suggested:
        suggested.append("Software Engineer Intern")

    return list(dict.fromkeys(suggested))

def parse_resume_bytes(file_bytes: bytes, filename: str) -> Dict[str, Any]:
    """Parses resume file bytes and extracts text, skills, and suggested roles."""
    ext = filename.lower().split('.')[-1] if '.' in filename else ''

    if ext == 'pdf':
        text = extract_text_from_pdf(file_bytes)
    else:
        try:
            text = file_bytes.decode('utf-8', errors='ignore')
        except Exception:
            text = str(file_bytes)

    skills = extract_skills_from_text(text)
    suggested_roles = suggest_roles_from_skills(skills)

    return {
        "filename": filename,
        "resume_text": text[:10000],
        "skills": skills,
        "suggested_roles": suggested_roles,
        "word_count": len(text.split())
    }
