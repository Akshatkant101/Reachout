"""Ordered LLM provider wrapper (Ollama + OpenAI-compatible Groq) with retries and safe secret handling."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

PROVIDER_DISPLAY_NAMES = {
    "ollama": "Ollama",
    "groq": "Groq",
}

_OLLAMA_CACHE: dict[str, Any] = {"available": None, "checked_at": 0.0}


def get_provider_order() -> list[str]:
    """Return configured LLM provider order."""
    return list(get_settings().llm_provider_order)


def is_provider_configured(provider: str) -> bool:
    """Return True if the provider has the required configuration (no error if missing)."""
    settings = get_settings()
    if provider == "ollama":
        return bool(settings.ollama_url)
    if provider == "groq":
        return bool(settings.llm_api_key and settings.llm_base_url and settings.llm_model)
    return False


def is_ollama_available() -> bool:
    """Check if local Ollama is reachable, caching the result for 30s."""
    now = time.monotonic()
    cached = _OLLAMA_CACHE["available"]
    ttl = 60.0 if cached else 30.0
    if cached is not None and (now - _OLLAMA_CACHE["checked_at"]) < ttl:
        return bool(cached)

    settings = get_settings()
    try:
        resp = httpx.get(f"{settings.ollama_url}/api/tags", timeout=0.8)
        ok = resp.status_code == 200
    except Exception:
        ok = False

    _OLLAMA_CACHE["available"] = ok
    _OLLAMA_CACHE["checked_at"] = now
    return ok


def check_provider_health(provider: str) -> dict[str, Any]:
    """Check a single provider's configuration and reachability without exposing secrets."""
    settings = get_settings()
    if provider == "ollama":
        configured = is_provider_configured("ollama")
        reachable = False
        if configured:
            try:
                resp = httpx.get(f"{settings.ollama_url}/api/tags", timeout=1.5)
                reachable = resp.status_code == 200
            except Exception:
                reachable = False
        return {
            "provider": "ollama",
            "model": settings.ollama_model,
            "configured": configured,
            "reachable": reachable,
        }

    if provider == "groq":
        configured = is_provider_configured("groq")
        reachable = False
        if configured:
            try:
                resp = httpx.get(
                    f"{settings.llm_base_url}/models",
                    headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                    timeout=3.0,
                )
                reachable = resp.status_code == 200
            except Exception:
                reachable = False
        return {
            "provider": "groq",
            "model": settings.llm_model,
            "configured": configured,
            "reachable": reachable,
        }

    return {
        "provider": provider,
        "model": "",
        "configured": False,
        "reachable": False,
    }


def get_llm_health() -> list[dict[str, Any]]:
    """Report reachability for each provider in LLM_PROVIDER_ORDER."""
    return [check_provider_health(p) for p in get_provider_order()]


def warm_ollama() -> None:
    """Pre-warm the configured Ollama model in GPU/RAM on backend startup."""
    settings = get_settings()
    if "ollama" not in get_provider_order() or not is_ollama_available():
        return
    try:
        httpx.post(
            f"{settings.ollama_url}/api/generate",
            json={
                "model": settings.ollama_model,
                "prompt": "ok",
                "stream": False,
                "options": {"num_predict": 1, "num_ctx": 4096},
            },
            timeout=90.0,
        )
        logger.info("Ollama model %s warmed up.", settings.ollama_model)
    except Exception as exc:
        logger.warning("Ollama warmup skipped (%s).", exc)


def _strip_code_fences(raw: str) -> str:
    cleaned = raw.strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if match:
        return match.group(1).strip()
    return cleaned


def _parse_json_object(raw: str) -> tuple[dict[str, Any] | None, str]:
    cleaned = _strip_code_fences(raw)
    try:
        parsed = json.loads(cleaned)
        return (parsed, "") if isinstance(parsed, dict) else (None, "JSON root is not an object")
    except json.JSONDecodeError as exc:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
                return (parsed, "") if isinstance(parsed, dict) else (None, "JSON root is not an object")
            except json.JSONDecodeError as inner_exc:
                return None, f"JSONDecodeError: {inner_exc}"
        return None, f"JSONDecodeError: {exc}"


def _retry_delay_seconds(resp: httpx.Response, attempt: int) -> float:
    retry_after = resp.headers.get("Retry-After", "").strip()
    if retry_after:
        try:
            val = float(retry_after)
            return max(0.05, min(val, 10.0))
        except ValueError:
            pass
    return 0.5 * (2**attempt)


def _post_with_retries(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None,
    timeout: float,
    max_retries: int = 2,
) -> tuple[httpx.Response | None, str]:
    """POST with up to 2 retries on HTTP 429/5xx respecting Retry-After. Never logs headers/keys."""
    last_reason = "request_failed"
    for attempt in range(max_retries + 1):
        try:
            resp = httpx.post(url, json=payload, headers=headers, timeout=timeout)
        except httpx.TimeoutException:
            return None, "timeout"
        except httpx.HTTPError as exc:
            return None, f"connection_error:{type(exc).__name__}"

        if resp.status_code == 429 or 500 <= resp.status_code < 600:
            last_reason = f"http_{resp.status_code}"
            if attempt < max_retries:
                delay = _retry_delay_seconds(resp, attempt)
                logger.warning("LLM HTTP %d; retrying in %.2fs (attempt %d/%d).", resp.status_code, delay, attempt + 1, max_retries)
                time.sleep(delay)
                continue
            return None, last_reason

        if resp.status_code >= 400:
            return None, f"http_{resp.status_code}"

        return resp, ""

    return None, last_reason


def _call_ollama_once(
    prompt: str,
    system: str,
    temperature: float,
    timeout: float,
    response_format: str | None = "json",
) -> tuple[str | None, str]:
    settings = get_settings()
    if not is_ollama_available():
        return None, "ollama_unreachable"

    payload: dict[str, Any] = {
        "model": settings.ollama_model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": temperature, "num_ctx": 4096},
    }
    if system:
        payload["system"] = system
    if response_format:
        payload["format"] = response_format

    resp, reason = _post_with_retries(
        f"{settings.ollama_url}/api/generate",
        payload,
        headers=None,
        timeout=timeout,
    )
    if resp is None:
        return None, reason
    try:
        text = (resp.json().get("response") or "").strip()
        return (text, "") if text else (None, "empty_response")
    except Exception:
        return None, "invalid_response_envelope"


def _call_groq_once(
    prompt: str,
    system: str,
    temperature: float,
    timeout: float,
) -> tuple[str | None, str]:
    settings = get_settings()
    if not is_provider_configured("groq"):
        return None, "not_configured"

    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload: dict[str, Any] = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }

    resp, reason = _post_with_retries(
        f"{settings.llm_base_url}/chat/completions",
        payload,
        headers=headers,
        timeout=timeout,
    )
    if resp is None:
        return None, reason
    try:
        data = resp.json()
        choices = data.get("choices") or []
        content = (choices[0].get("message", {}).get("content") or "").strip() if choices else ""
        return (content, "") if content else (None, "empty_response")
    except Exception:
        return None, "invalid_response_envelope"


def generate_json_with_provider(
    provider: str,
    prompt: str,
    system: str = "",
    temperature: float = 0.3,
    timeout: float = 90.0,
) -> tuple[dict[str, Any] | None, str]:
    """Call a specific provider ('ollama' or 'groq') for JSON, retrying parse once."""
    if not is_provider_configured(provider):
        return None, "not_configured"

    for attempt in range(2):
        cur_prompt = prompt if attempt == 0 else f"{prompt}\n\nReturn ONLY a valid JSON object."
        if provider == "ollama":
            raw, reason = _call_ollama_once(cur_prompt, system, temperature, timeout, "json")
        elif provider == "groq":
            raw, reason = _call_groq_once(cur_prompt, system, temperature, timeout)
        else:
            return None, f"unsupported_provider:{provider}"

        if raw is None:
            return None, reason

        parsed, parse_err = _parse_json_object(raw)
        if parsed is not None:
            return parsed, ""
        logger.warning("%s JSON parse failed (attempt %d): %s", provider, attempt + 1, parse_err)

    return None, "invalid_json"


def generate_json(
    prompt: str,
    system: str = "",
    temperature: float = 0.3,
    timeout: float = 90.0,
) -> dict[str, Any] | None:
    """Try configured providers in LLM_PROVIDER_ORDER and return first valid JSON dict."""
    for provider in get_provider_order():
        if not is_provider_configured(provider):
            continue
        parsed, _ = generate_json_with_provider(
            provider=provider,
            prompt=prompt,
            system=system,
            temperature=temperature,
            timeout=timeout,
        )
        if parsed is not None:
            return parsed
    return None
