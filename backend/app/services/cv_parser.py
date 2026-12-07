"""CV PDF text extraction and fact-sheet parsing (Ollama with rule-based fallback)."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import pymupdf  # PyMuPDF

from app.services.llm import generate_json

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "extract_facts.txt"

_KNOWN_SKILLS = [
    "Python", "TypeScript", "JavaScript", "React", "Next.js", "FastAPI", "Django",
    "Flask", "Node.js", "Go", "Rust", "Java", "C++", "SQL", "PostgreSQL", "MySQL",
    "MongoDB", "Redis", "Kafka", "Docker", "Kubernetes", "AWS", "GCP", "PyTorch",
    "TensorFlow", "Scikit-learn", "LLM agents", "LLM", "RAG", "NLP", "OCR",
    "Computer Vision", "Speech AI", "Whisper", "Distributed Systems", "eBPF",
    "Security", "CI/CD", "Fintech", "UPI", "ONDC", "SaaS", "Product", "IoT",
    "ROS2", "Embedded", "Geospatial", "Time-Series ML", "Tailwind", "GraphQL",
    "LangGraph", "LangChain", "Supabase", "pgvector", "Alembic",
]

_KNOWN_SECTORS = [
    "AI/ML", "Fintech", "SaaS", "DevTools", "Healthtech", "Climate",
    "EdTech", "Logistics", "Cybersecurity", "Agritech", "Robotics", "Retail SaaS",
]

_CITY_ALIASES = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "mumbai": "Mumbai",
    "delhi ncr": "Delhi NCR",
    "new delhi": "Delhi NCR",
    "delhi": "Delhi NCR",
    "gurgaon": "Delhi NCR",
    "gurugram": "Delhi NCR",
    "noida": "Delhi NCR",
    "hyderabad": "Hyderabad",
    "pune": "Pune",
    "chennai": "Chennai",
    "kolkata": "Kolkata",
    "ahmedabad": "Ahmedabad",
}

_COLLEGE_PATTERNS = [
    r"\bIIT\s+[A-Za-z]+\b",
    r"\bNIT\s+[A-Za-z]+\b",
    r"\bIIIT\s+[A-Za-z]+\b",
    r"\bIIM\s+[A-Za-z]+\b",
    r"\bBITS\s+Pilani(?:\s+[A-Za-z]+)?\b",
    r"\bCollege\s+of\s+Engineering\s+[A-Za-z]+\b",
    r"\b[A-Za-z]+\s+Institute\s+of\s+Technology\b",
    r"\bJadavpur\s+University\b",
    r"\bDelhi\s+Technological\s+University\b",
    r"\bDTU\b",
    r"\bNSUT\b",
    r"\bVIT\b",
    r"\bSRM\b",
]

_KNOWN_COMPANIES = [
    "Flipkart", "Razorpay", "Swiggy", "Zomato", "Postman", "Freshworks",
    "BrowserStack", "CRED", "Paytm", "Juspay", "Ather Energy", "Udaan",
    "Delhivery", "Chargebee", "Zoho", "Practo", "1mg", "Ola Electric",
    "Sarvam AI", "AI4Bharat", "Yellow.ai", "Signzy", "PayU", "GreyOrange",
    "Google", "Microsoft", "Amazon", "Atlassian", "Stripe", "Cisco",
]


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    """Extract plain text from PDF bytes using PyMuPDF."""
    if not pdf_bytes:
        return ""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        pages = [page.get_text("text") for page in doc]
    finally:
        doc.close()
    return "\n".join(pages).strip()


_NON_SKILL_TOOLS = {"github", "git", "vs code", "vscode", "visual studio code"}


def clean_skills_list(value: Any) -> list[str]:
    """Strip section headings and filter out non-skill tools (GitHub, Git, VS Code)."""
    if isinstance(value, list):
        raw_items = [str(v) for v in value]
    elif isinstance(value, str):
        raw_items = [value]
    else:
        raw_items = []

    tokens: list[str] = []
    for item in raw_items:
        for line in item.splitlines():
            cleaned_line = line.lstrip("-•* ").strip()
            if not cleaned_line:
                continue
            # Strip leading category/section prefix like "GenAI & Agentic Systems: LangGraph, RAG"
            if ":" in cleaned_line:
                _, after_colon = cleaned_line.split(":", 1)
                cleaned_line = after_colon.strip()
                if not cleaned_line:
                    continue
            for part in re.split(r"[,;|]", cleaned_line):
                skill = part.strip(" .-•*")
                if skill and not skill.endswith(":"):
                    tokens.append(skill)

    seen: set[str] = set()
    out: list[str] = []
    for tok in tokens:
        key = tok.lower()
        if key in _NON_SKILL_TOOLS:
            continue
        if key not in seen:
            seen.add(key)
            out.append(tok)
    return out


def _normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        items = [str(v).strip() for v in value if str(v).strip()]
    elif isinstance(value, str):
        items = [v.strip() for v in value.split(",") if v.strip()]
    else:
        items = []
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _normalize_links(raw_links: Any) -> dict[str, str]:
    if not isinstance(raw_links, dict):
        raw_links = {}
    return {
        "portfolio": str(raw_links.get("portfolio") or "").strip(),
        "github": str(raw_links.get("github") or "").strip(),
        "linkedin": str(raw_links.get("linkedin") or "").strip(),
        "resume": str(raw_links.get("resume") or "").strip(),
    }


def _extract_links_from_text(cv_text: str) -> dict[str, str]:
    urls = re.findall(r"https?://[^\s)>\]\"']+", cv_text or "")
    links = {"portfolio": "", "github": "", "linkedin": "", "resume": ""}
    for url in urls:
        clean = url.rstrip(".,;")
        low = clean.lower()
        if "github.com" in low and not links["github"]:
            links["github"] = clean
        elif "linkedin.com" in low and not links["linkedin"]:
            links["linkedin"] = clean
        elif "drive.google.com" in low and not links["resume"]:
            links["resume"] = clean
        elif not links["portfolio"]:
            links["portfolio"] = clean
    return links


def normalize_fact_sheet(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a fact sheet dict into consistent schema."""
    links = _normalize_links(raw.get("links"))
    resume_url = str(raw.get("resume_url") or links.get("resume") or "").strip()
    github_url = str(raw.get("github_url") or links.get("github") or "").strip()
    portfolio_url = str(raw.get("portfolio_url") or links.get("portfolio") or "").strip()
    linkedin_url = str(raw.get("linkedin_url") or links.get("linkedin") or "").strip()
    merged_links = {
        "resume": resume_url,
        "github": github_url,
        "portfolio": portfolio_url,
        "linkedin": linkedin_url,
    }
    return {
        "name": str(raw.get("name") or "").strip(),
        "college": str(raw.get("college") or "").strip(),
        "degree": str(raw.get("degree") or "").strip(),
        "role": str(raw.get("role") or "").strip(),
        "city": str(raw.get("city") or "").strip(),
        "skills": clean_skills_list(raw.get("skills")),
        "past_companies": _normalize_list(raw.get("past_companies")),
        "projects": _normalize_list(raw.get("projects"))[:4],
        "interests": _normalize_list(raw.get("interests")),
        "summary": str(raw.get("summary") or "").strip(),
        "links": merged_links,
        "resume_url": resume_url,
        "github_url": github_url,
        "portfolio_url": portfolio_url,
        "linkedin_url": linkedin_url,
        "inferred_fields": _normalize_list(raw.get("inferred_fields")),
    }


def _extract_explicit_interests(lines: list[str]) -> list[str]:
    """Extract interests only when explicitly stated in an Interests/Domains line or section."""
    explicit: list[str] = []
    in_interests_section = False
    for ln in lines:
        low = ln.lower().rstrip(":")
        if low in {"interests", "areas of interest", "domains", "domain interests", "startup interests"}:
            in_interests_section = True
            continue
        if ":" in ln:
            prefix, rest = ln.split(":", 1)
            if prefix.strip().lower() in {"interests", "areas of interest", "domains", "domain interests"}:
                for item in re.split(r"[,;|]", rest):
                    val = item.strip(" .-•*")
                    if val:
                        explicit.append(val)
                continue
        if in_interests_section:
            if low in {"experience", "education", "skills", "projects", "achievements", "certifications"}:
                break
            for item in re.split(r"[,;|]", ln.lstrip("-•* ")):
                val = item.strip(" .-•*")
                if val:
                    explicit.append(val)

    # Also match explicitly written sector names only if the line mentions "interest" or "looking for"
    for ln in lines:
        low_ln = ln.lower()
        if "interest" in low_ln or "looking for" in low_ln or "passionate about" in low_ln:
            for sector in _KNOWN_SECTORS:
                if sector.lower() in low_ln:
                    explicit.append(sector)

    return _normalize_list(explicit)


_ROLE_PATTERN = re.compile(
    r"\b(Founding\s+Engineer|Software\s+Engineering\s+Intern|Software\s+Engineer|Full[\s\-]?Stack\s+(?:Engineer|Developer)|Backend\s+(?:Engineer|Developer)|Frontend\s+(?:Engineer|Developer)|ML\s+Engineer|AI\s+Engineer|Data\s+Scientist|SDE(?:\s*Intern)?)\b",
    re.IGNORECASE,
)


def _clean_project_line(raw: str) -> str:
    cleaned = re.sub(r"[•*|]+", " ", raw).strip(" .:-")
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    if len(cleaned) > 120:
        cleaned = cleaned[:117].rsplit(" ", 1)[0].rstrip(",;:")
    return cleaned


def _build_clean_summary(
    degree: str,
    college: str,
    role: str,
    companies: list[str],
    skills: list[str],
    projects: list[str],
) -> str:
    """Build a natural, grammatically clean 2-sentence bio from extracted facts."""
    s1_parts: list[str] = []
    if degree and college:
        s1_parts.append(f"{degree} student at {college}")
    elif college:
        s1_parts.append(f"Developer from {college}")
    elif degree:
        s1_parts.append(f"{degree} graduate")

    if role and companies:
        s1_parts.append(f"currently working as {role} at {companies[0]}")
    elif role:
        s1_parts.append(f"with experience as {role}")
    elif companies:
        s1_parts.append(f"with experience at {', '.join(companies[:2])}")

    sentence_1 = (", ".join(s1_parts) + ".") if s1_parts else ""

    s2_parts: list[str] = []
    if skills:
        s2_parts.append(f"Focused on {', '.join(skills[:4])}")
    if projects:
        proj = _clean_project_line(projects[0])
        if proj:
            if s2_parts:
                s2_parts.append(f"with hands-on work building {proj}")
            else:
                s2_parts.append(f"Built {proj}")
    sentence_2 = (", ".join(s2_parts) + ".") if s2_parts else ""

    combined = " ".join(p for p in (sentence_1, sentence_2) if p).strip()
    return re.sub(r"\.\.+", ".", combined)


def _rule_based_extract(cv_text: str) -> dict[str, Any]:
    """Deterministic fallback CV fact extractor when Ollama is unavailable."""
    lines = [ln.strip() for ln in cv_text.splitlines() if ln.strip()]
    inferred_fields: list[str] = []

    name = ""
    for ln in lines[:5]:
        if "@" in ln or re.search(r"\d{7,}", ln):
            continue
        if ln.lower() in {"resume", "curriculum vitae", "cv"}:
            continue
        if len(ln.split()) <= 5:
            name = ln
            break
    if not name:
        name = "Candidate"
        inferred_fields.append("name")

    college = ""
    for pat in _COLLEGE_PATTERNS:
        m = re.search(pat, cv_text, flags=re.IGNORECASE)
        if m:
            college = m.group(0).strip()
            break

    degree = ""
    deg_match = re.search(
        r"\b(B\.?Tech|M\.?Tech|B\.E\.?|B\.?Sc|M\.?Sc|MBA|Ph\.?D|Bachelor\s+of\s+(?:Engineering|Technology|Science))[^\n,;|]{0,50}",
        cv_text,
        flags=re.IGNORECASE,
    )
    if deg_match:
        degree = deg_match.group(0).strip()

    city = ""
    lower_text = cv_text.lower()
    for alias, canonical in _CITY_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", lower_text):
            city = canonical
            break

    # Extract skills from explicit Skills lines first, then known skill keywords
    skill_candidates: list[str] = []
    in_skills = False
    for ln in lines:
        low = ln.lower().rstrip(":")
        if low in {"skills", "technical skills", "core skills", "tech stack"}:
            in_skills = True
            continue
        if ":" in ln:
            prefix, rest = ln.split(":", 1)
            if any(k in prefix.lower() for k in ("skill", "stack", "genai", "backend", "frontend", "ml", "tools", "languages", "frameworks")):
                skill_candidates.append(rest)
                continue
        if in_skills:
            if low in {"experience", "education", "projects", "achievements", "certifications", "interests"}:
                in_skills = False
            else:
                skill_candidates.append(ln)

    for skill in _KNOWN_SKILLS:
        if re.search(rf"(?<![a-z0-9]){re.escape(skill.lower())}(?![a-z0-9])", lower_text):
            skill_candidates.append(skill)

    skills = clean_skills_list(skill_candidates)

    companies: list[str] = []
    for comp in _KNOWN_COMPANIES:
        if re.search(rf"\b{re.escape(comp.lower())}\b", lower_text):
            companies.append(comp)

    role = ""
    role_match = _ROLE_PATTERN.search(cv_text)
    if role_match:
        role = re.sub(r"\s+", " ", role_match.group(1)).strip()

    interests = _extract_explicit_interests(lines)

    projects: list[str] = []
    in_projects = False
    for ln in lines:
        low = ln.lower().rstrip(":")
        if low in {"projects", "key projects", "selected projects"}:
            in_projects = True
            continue
        if in_projects and low in {"experience", "education", "skills", "achievements", "certifications", "interests"}:
            break
        if in_projects:
            cleaned_line = _clean_project_line(ln.lstrip("-•* ").strip())
            if len(cleaned_line) > 8:
                projects.append(cleaned_line)
            if len(projects) >= 3:
                break

    summary = _build_clean_summary(degree, college, role, companies, skills, projects) or (lines[0] if lines else "")
    if summary:
        inferred_fields.append("summary")

    return normalize_fact_sheet(
        {
            "name": name,
            "college": college,
            "degree": degree,
            "role": role,
            "city": city,
            "skills": skills,
            "past_companies": companies,
            "projects": projects,
            "interests": interests,
            "summary": summary,
            "links": _extract_links_from_text(cv_text),
            "inferred_fields": inferred_fields,
        }
    )


def extract_facts_from_text(cv_text: str) -> dict[str, Any]:
    """Extract structured fact sheet from CV text via Ollama or rule-based fallback."""
    cleaned = (cv_text or "").strip()
    if not cleaned:
        return normalize_fact_sheet({"name": "Candidate", "inferred_fields": ["name"]})

    prompt_tpl = _PROMPT_PATH.read_text(encoding="utf-8")
    prompt = prompt_tpl.replace("{cv_text}", cleaned[:6000])
    llm_result = generate_json(prompt)
    if llm_result:
        normalized = normalize_fact_sheet(llm_result)
        if normalized["name"] or normalized["skills"] or normalized["college"]:
            inferred: list[str] = []
            if not normalized["name"]:
                normalized["name"] = _rule_based_extract(cleaned)["name"] or "Candidate"
                inferred.append("name")
            if not normalized["summary"] or len(normalized["summary"].split()) < 8:
                normalized["summary"] = _build_clean_summary(
                    normalized["degree"],
                    normalized["college"],
                    normalized["role"],
                    normalized["past_companies"],
                    normalized["skills"],
                    normalized["projects"],
                )
            if normalized["summary"]:
                inferred.append("summary")
            if not any(normalized["links"].values()):
                normalized["links"] = _extract_links_from_text(cleaned)
            normalized["inferred_fields"] = inferred
            return normalized

    return _rule_based_extract(cleaned)


def parse_cv_pdf(pdf_bytes: bytes) -> tuple[str, dict[str, Any]]:
    """Parse PDF bytes into (raw_text, fact_sheet)."""
    text = extract_text_from_pdf(pdf_bytes)
    facts = extract_facts_from_text(text)
    return text, facts


def fact_sheet_to_text(fact_sheet: dict[str, Any]) -> str:
    """Convert normalized fact sheet into a compact text string for embedding."""
    norm = normalize_fact_sheet(fact_sheet)
    parts = [
        f"Name: {norm['name']}",
        f"College: {norm['college']} {norm['degree']}".strip(),
        f"City: {norm['city']}",
        f"Skills: {', '.join(norm['skills'])}",
        f"Past companies: {', '.join(norm['past_companies'])}",
        f"Projects: {'; '.join(norm['projects'])}",
        f"Interests: {', '.join(norm['interests'])}",
        f"Summary: {norm['summary']}",
    ]
    return ". ".join(p for p in parts if not p.endswith(": "))
