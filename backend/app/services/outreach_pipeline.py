"""5-stage outreach pipeline: Company Research -> Recipient Research -> Relevance Matching -> Generation -> Quality Validation."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any


_NON_SKILL_TOOLS = {"github", "git", "vs code", "vscode", "visual studio code"}

_CONCEPT_CLUSTERS: dict[str, tuple[str, ...]] = {
    "agents": ("agent", "agentic", "langgraph", "langchain", "orchestration", "autonomous", "multi-agent", "llm", "rag"),
    "backend_api": ("fastapi", "django", "flask", "node", "express", "go", "rust", "api", "backend", "microservices"),
    "realtime_data": ("websocket", "redis", "kafka", "streaming", "realtime", "real-time", "distributed", "queue"),
    "databases": ("postgresql", "postgres", "sql", "pgvector", "supabase", "mongodb", "database"),
    "frontend": ("react", "next.js", "nextjs", "typescript", "javascript", "tailwind", "ui", "frontend"),
    "ml_nlp": ("pytorch", "tensorflow", "nlp", "ml", "ai", "inference", "embedding", "voice", "speech", "vision"),
    "infra_devops": ("docker", "kubernetes", "aws", "gcp", "ci/cd", "cloud", "linux"),
}


def filter_skills(skills: list[str] | Any) -> list[str]:
    """Exclude non-skill tools (GitHub, Git, VS Code) and deduplicate."""
    if not isinstance(skills, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in skills:
        s = str(item).strip()
        low = s.lower()
        if not s or low in _NON_SKILL_TOOLS or low in seen:
            continue
        seen.add(low)
        out.append(s)
    return out


@dataclass
class CompanyResearch:
    startup_name: str
    sector: str
    city: str
    what_they_build: str
    hook_detail: str
    engineering_focus: str
    raw_text: str


@dataclass
class RecipientResearch:
    full_name: str
    first_name: str
    role: str
    role_category: str
    notable_background: str
    communication_angle: str
    raw_text: str


@dataclass
class RelevanceMatch:
    selected_projects: list[str]
    selected_skills: list[str]
    connection_angle: str
    shared_concepts: list[str]


def research_company(founder_facts: dict[str, Any]) -> CompanyResearch:
    """Stage 1: Distill what the startup builds and one concrete product/engineering detail."""
    startup_name = str(founder_facts.get("startup_name") or "your team").replace("(Sample)", "").strip()
    sector = str(founder_facts.get("sector") or "").strip()
    city = str(founder_facts.get("city") or "").strip()
    desc = re.sub(r"\s+", " ", str(founder_facts.get("description") or "")).strip()
    why_work = re.sub(r"\s+", " ", str(founder_facts.get("why_work_here") or "")).strip()

    sentences = [s.strip().rstrip(".") for s in re.split(r"(?<=[.!?])\s+", desc) if s.strip()]
    what_they_build = sentences[0] if sentences else f"{startup_name}'s product"

    # Pick a concrete second sentence from description if available, else a clean non-boilerplate detail
    hook_detail = ""
    if len(sentences) >= 2:
        hook_detail = sentences[1]
    elif why_work and not re.match(r"^YC\s+[A-Z]\d{4}\s+team\b", why_work, re.IGNORECASE):
        hook_detail = why_work.rstrip(".")

    combined = f"{desc} {sector}".lower()
    focus_hits: list[str] = []
    for concept, terms in _CONCEPT_CLUSTERS.items():
        if any(t in combined for t in terms):
            focus_hits.append(concept.replace("_", " "))
    engineering_focus = ", ".join(focus_hits[:2]) if focus_hits else (sector or "product engineering")

    return CompanyResearch(
        startup_name=startup_name,
        sector=sector,
        city=city,
        what_they_build=what_they_build,
        hook_detail=hook_detail,
        engineering_focus=engineering_focus,
        raw_text=f"{desc} {why_work} {sector}".strip(),
    )


def research_recipient(founder_facts: dict[str, Any]) -> RecipientResearch:
    """Stage 2: Analyze the recipient's role, background, and best communication angle."""
    full_name = str(founder_facts.get("founder_name") or "there").replace("(Sample)", "").strip()
    first_name = full_name.split()[0] if full_name else "there"
    role = str(founder_facts.get("role") or "Founder").strip()
    bio = re.sub(r"\s+", " ", str(founder_facts.get("bio") or "")).strip()
    college = str(founder_facts.get("college") or "").strip()
    companies = [str(c).strip() for c in (founder_facts.get("past_companies") or []) if str(c).strip()]

    low_role = role.lower()
    if any(k in low_role for k in ("cto", "vp eng", "head of eng", "tech lead", "engineer")):
        role_category = "technical_leader"
        angle = "Focus on concrete system architecture, implementation details, and shipping reliability."
    elif any(k in low_role for k in ("hiring", "talent", "recruit", "people")):
        role_category = "hiring_manager"
        angle = "Keep it direct on role fit, shipped projects, and core technical stack."
    else:
        role_category = "founder"
        angle = "Connect hands-on engineering execution directly to their product and user workflow."

    notable = ""
    if bio and not bio.lower().startswith(f"{role.lower()} at "):
        first_bio_sent = re.split(r"(?<=[.!?])\s+", bio)[0].strip()
        notable = first_bio_sent[:180].rstrip(" ,;:-")
    elif companies or college:
        parts = []
        if college:
            parts.append(college)
        if companies:
            parts.append(f"previously at {', '.join(companies[:2])}")
        notable = ", ".join(parts)

    return RecipientResearch(
        full_name=full_name,
        first_name=first_name,
        role=role,
        role_category=role_category,
        notable_background=notable,
        communication_angle=angle,
        raw_text=f"{role} {bio} {college} {' '.join(companies)}".strip(),
    )


def match_relevance(
    user_facts: dict[str, Any],
    company: CompanyResearch,
    recipient: RecipientResearch,
    match_reasons: str = "",
) -> RelevanceMatch:
    """Stage 3: Select the most relevant 1-2 projects, 2-4 skills, and a grounded connection angle."""
    target_text = f"{company.raw_text} {recipient.raw_text} {match_reasons}".lower()
    target_tokens = set(re.findall(r"[a-z0-9+#.]{3,}", target_text))
    target_concepts = {
        name for name, terms in _CONCEPT_CLUSTERS.items() if any(t in target_text for t in terms)
    }

    skills = filter_skills(user_facts.get("skills") or [])
    scored_skills: list[tuple[int, int, str]] = []
    for idx, sk in enumerate(skills):
        low = sk.lower()
        score = 4 if low in target_text else 0
        sk_tokens = set(re.findall(r"[a-z0-9+#.]{3,}", low))
        score += len(sk_tokens & target_tokens) * 2
        for cname in target_concepts:
            if any(t in low for t in _CONCEPT_CLUSTERS[cname]):
                score += 2
        scored_skills.append((score, -idx, sk))
    scored_skills.sort(reverse=True)
    selected_skills = [sk for _, _, sk in scored_skills[:4]]

    raw_projects = [
        str(p).strip().lstrip("-•* ").rstrip(".")
        for p in (user_facts.get("projects") or [])
        if str(p).strip()
    ]
    scored_projects: list[tuple[int, int, str]] = []
    for idx, proj in enumerate(raw_projects):
        low_p = proj.lower()
        p_tokens = set(re.findall(r"[a-z0-9+#.]{3,}", low_p))
        score = len(p_tokens & target_tokens) * 2
        for cname in target_concepts:
            if any(t in low_p for t in _CONCEPT_CLUSTERS[cname]):
                score += 3
        for sk in selected_skills:
            if sk.lower() in low_p:
                score += 1
        scored_projects.append((score, -idx, proj))
    scored_projects.sort(reverse=True)
    selected_projects = [p for _, _, p in scored_projects[:2]]

    shared_concepts = sorted(
        cname.replace("_", " ")
        for cname in target_concepts
        if any(
            any(t in txt.lower() for t in _CONCEPT_CLUSTERS[cname])
            for txt in [*selected_projects, *selected_skills]
        )
    )

    if selected_projects and shared_concepts:
        connection_angle = (
            f"Candidate's work on {selected_projects[0].split(':')[0]} ({', '.join(selected_skills[:2]) or 'core stack'}) "
            f"connects directly to {company.startup_name}'s {shared_concepts[0]} work."
        )
    elif selected_skills:
        connection_angle = (
            f"Hands-on experience with {', '.join(selected_skills[:3])} maps directly to "
            f"{company.startup_name}'s {company.sector or 'engineering'} stack."
        )
    else:
        connection_angle = f"Practical software engineering background relevant to {company.startup_name}."

    return RelevanceMatch(
        selected_projects=selected_projects,
        selected_skills=selected_skills,
        connection_angle=connection_angle,
        shared_concepts=shared_concepts,
    )


def format_pipeline_brief(
    company: CompanyResearch,
    recipient: RecipientResearch,
    relevance: RelevanceMatch,
    match_reasons: str = "",
) -> str:
    """Format the 3-stage research & relevance output for the email generation prompt."""
    lines = [
        "1. COMPANY RESEARCH:",
        f"   - Startup: {company.startup_name} ({company.sector}, {company.city})",
        f"   - Core product: {company.what_they_build}",
    ]
    if company.hook_detail:
        lines.append(f"   - Concrete detail: {company.hook_detail}")
    lines.extend([
        "2. RECIPIENT RESEARCH:",
        f"   - Recipient: {recipient.full_name} ({recipient.role})",
        f"   - Angle: {recipient.communication_angle}",
    ])
    if recipient.notable_background:
        lines.append(f"   - Verified background: {recipient.notable_background}")
    lines.extend([
        "3. RELEVANCE MATCHING:",
        f"   - Connection: {relevance.connection_angle}",
        f"   - SELECTED RELEVANT EXPERIENCE (projects): {relevance.selected_projects or ['None listed']}",
        f"   - SELECTED RELEVANT EXPERIENCE (skills): {relevance.selected_skills or ['None listed']}",
    ])
    if match_reasons:
        lines.append(f"   - Match signals: {match_reasons}")
    return "\n".join(lines)
