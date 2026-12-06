"""Unit tests for the Reachout matcher service."""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models import Founder, Startup  # noqa: E402
from app.services.embeddings import embed_text  # noqa: E402
from app.services.matcher import match_label, normalize_scores, score_match  # noqa: E402


def _make_startup(
    *,
    sid: int = 1,
    name: str = "KinetiQ AI (Sample)",
    sector: str = "AI/ML",
    city: str = "Bengaluru",
    description: str = "Builds multi-agent customer support copilots using LLM agents and FastAPI.",
) -> Startup:
    return Startup(
        id=sid,
        name=name,
        domain="kinetiq-ai.example",
        sector=sector,
        stage="Seed",
        city=city,
        description=description,
        why_work_here="Early founding engineering team.",
        embedding=embed_text(f"{name} {sector} {city} {description}"),
    )


def _make_founder(
    *,
    fid: int = 1,
    startup_id: int = 1,
    name: str = "Aarav Sharma",
    college: str = "IIT Roorkee",
    past_companies: str = "Flipkart, Yellow.ai",
    skills: str = "Python, LLM agents, RAG, FastAPI",
    bio: str = "Built conversational AI workflows.",
) -> Founder:
    return Founder(
        id=fid,
        startup_id=startup_id,
        name=name,
        role="Co-Founder & CEO",
        college=college,
        past_companies=past_companies,
        skills=skills,
        bio=bio,
        email="aarav@kinetiq-ai.example",
        email_status="verified",
        embedding=embed_text(f"{name} {college} {past_companies} {skills} {bio}"),
    )


def test_matcher_rewards_college_skills_city_sector_overlap() -> None:
    startup_match = _make_startup()
    founder_match = _make_founder()

    startup_other = _make_startup(
        sid=2,
        name="PranaGrid (Sample)",
        sector="Climate",
        city="Chennai",
        description="Industrial rooftop solar forecasting and PPA billing.",
    )
    founder_other = _make_founder(
        fid=2,
        startup_id=2,
        name="Harish Subramanian",
        college="IIT Madras",
        past_companies="Siemens",
        skills="Forecasting, Pandas, Clean Energy",
        bio="Grid analytics and solar forecasting.",
    )

    user_facts = {
        "name": "Riya Verma",
        "college": "IIT Roorkee",
        "city": "Bangalore",  # Alias for Bengaluru
        "skills": ["Python", "LLM agents", "FastAPI"],
        "past_companies": ["Flipkart"],
        "interests": ["AI/ML"],
        "summary": "Backend and LLM agents engineer.",
    }
    user_emb = embed_text("IIT Roorkee Bengaluru Python LLM agents FastAPI Flipkart AI/ML")

    high_score, high_reason = score_match(user_facts, user_emb, founder_match, startup_match)
    low_score, _ = score_match(user_facts, user_emb, founder_other, startup_other)

    assert high_score > low_score
    assert 0.0 <= high_score <= 1.0
    assert "IIT Roorkee" in high_reason
    assert "Shared skills" in high_reason
    assert "Bengaluru" in high_reason
    assert "AI/ML" in high_reason
    assert "Flipkart" in high_reason


def test_matcher_formula_weights_06_sim_04_rules() -> None:
    startup = _make_startup(sector="AI/ML", city="Pune", description="AI workflows")
    founder = _make_founder(college="BITS Pilani", past_companies="Zoho", skills="Python, FastAPI")

    # Identical embedding -> cosine sim ~ 1.0; no rule overlap -> rule_bonus == 0.0 => ~0.60
    shared_text = "Python FastAPI BITS Pilani"
    emb = embed_text(shared_text)
    founder.embedding = emb
    user_facts = {
        "college": "VIT",
        "city": "Kolkata",
        "skills": ["Rust"],
        "past_companies": [],
        "interests": ["Logistics"],
        "summary": "",
    }
    score, reason = score_match(user_facts, emb, founder, startup)
    assert abs(score - 0.6) < 0.01
    assert "KinetiQ AI" in reason


def test_normalize_scores_and_labels() -> None:
    norm = normalize_scores([0.65, 0.40, 0.20, 0.0])
    assert norm[0] == 1.0
    assert norm[-1] == 0.0
    assert norm[0] > norm[1] > norm[2] > norm[3]
    assert match_label(0.85) == "Strong"
    assert match_label(0.60) == "Good"
    assert match_label(0.30) == "Weak"

