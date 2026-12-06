"""Tests for ordered LLM fallback chain, 429 retries, missing key skip, and secret safety."""

import json
import logging
from pathlib import Path
import sys

import httpx

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.main import health_llm  # noqa: E402
from app.services import drafter, grounding, llm  # noqa: E402


USER_FACTS = {
    "name": "Ananya Verma",
    "college": "IIT Roorkee",
    "degree": "B.Tech CSE",
    "skills": ["Python", "FastAPI", "LLM agents"],
    "past_companies": ["Flipkart"],
    "projects": ["an open-source RAG evaluation CLI"],
}

FOUNDER_FACTS = {
    "founder_name": "Aarav Sharma (Sample)",
    "role": "Co-Founder & CEO",
    "college": "IIT Roorkee",
    "past_companies": ["Flipkart"],
    "skills": ["Python", "LLM agents"],
    "bio": "Built conversational AI workflows.",
    "startup_name": "KinetiQ AI (Sample)",
    "sector": "AI/ML",
    "stage": "Seed",
    "city": "Bengaluru",
    "description": "Builds multi-agent customer support copilots for Indian D2C and fintech brands.",
    "why_work_here": "Early founding engineering team shipping LLM agents.",
}

VALID_DRAFT = json.dumps(
    {
        "subject": "Question about multi-agent customer support copilots",
        "body": (
            "Hi Aarav, I'm Ananya Verma, a B.Tech CSE student at IIT Roorkee with experience at Flipkart.\n\n"
            "I saw that KinetiQ AI builds multi-agent customer support copilots for Indian D2C and fintech brands. "
            "Shipping LLM agents to live enterprise traffic is a practical reliability challenge.\n\n"
            "I built an open-source RAG evaluation CLI using Python and FastAPI to catch retrieval issues before deployment. "
            "That evaluation work connects directly to keeping support copilots accurate.\n\n"
            "Would you be open to a quick 15-minute chat, or could you share whether KinetiQ AI takes engineering interns?\n\n"
            "Thanks,\nAnanya Verma"
        ),
    }
)


def _reset_llm_cache() -> None:
    llm._OLLAMA_CACHE["available"] = None
    llm._OLLAMA_CACHE["checked_at"] = 0.0


def test_both_providers_up_uses_first_in_order(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER_ORDER", "groq,ollama")
    monkeypatch.setenv("LLM_API_KEY", "gsk_test_secret_123")
    get_settings.cache_clear()
    _reset_llm_cache()

    called_urls: list[str] = []

    def fake_post(url, json=None, headers=None, timeout=None):
        called_urls.append(url)
        if "chat/completions" in url:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": VALID_DRAFT}}]},
                request=httpx.Request("POST", url),
            )
        return httpx.Response(
            200,
            json={"response": VALID_DRAFT},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)

    res = drafter.draft_and_verify_email(USER_FACTS, FOUNDER_FACTS, "")
    assert res["draft_path"] == "llm"
    assert res["draft_mode"] == "AI draft (Groq)"
    assert any("chat/completions" in u for u in called_urls)
    assert not any("api/generate" in u for u in called_urls)
    get_settings.cache_clear()


def test_first_provider_down_falls_back_to_second(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER_ORDER", "ollama,groq")
    monkeypatch.setenv("LLM_API_KEY", "gsk_test_secret_123")
    get_settings.cache_clear()
    _reset_llm_cache()

    def fake_get(url, headers=None, timeout=None):
        raise httpx.ConnectError("Ollama down")

    def fake_post(url, json=None, headers=None, timeout=None):
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": VALID_DRAFT}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(llm.httpx, "get", fake_get)
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)

    res = drafter.draft_and_verify_email(USER_FACTS, FOUNDER_FACTS, "")
    assert res["draft_path"] == "llm"
    assert res["draft_mode"] == "AI draft (Groq)"
    get_settings.cache_clear()


def test_both_providers_down_falls_back_to_basic_draft(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER_ORDER", "ollama,groq")
    monkeypatch.setenv("LLM_API_KEY", "gsk_test_secret_123")
    get_settings.cache_clear()
    _reset_llm_cache()

    def fake_get(url, headers=None, timeout=None):
        raise httpx.ConnectError("Down")

    def fake_post(url, json=None, headers=None, timeout=None):
        raise httpx.ConnectError("Down")

    monkeypatch.setattr(llm.httpx, "get", fake_get)
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)

    res = drafter.draft_and_verify_email(USER_FACTS, FOUNDER_FACTS, "")
    assert res["draft_path"] == "template"
    assert res["draft_mode"] == "Basic draft"
    assert res["fallback_reason"] == "AI model unavailable"
    assert res["grounding_passed"] is True
    get_settings.cache_clear()


def test_rate_limit_429_retries_with_retry_after_then_succeeds(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER_ORDER", "groq")
    monkeypatch.setenv("LLM_API_KEY", "gsk_test_secret_123")
    get_settings.cache_clear()
    _reset_llm_cache()

    attempts = 0
    sleep_calls: list[float] = []

    def fake_post(url, json=None, headers=None, timeout=None):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "0.1"},
                request=httpx.Request("POST", url),
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": VALID_DRAFT}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    monkeypatch.setattr(llm.time, "sleep", lambda s: sleep_calls.append(s))
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)

    res = drafter.draft_and_verify_email(USER_FACTS, FOUNDER_FACTS, "")
    assert attempts == 2
    assert len(sleep_calls) == 1
    assert res["draft_mode"] == "AI draft (Groq)"
    get_settings.cache_clear()


def test_no_key_skips_groq_without_error_and_never_leaks_secret(monkeypatch, caplog) -> None:
    secret_key = "gsk_super_secret_never_log_me"
    monkeypatch.setenv("LLM_PROVIDER_ORDER", "groq,ollama")
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()
    _reset_llm_cache()

    assert llm.is_provider_configured("groq") is False
    parsed, reason = llm.generate_json_with_provider("groq", "hello")
    assert parsed is None
    assert reason == "not_configured"

    # Now set secret key, force failure, and verify key never appears in logs or /health/llm
    monkeypatch.setenv("LLM_API_KEY", secret_key)
    get_settings.cache_clear()

    def fail_get(url, headers=None, timeout=None):
        raise httpx.ConnectError("Connection refused")

    def fail_post(url, json=None, headers=None, timeout=None):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(llm.httpx, "get", fail_get)
    monkeypatch.setattr(llm.httpx, "post", fail_post)
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)

    with caplog.at_level(logging.DEBUG):
        health = health_llm()
        res = drafter.draft_and_verify_email(USER_FACTS, FOUNDER_FACTS, "")

    assert secret_key not in caplog.text
    assert secret_key not in json.dumps(health)
    assert secret_key not in json.dumps(res)
    assert [p["provider"] for p in health["providers"]] == ["groq", "ollama"]
    get_settings.cache_clear()
