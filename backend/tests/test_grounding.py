"""Unit tests for grounding verification, repair-dont-discard drafter, and regression guards."""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import drafter, grounding  # noqa: E402


USER_FACTS = {
    "name": "Ananya Verma",
    "college": "IIT Roorkee",
    "degree": "B.Tech CSE",
    "role": "founding engineer",
    "city": "Bengaluru",
    "skills": ["Python", "FastAPI", "LLM agents", "GitHub", "Git", "VS Code"],
    "past_companies": ["Flipkart"],
    "projects": ["an open-source RAG evaluation CLI"],
    "interests": ["AI/ML"],
    "summary": "B.Tech CSE student at IIT Roorkee building LLM agents with Python and FastAPI.",
}

FOUNDER_FACTS = {
    "founder_name": "Aarav Sharma (Sample)",
    "role": "Co-Founder & CEO",
    "college": "IIT Roorkee",
    "past_companies": ["Flipkart", "Yellow.ai"],
    "skills": ["Python", "LLM agents", "RAG", "FastAPI"],
    "bio": "Built conversational AI workflows at Flipkart before starting KinetiQ AI.",
    "startup_name": "KinetiQ AI (Sample)",
    "sector": "AI/ML",
    "stage": "Seed",
    "city": "Bengaluru",
    "description": "Builds multi-agent customer support copilots for Indian D2C and fintech brands.",
    "why_work_here": "Early founding engineering team shipping LLM agents.",
}


def test_grounding_passes_for_verified_facts(monkeypatch) -> None:
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)

    subject = "Question about multi-agent customer support copilots"
    body = (
        "Hi Aarav, I'm Ananya Verma from IIT Roorkee.\n\n"
        "I saw that KinetiQ AI builds multi-agent customer support copilots.\n\n"
        "I built an open-source RAG evaluation CLI using Python and FastAPI.\n\n"
        "Would you be open to a quick 15-minute chat?\n\n"
        "Thanks,\nAnanya Verma"
    )
    result = grounding.verify_grounding(subject, body, USER_FACTS, FOUNDER_FACTS)
    assert result["passed"] is True
    assert result["unsupported_claims"] == []
    assert any(c["supported"] for c in result["startup_claims"])
    assert any(c["supported"] for c in result["candidate_claims"])


def test_grounding_catches_hallucinated_claims_and_false_startup_focus(monkeypatch) -> None:
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)

    subject = "Question about your Series B"
    body = (
        "Hi Aarav, I saw KinetiQ AI raised $5M from Sequoia and your DevTools focus is great. "
        "I graduated from Stanford and have 5+ years at OpenAI."
    )
    result = grounding.verify_grounding(subject, body, USER_FACTS, FOUNDER_FACTS)
    assert result["passed"] is False
    joined = " ".join(result["unsupported_claims"])
    assert "$5M" in joined or "Sequoia" in joined
    assert "DevTools focus" in joined
    assert "OpenAI" in joined
    assert any(not c["supported"] for c in result["startup_claims"])


def test_drafter_regenerates_once_and_keeps_llm_path(monkeypatch) -> None:
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)
    monkeypatch.setattr(drafter, "get_provider_order", lambda: ["ollama"])
    monkeypatch.setattr(drafter, "is_provider_configured", lambda p: True)

    calls: list[str] = []

    def fake_llm_draft(provider: str, prompt: str, system: str = "", temperature: float = 0.3, timeout: float = 90.0):
        calls.append(prompt)
        if len(calls) == 1:
            return (
                {
                    "subject": "Question about customer support copilots",
                    "body": "Hi Aarav, I saw KinetiQ AI raised $10M from Sequoia.\n\nThanks,\nAnanya Verma",
                },
                "",
            )
        return (
            {
                "subject": "Question about multi-agent customer support copilots",
                "body": (
                    "Hi Aarav, I'm Ananya Verma, a B.Tech CSE student at IIT Roorkee with experience at Flipkart.\n\n"
                    "I saw that KinetiQ AI builds multi-agent customer support copilots for Indian D2C and fintech brands. "
                    "Shipping LLM agents to live enterprise traffic is a practical reliability problem.\n\n"
                    "I built an open-source RAG evaluation CLI using Python and FastAPI to catch retrieval issues before deployment. "
                    "That evaluation work connects directly to keeping support copilots reliable.\n\n"
                    "Would you be open to a quick 15-minute chat, or could you share whether KinetiQ AI takes engineering interns?\n\n"
                    "Thanks,\nAnanya Verma"
                ),
            },
            "",
        )

    monkeypatch.setattr(drafter, "generate_json_with_provider", fake_llm_draft)

    result = drafter.draft_and_verify_email(USER_FACTS, FOUNDER_FACTS, "Both IIT Roorkee alumni")
    assert len(calls) == 2
    assert result["attempts"] == 2
    assert result["draft_path"] == "llm"
    assert result["draft_mode"] == "AI draft (Ollama)"
    assert result["grounding_passed"] is True


def test_drafter_repairs_offending_phrases_instead_of_discarding(monkeypatch) -> None:
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)
    monkeypatch.setattr(drafter, "get_provider_order", lambda: ["ollama"])
    monkeypatch.setattr(drafter, "is_provider_configured", lambda p: True)
    monkeypatch.setattr(
        drafter,
        "generate_json_with_provider",
        lambda *args, **kwargs: (
            {
                "subject": "Question about multi-agent customer support copilots",
                "body": (
                    "Hi Aarav, I'm Ananya Verma, holds a B.Tech CSE from IIT Roorkee.\n\n"
                    "I saw KinetiQ AI builds KinetiQ AI's multi-agent customer support copilots. "
                    "Shipping LLM agents to live enterprise traffic stands out.\n\n"
                    "I built an open-source RAG evaluation CLI from scratch using Python and FastAPI.\n\n"
                    "Would you be open to a quick 15-minute chat this week?\n\n"
                    "Thanks,\nAnanya Verma"
                ),
            },
            "",
        ),
    )

    result = drafter.draft_and_verify_email(USER_FACTS, FOUNDER_FACTS, "")
    assert result["draft_path"] == "llm"
    assert result["grounding_passed"] is True
    assert not drafter._has_grammar_glitch(result["body"])
    assert not drafter._has_duplicated_company_in_sentence(result["body"], "KinetiQ AI (Sample)")
    assert "from scratch" not in result["body"].lower()


def test_fallback_labeled_basic_draft_when_ollama_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)
    monkeypatch.setattr(drafter, "get_provider_order", lambda: ["ollama"])
    monkeypatch.setattr(drafter, "is_provider_configured", lambda p: True)
    monkeypatch.setattr(drafter, "generate_json_with_provider", lambda *args, **kwargs: (None, "ollama_unreachable"))

    result = drafter.draft_and_verify_email(USER_FACTS, FOUNDER_FACTS, "Both IIT Roorkee alumni")
    assert result["draft_path"] == "template"
    assert result["draft_mode"] == "Basic draft"
    assert result["fallback_reason"] == "AI model unavailable"
    assert result["grounding_passed"] is True


def test_template_4_paragraph_length_110_to_150_and_links_and_skill_filter(monkeypatch) -> None:
    facts_partial_links = {
        **USER_FACTS,
        "resume_url": "https://drive.google.com/resume",
        "github_url": "https://github.com/example",
        "portfolio_url": "",
        "linkedin_url": "https://linkedin.com/in/example",
    }
    monkeypatch.setattr(drafter, "get_provider_order", lambda: ["ollama"])
    monkeypatch.setattr(drafter, "is_provider_configured", lambda p: False)
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)

    result = drafter.draft_and_verify_email(facts_partial_links, FOUNDER_FACTS, "")
    body = result["body"]
    body_words = drafter.count_body_words(body)
    assert 110 <= body_words <= 150
    assert "Thanks,\nAnanya Verma" in body
    assert "Resume: https://drive.google.com/resume" in body
    assert "GitHub: https://github.com/example" in body
    assert "LinkedIn: https://linkedin.com/in/example" in body
    assert "Portfolio:" not in body
    assert "GitHub," not in body  # Filtered from skills
    assert "VS Code" not in body
    assert not drafter._has_duplicated_company_in_sentence(body, "KinetiQ AI (Sample)")
    assert not drafter._has_grammar_glitch(body)

    combined = f"{result['subject']} {body}".lower()
    for banned in drafter.BANNED_FILLER_PHRASES:
        assert banned not in combined


def test_5_stage_outreach_pipeline_relevance_and_scenarios(monkeypatch) -> None:
    from app.services.outreach_pipeline import match_relevance, research_company, research_recipient

    multi_project_user = {
        **USER_FACTS,
        "skills": ["Docker", "Python", "FastAPI", "RAG", "Tailwind", "Figma"],
        "projects": [
            "Static portfolio website built with Tailwind",
            "Multi-agent RAG evaluation CLI using Python and FastAPI",
        ],
    }
    company = research_company(FOUNDER_FACTS)
    recipient = research_recipient(FOUNDER_FACTS)
    relevance = match_relevance(multi_project_user, company, recipient)

    assert company.startup_name == "KinetiQ AI"
    assert recipient.first_name == "Aarav"
    assert relevance.selected_projects[0].startswith("Multi-agent RAG")
    assert "RAG" in relevance.selected_skills or "Python" in relevance.selected_skills

    monkeypatch.setattr(drafter, "get_provider_order", lambda: ["ollama"])
    monkeypatch.setattr(drafter, "is_provider_configured", lambda p: False)
    referral_res = drafter.draft_and_verify_email(
        multi_project_user, FOUNDER_FACTS, "", scenario="referral"
    )
    assert "pointing me toward the right person" in referral_res["body"].lower()
    assert referral_res["grounding_passed"] is True
