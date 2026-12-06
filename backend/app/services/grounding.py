"""Grounding verification: verifies startup claims ONLY against startup text and candidate claims ONLY against candidate facts."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from app.services.llm import generate_json

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "verify_claims.txt"

_GUARDED_ENTITIES = [
    "Y Combinator", "YC", "Sequoia", "Peak XV", "Accel", "Lightspeed", "Nexus",
    "OpenAI", "Anthropic", "Google", "Microsoft", "Amazon", "Meta", "Apple",
    "Stanford", "MIT", "Harvard", "Series B", "Series C", "Series D", "IPO",
    "Forbes", "TechCrunch", "YourStory", "Inc42", "unicorn",
]

_INSTITUTION_PATTERN = re.compile(r"\b(?:IIT|NIT|IIIT|IIM)\s+[A-Za-z]+\b|\bBITS\s+Pilani\b", re.IGNORECASE)
_METRIC_PATTERN = re.compile(
    r"(?:[$₹]\s?\d[\d,.]*\s?(?:[mkbKMB]|million|billion|crore|lakh)?|\b\d+(?:\.\d+)?%|\b\d{4}\b|\b\d+\+\s*(?:years?|clients?|users?|customers?|startups?)\b)",
    re.IGNORECASE,
)
_STARTUP_FOCUS_PATTERN = re.compile(r"\byour\s+([a-zA-Z0-9/+\- ]{2,30}?)\s+(?:focus|interest|mission)\b", re.IGNORECASE)


def _flatten_fact_text(facts: dict[str, Any]) -> str:
    parts: list[str] = []
    for value in facts.values():
        if isinstance(value, list):
            parts.extend(str(v) for v in value)
        elif isinstance(value, dict):
            parts.extend(str(v) for v in value.values())
        elif value is not None:
            parts.append(str(value))
    return " ".join(parts)


def _startup_only_text(founder_facts: dict[str, Any]) -> str:
    return " ".join(
        str(founder_facts.get(k) or "")
        for k in ("startup_name", "description", "why_work_here", "sector", "stage", "city", "domain")
    )


def _founder_only_text(founder_facts: dict[str, Any]) -> str:
    return " ".join(
        [
            str(founder_facts.get("founder_name") or ""),
            str(founder_facts.get("role") or ""),
            str(founder_facts.get("college") or ""),
            " ".join(str(c) for c in (founder_facts.get("past_companies") or [])),
            " ".join(str(s) for s in (founder_facts.get("skills") or [])),
            str(founder_facts.get("bio") or ""),
        ]
    )


def _deterministic_check(
    subject: str,
    body: str,
    user_facts: dict[str, Any],
    founder_facts: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Return (startup_claims, candidate_claims, unsupported_claims)."""
    email_text = f"{subject}\n{body}"
    email_low = email_text.lower()

    startup_desc = str(founder_facts.get("description") or "").strip()
    startup_desc_low = startup_desc.lower()
    startup_all_low = _startup_only_text(founder_facts).lower()
    founder_all_low = _founder_only_text(founder_facts).lower()
    candidate_all_low = _flatten_fact_text(user_facts).lower()
    combined_allowed_low = f"{startup_all_low} {founder_all_low} {candidate_all_low}"

    startup_claims: list[dict[str, Any]] = []
    candidate_claims: list[dict[str, Any]] = []
    unsupported: list[str] = []

    # 1. Check "your <X> focus/interest" strictly against startup's stored description
    for m in _STARTUP_FOCUS_PATTERN.finditer(email_text):
        topic = m.group(1).strip()
        if topic.lower() not in startup_desc_low:
            msg = f"Unsupported startup focus: '{m.group(0).strip()}' not in startup description"
            startup_claims.append({"claim": msg, "supported": False})
            unsupported.append(msg)
        else:
            startup_claims.append({"claim": f"Startup focus: {topic}", "supported": True})

    # 2. Check startup reference and description match strictly against startup_desc
    startup_name = str(founder_facts.get("startup_name") or "").strip()
    if startup_name:
        clean_startup = startup_name.replace("(Sample)", "").strip().lower()
        if clean_startup and clean_startup in email_low:
            startup_claims.append({"claim": f"Startup: {startup_name}", "supported": True})

    if startup_desc:
        desc_words = [
            w for w in re.findall(r"[a-zA-Z]{4,}", startup_desc_low)
            if w not in {"with", "from", "that", "this", "your", "their", "builds", "build"}
        ]
        overlap = sum(1 for w in set(desc_words) if w in email_low)
        if overlap >= 2:
            startup_claims.append({"claim": f"Product work grounded in {startup_name} description", "supported": True})

    founder_name = str(founder_facts.get("founder_name") or "").strip()
    if founder_name and founder_name.split()[0].lower() in email_low:
        startup_claims.append({"claim": f"Founder: {founder_name}", "supported": True})

    # 3. Check candidate claims strictly against user_facts
    user_college = str(user_facts.get("college") or "").strip()
    if user_college and user_college.lower() in email_low:
        candidate_claims.append({"claim": f"College: {user_college}", "supported": True})

    for comp in user_facts.get("past_companies") or []:
        c_str = str(comp).strip()
        if c_str and c_str.lower() in email_low:
            candidate_claims.append({"claim": f"Experience: {c_str}", "supported": True})

    matched_skills = [
        str(s).strip()
        for s in (user_facts.get("skills") or [])
        if str(s).strip() and str(s).strip().lower() in email_low
    ]
    if matched_skills:
        candidate_claims.append({"claim": f"Skills: {', '.join(matched_skills[:4])}", "supported": True})

    for proj in user_facts.get("projects") or []:
        p_str = str(proj).strip()
        if p_str:
            p_words = [w for w in re.findall(r"[a-zA-Z]{4,}", p_str.lower())]
            if p_words and sum(1 for w in set(p_words) if w in email_low) >= min(2, len(set(p_words))):
                candidate_claims.append({"claim": f"Project: {p_str[:80]}", "supported": True})
                break

    # 4. Catch unverified metrics, institutions, or external entities
    for match in _METRIC_PATTERN.finditer(email_text):
        token = match.group(0).strip()
        if token.lower() not in combined_allowed_low:
            msg = f"Unverified metric/number: '{token}'"
            startup_claims.append({"claim": msg, "supported": False})
            unsupported.append(msg)

    for match in _INSTITUTION_PATTERN.finditer(email_text):
        inst = match.group(0).strip()
        if inst.lower() not in candidate_all_low and inst.lower() not in founder_all_low:
            msg = f"Unverified institution: '{inst}'"
            candidate_claims.append({"claim": msg, "supported": False})
            unsupported.append(msg)

    for entity in _GUARDED_ENTITIES:
        if re.search(rf"\b{re.escape(entity)}\b", email_text, flags=re.IGNORECASE):
            if entity.lower() not in combined_allowed_low:
                msg = f"Unverified entity/claim: '{entity}'"
                startup_claims.append({"claim": msg, "supported": False})
                unsupported.append(msg)

    # Deduplicate unsupported list
    seen: set[str] = set()
    unique_unsupported = []
    for item in unsupported:
        if item not in seen:
            seen.add(item)
            unique_unsupported.append(item)

    return startup_claims, candidate_claims, unique_unsupported


def verify_grounding(
    subject: str,
    body: str,
    user_facts: dict[str, Any],
    founder_facts: dict[str, Any],
) -> dict[str, Any]:
    """Verify startup claims against startup description and candidate claims against candidate facts."""
    startup_claims, candidate_claims, unsupported = _deterministic_check(
        subject, body, user_facts, founder_facts
    )

    prompt_tpl = _PROMPT_PATH.read_text(encoding="utf-8")
    prompt = (
        prompt_tpl.replace("{user_facts}", json.dumps(user_facts, ensure_ascii=False))
        .replace("{founder_facts}", json.dumps(founder_facts, ensure_ascii=False))
        .replace("{subject}", subject)
        .replace("{body}", body)
    )
    llm_check = generate_json(prompt)
    if llm_check is not None:
        allowed_low = f"{_flatten_fact_text(user_facts)} {_flatten_fact_text(founder_facts)}".lower()
        email_low = f"{subject}\n{body}".lower()
        llm_unsupported = llm_check.get("unsupported_claims") or []
        if isinstance(llm_unsupported, list):
            for claim in llm_unsupported:
                c_str = str(claim).strip()
                c_low = c_str.lower()
                # Ignore polite asks/questions misclassified by small LLMs as factual claims
                if any(q in c_low for q in ("intern", "15-minute", "15 minute", "chat", "open to")):
                    continue
                # Ignore claims whose key factual tokens are already in the fact sheets or not even in the email
                c_words = [
                    w for w in re.findall(r"[a-zA-Z]{4,}", c_low)
                    if w not in {"with", "from", "that", "this", "based", "student", "experience", "founder", "building"}
                ]
                if c_words:
                    in_email = any(w in email_low for w in c_words)
                    all_in_facts = all(w in allowed_low for w in c_words)
                    if not in_email or all_in_facts:
                        continue
                if c_str and c_str not in unsupported:
                    unsupported.append(c_str)
                    startup_claims.append({"claim": c_str, "supported": False})

    passed = len(unsupported) == 0
    return {
        "passed": passed,
        "startup_claims": startup_claims,
        "candidate_claims": candidate_claims,
        "claims": startup_claims + candidate_claims,
        "unsupported_claims": unsupported,
        "notes": "All claims grounded in fact sheets." if passed else "; ".join(unsupported),
    }
