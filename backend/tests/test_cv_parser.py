"""Unit tests for CV skills cleaning and explicit-only interests extraction."""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import cv_parser  # noqa: E402


def test_clean_skills_strips_section_headings() -> None:
    raw = [
        "GenAI & Agentic Systems: LangGraph, RAG, PyTorch",
        "Backend: FastAPI; PostgreSQL",
        "- Frontend: React, Next.js",
    ]
    cleaned = cv_parser.clean_skills_list(raw)
    assert cleaned == ["LangGraph", "RAG", "PyTorch", "FastAPI", "PostgreSQL", "React", "Next.js"]
    assert all(":" not in s for s in cleaned)


def test_clean_skills_filters_non_skill_tools() -> None:
    raw = ["Python", "GitHub", "Git", "VS Code", "FastAPI", "Docker"]
    cleaned = cv_parser.clean_skills_list(raw)
    assert cleaned == ["Python", "FastAPI", "Docker"]


def test_interests_not_auto_guessed_from_skills(monkeypatch) -> None:
    monkeypatch.setattr(cv_parser, "generate_json", lambda *args, **kwargs: None)

    cv_text = (
        "Ananya Verma\n"
        "B.Tech CSE, IIT Roorkee\n"
        "Bengaluru\n"
        "Skills\n"
        "GenAI & Agentic Systems: LangGraph, RAG, Python, FastAPI\n"
    )
    facts = cv_parser.extract_facts_from_text(cv_text)
    assert "LangGraph" in facts["skills"]
    assert "GenAI & Agentic Systems" not in facts["skills"]
    assert facts["interests"] == []
    assert "summary" in facts["inferred_fields"]


def test_explicit_interests_are_extracted(monkeypatch) -> None:
    monkeypatch.setattr(cv_parser, "generate_json", lambda *args, **kwargs: None)

    cv_text = (
        "Ananya Verma\n"
        "Interests: AI/ML, DevTools\n"
        "Skills: Python, FastAPI\n"
    )
    facts = cv_parser.extract_facts_from_text(cv_text)
    assert facts["interests"] == ["AI/ML", "DevTools"]
