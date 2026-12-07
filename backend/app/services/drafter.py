"""Cold email drafter: LLM JSON with repair-before-fallback, diagnostics, and safe Basic draft."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import re
from typing import Any

from app.models import Founder, Startup
from app.services.grounding import verify_grounding
from app.services.llm import (
    PROVIDER_DISPLAY_NAMES,
    generate_json_with_provider,
    get_provider_order,
    is_provider_configured,
)
from app.services.outreach_pipeline import (
    filter_skills,
    format_pipeline_brief,
    match_relevance,
    research_company,
    research_recipient,
)

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "draft_email.txt"
_SYSTEM_PROMPT = (
    "You write concise, human-sounding cold emails for software engineers reaching out to startup founders and teams. "
    "Return ONLY a valid JSON object with keys \"subject\" and \"body\". "
    "Write in natural, conversational English with short, clear sentences. "
    "Never invent metrics, funding, experience, or claims not present in the provided JSON."
)

_NON_SKILL_TOOLS = {"github", "git", "vs code", "vscode", "visual studio code"}

OUTREACH_SCENARIOS: dict[str, tuple[str, str]] = {
    "founder": (
        "Reaching out to a startup founder",
        "Ask for a quick 15-minute chat or whether their team is open to engineering interns/early engineers.",
    ),
    "internship": (
        "Asking about engineering internship opportunities",
        "Clearly express interest in an engineering internship and ask if their team has internship openings or time for a brief 15-minute chat.",
    ),
    "full_time": (
        "Asking about full-time software engineering roles",
        "Clearly express interest in a full-time software engineering role and ask if they are hiring or open to a brief 15-minute chat.",
    ),
    "hiring_manager": (
        "Contacting a hiring manager",
        "Keep it focused on how your specific project experience maps to their team's engineering work and ask for a brief intro call about open roles.",
    ),
    "referral": (
        "Reaching out to an engineer for a referral",
        "Ask respectfully for a quick 10-15 minute chat about their engineering team or whether they'd be open to referring you if there's a fit.",
    ),
    "hiring_post": (
        "Responding to a hiring post",
        "Reference your relevant project work directly and ask if you can share more details or hop on a quick intro call about the open engineering role.",
    ),
    "intro_chat": (
        "Asking for a short introductory conversation",
        "Ask for a low-pressure 15-minute introductory chat to learn more about their engineering challenges.",
    ),
    "freelance": (
        "Offering freelance development services",
        "Offer focused help shipping engineering features or prototypes based on your relevant project stack, and ask for a quick 15-minute chat.",
    ),
}

BANNED_FILLER_PHRASES = (
    "from scratch",
    "recently",
    "years of experience",
    "align",
    "intrigued",
    "caught my attention",
    "excited",
    "passionate",
    "looking forward",
    "how i can contribute",
    "enthusiasm for",
    "hope this finds you well",
    "hope you are doing well",
    "to whom it may concern",
    "synergy",
    "rockstar",
    "ninja",
    "delve",
    "testament",
    "tapestry",
    "leverage",
    "fast-paced",
    "game-changer",
)


def build_founder_fact_sheet(founder: Founder, startup: Startup) -> dict[str, Any]:
    """Construct verified founder + startup fact sheet dict from DB records."""
    return {
        "founder_name": founder.name,
        "role": founder.role,
        "college": founder.college,
        "past_companies": [c.strip() for c in (founder.past_companies or "").split(",") if c.strip()],
        "skills": filter_skills([s.strip() for s in (founder.skills or "").split(",") if s.strip()]),
        "bio": founder.bio,
        "startup_name": startup.name,
        "domain": startup.domain,
        "sector": startup.sector,
        "stage": startup.stage,
        "city": startup.city,
        "description": startup.description,
        "why_work_here": startup.why_work_here,
    }


def _extract_startup_feature(description: str) -> str:
    desc = (description or "").strip().rstrip(".")
    if not desc:
        return "your product"
    cleaned = re.sub(r"^(?:Builds|Build|Provides|Offers|Creates|Develops|A|An)\s+", "", desc, flags=re.IGNORECASE)
    clause = re.split(r"\s+(?:for|across|powering|with)\s+", cleaned, maxsplit=1)[0].strip()
    words = clause.split()
    if len(words) > 6:
        clause = " ".join(words[:6])
    return clause.strip(",;:") or "your product"


def build_subject_options(founder_facts: dict[str, Any]) -> list[str]:
    """Return 2 specific subject options grounded in what the startup builds."""
    feature = _extract_startup_feature(str(founder_facts.get("description") or ""))
    feature_cap = feature[0].upper() + feature[1:] if feature else "Your product"
    return [
        f"Question about {feature}",
        f"{feature_cap} — quick question",
    ]


def _extract_links(user_facts: dict[str, Any]) -> list[tuple[str, str]]:
    links = user_facts.get("links") if isinstance(user_facts.get("links"), dict) else {}
    pairs = [
        ("Resume", str(user_facts.get("resume_url") or links.get("resume") or "").strip()),
        ("GitHub", str(user_facts.get("github_url") or links.get("github") or "").strip()),
        ("Portfolio", str(user_facts.get("portfolio_url") or links.get("portfolio") or "").strip()),
        ("LinkedIn", str(user_facts.get("linkedin_url") or links.get("linkedin") or "").strip()),
    ]
    return [(label, url) for label, url in pairs if url]


def count_body_words(body: str) -> int:
    """Count words in the email body excluding signature ('Thanks,\\n...') and link lines."""
    lines = body.splitlines()
    kept: list[str] = []
    for ln in lines:
        s = ln.strip()
        if s in {"Thanks,", "Best,", "Best regards,", "Sincerely,", "Thank you,"}:
            break
        if re.match(r"^(?:Resume|GitHub|Portfolio|LinkedIn):\s*https?://", s, re.IGNORECASE):
            continue
        kept.append(ln)
    return len(" ".join(kept).split())


def _has_duplicated_company_in_sentence(text: str, startup_name: str) -> bool:
    clean = startup_name.replace("(Sample)", "").strip()
    if not clean:
        return False
    pat = re.compile(rf"\b{re.escape(clean)}\b", re.IGNORECASE)
    for sentence in re.split(r"[.!?\n]+", text):
        if len(pat.findall(sentence)) >= 2:
            return True
    return False


def _has_grammar_glitch(text: str) -> bool:
    if re.search(r"\bI'm\s+[^,\n]{1,40},\s*holds\b", text, re.IGNORECASE):
        return True
    if re.search(r"\.\s*,|,\s*\.", text):
        return True
    return False


def _resolve_scenario(
    scenario: str,
    user_facts: dict[str, Any],
    founder_facts: dict[str, Any],
) -> str:
    key = (scenario or "auto").strip().lower()
    if key in OUTREACH_SCENARIOS:
        return key
    role = str(user_facts.get("role") or "").lower()
    founder_role = str(founder_facts.get("role") or "").lower()
    if "hiring" in founder_role or "talent" in founder_role or "recruiter" in founder_role:
        return "hiring_manager"
    if "intern" in role or (user_facts.get("college") and not role):
        return "internship"
    if "founder" in founder_role or "ceo" in founder_role or "cto" in founder_role:
        return "founder"
    return "full_time"


def _has_swapped_roles(body: str, user_facts: dict[str, Any], founder_facts: dict[str, Any]) -> bool:
    user_first = str(user_facts.get("name") or "").strip().split()[0].lower() if str(user_facts.get("name") or "").strip() else ""
    founder_first = str(founder_facts.get("founder_name") or "").replace("(Sample)", "").strip().split()[0].lower() if str(founder_facts.get("founder_name") or "").strip() else ""
    head = body.strip()[:120].lower()
    if user_first and re.match(rf"^hi\s+{re.escape(user_first)}\b", head):
        return True
    if founder_first and re.search(rf"\bi(?:'m| am)\s+{re.escape(founder_first)}\b", head):
        return True
    return False


def _find_banned_phrases(text: str, allowed_text: str) -> list[str]:
    low = text.lower()
    allowed_low = allowed_text.lower()
    found: list[str] = []
    for phrase in BANNED_FILLER_PHRASES:
        if phrase in low and phrase not in allowed_low:
            found.append(phrase)
    return found


def _append_signature_and_links(body: str, user_facts: dict[str, Any]) -> str:
    """Ensure clean 'Thanks,\\n<Full Name>' signature and labeled profile links."""
    user_name = str(user_facts.get("name") or "Candidate").strip()
    lines = body.strip().splitlines()
    # Strip any trailing sign-off and URLs so we normalize cleanly
    cleaned_lines: list[str] = []
    for ln in lines:
        s = ln.strip()
        if s in {"Thanks,", "Best,", "Best regards,", "Sincerely,", "Thank you,"}:
            break
        if re.match(r"^(?:Resume|GitHub|Portfolio|LinkedIn):\s*https?://", s, re.IGNORECASE):
            continue
        cleaned_lines.append(ln)

    prose = "\n".join(cleaned_lines).strip()
    signoff_lines = ["Thanks,", user_name]
    for label, url in _extract_links(user_facts):
        signoff_lines.append(f"{label}: {url}")
    return f"{prose}\n\n" + "\n".join(signoff_lines)


def _repair_draft(
    subject: str,
    body: str,
    user_facts: dict[str, Any],
    founder_facts: dict[str, Any],
    unsupported_claims: list[str],
) -> tuple[str, str]:
    """Repair offending phrases/sentences in-place instead of discarding the LLM draft."""
    startup_name = str(founder_facts.get("startup_name") or "").replace("(Sample)", "").strip()
    repaired = body.replace("(Sample)", "")

    # 1. Fix "I'm Name, holds ..." -> "I'm Name, with ..."
    repaired = re.sub(r"(\bI'm\s+[^,\n]{1,40}),\s*holds\b", r"\1, with", repaired, flags=re.IGNORECASE)

    # 2. Remove/replace banned phrases cleanly without leaving dangling clauses
    repaired = re.sub(r"\b(?:directly\s+)?aligns?\s+with\b", "connects to", repaired, flags=re.IGNORECASE)
    repaired = re.sub(r",?\s*\bwhich\s+(?:has\s+)?(?:intrigued|excited)\s+me\b", "", repaired, flags=re.IGNORECASE)
    repaired = re.sub(r"\bI'm\s+excited\s+to\b", "I'd appreciate the chance to", repaired, flags=re.IGNORECASE)
    for phrase in ("from scratch", "recently", "years of experience", "caught my attention", "hope this finds you well", "excited", "intrigued", "passionate"):
        repaired = re.sub(rf"\b{re.escape(phrase)}\b[ ,]*", " ", repaired, flags=re.IGNORECASE)
    repaired = re.sub(r",?\s*\bwhich\s*\.", ".", repaired)

    # 3. Remove any sentence containing an unsupported claim token
    if unsupported_claims:
        bad_tokens: list[str] = []
        for claim in unsupported_claims:
            quoted = re.findall(r"'([^']+)'", claim)
            bad_tokens.extend(quoted if quoted else [claim])
        paragraphs = repaired.split("\n\n")
        kept_paras: list[str] = []
        for para in paragraphs:
            sentences = re.split(r"(?<=[.!?])\s+", para.strip())
            good_sentences = [
                s for s in sentences
                if not any(tok.lower() in s.lower() for tok in bad_tokens if tok)
            ]
            if good_sentences:
                kept_paras.append(" ".join(good_sentences))
        repaired = "\n\n".join(kept_paras)

    # 4. Deduplicate repeated company name inside a single sentence
    if startup_name:
        pat = re.compile(rf"\b{re.escape(startup_name)}(?:'s)?\b", re.IGNORECASE)
        paragraphs = repaired.split("\n\n")
        fixed_paras: list[str] = []
        for para in paragraphs:
            sentences = re.split(r"(?<=[.!?])\s+", para.strip())
            out_s: list[str] = []
            for s in sentences:
                matches = list(pat.finditer(s))
                if len(matches) >= 2:
                    second = matches[1]
                    s = s[: second.start()] + "the team" + s[second.end() :]
                out_s.append(s)
            fixed_paras.append(" ".join(out_s))
        repaired = "\n\n".join(fixed_paras)

    repaired = re.sub(r" {2,}", " ", repaired).strip()
    repaired = _append_signature_and_links(repaired, user_facts)

    # Fix subject if company-only or arrow
    subj = subject.replace("(Sample)", "").strip()
    if not subj or "->" in subj or "enthusiasm for" in subj.lower() or subj.lower() == startup_name.lower():
        subj = build_subject_options(founder_facts)[0]

    return subj, repaired


def _scenario_ask(scenario_key: str, startup_name: str) -> str:
    if scenario_key == "internship":
        return (
            f"If you have a few minutes this week, would you be open to a quick 15-minute chat, "
            f"or could you share whether {startup_name} is taking engineering interns? "
            f"Happy to share more details if helpful."
        )
    if scenario_key == "full_time":
        return (
            f"If you have a few minutes this week, would you be open to a quick 15-minute chat, "
            f"or could you share whether {startup_name} is hiring full-time software engineers? "
            f"Happy to share more details if helpful."
        )
    if scenario_key == "hiring_manager":
        return (
            f"If my background fits what your team needs, would you be open to a quick 15-minute intro call "
            f"about open engineering roles at {startup_name}? Happy to share more details."
        )
    if scenario_key == "referral":
        return (
            f"Would you be open to a quick 10-minute chat about engineering at {startup_name}, "
            f"or pointing me toward the right person if your team is hiring? Happy to share more details."
        )
    if scenario_key == "hiring_post":
        return (
            f"I saw that {startup_name} is growing the team and would appreciate 15 minutes to discuss how my work fits. "
            f"Are you open to a quick chat this week? Happy to share more details."
        )
    if scenario_key == "intro_chat":
        return (
            f"If you have a few minutes this week, would you be open to a short 15-minute introductory chat "
            f"about what {startup_name} is building? Happy to share more details."
        )
    if scenario_key == "freelance":
        return (
            f"If {startup_name} needs extra engineering bandwidth on upcoming product work, would you be open to a quick 15-minute chat? "
            f"Happy to share more details on what I have shipped."
        )
    # Default: founder
    return (
        f"If you have a few minutes this week, would you be open to a quick 15-minute chat, "
        f"or could you share whether {startup_name} takes engineering interns? "
        f"Happy to share more details if helpful."
    )


def _template_draft(
    user_facts: dict[str, Any],
    founder_facts: dict[str, Any],
    scenario: str = "auto",
) -> tuple[str, str]:
    """Grammatically safe Basic draft fallback (110-150 body words, 4 paragraphs + signature + links)."""
    scenario_key = _resolve_scenario(scenario, user_facts, founder_facts)
    founder_full = str(founder_facts.get("founder_name") or "there").replace("(Sample)", "").strip()
    founder_first = founder_full.split()[0] if founder_full else "there"
    startup_name = str(founder_facts.get("startup_name") or "your team").replace("(Sample)", "").strip()
    user_name = str(user_facts.get("name") or "Candidate").strip()
    college = str(user_facts.get("college") or "").strip()
    degree = str(user_facts.get("degree") or "").strip()
    role = str(user_facts.get("role") or "").strip()
    companies = [str(c).strip() for c in (user_facts.get("past_companies") or []) if str(c).strip()]

    # Paragraph 1: greeting + intro
    if degree and college:
        intro = f"Hi {founder_first}, I'm {user_name}, a {degree} student at {college}"
    elif college:
        intro = f"Hi {founder_first}, I'm {user_name} from {college}"
    else:
        intro = f"Hi {founder_first}, I'm {user_name}"

    if role and companies:
        intro += f", currently {role} at {companies[0]}."
    elif role:
        intro += f", currently working as {role}."
    elif companies:
        intro += f", with experience at {companies[0]}."
    else:
        intro += "."

    # Paragraph 2: what the startup builds + specific detail
    desc = str(founder_facts.get("description") or "").strip().rstrip(".")
    why_work = str(founder_facts.get("why_work_here") or "").strip().rstrip(".")
    if desc:
        first_sentence = desc.split(". ")[0].strip().rstrip(".")
        hook = first_sentence[0].lower() + first_sentence[1:] if first_sentence else ""
        if startup_name:
            hook = re.sub(rf"\b{re.escape(startup_name)}(?:'s)?\s+", "", hook, flags=re.IGNORECASE)
        if hook.lower().startswith("build "):
            hook = "builds " + hook[6:]
        elif not re.match(r"^(?:builds|automates|helps|offers|creates|provides|is|runs|tracks|delivers)\b", hook, re.IGNORECASE):
            hook = f"builds {hook}"
        p2 = f"I saw that {startup_name} {hook}."
    else:
        p2 = f"I saw {startup_name}'s product work."

    if why_work:
        detail = why_work[0].lower() + why_work[1:]
        p2 += f" The focus on {detail} stood out to me."

    # Paragraph 3: 1-2 most relevant projects + selected stack + relevance
    company = research_company(founder_facts)
    recipient = research_recipient(founder_facts)
    relevance = match_relevance(user_facts, company, recipient)
    projects, skills = relevance.selected_projects, relevance.selected_skills
    stack_note = f" using {', '.join(skills[:3])}" if skills else ""

    if len(projects) >= 2:
        p3_a = f"I built {projects[0]} and {projects[1]}{stack_note}."
    elif len(projects) == 1:
        p3_a = f"I built {projects[0]}{stack_note} to handle end-to-end product workflows."
    elif skills:
        p3_a = f"I have built production web and backend systems{stack_note}."
    else:
        p3_a = "I have built full-stack software projects focused on reliable workflows."

    sector = str(founder_facts.get("sector") or "").strip()
    if skills and sector:
        p3_b = f"Working with {', '.join(skills[:2])} on real user workflows is directly relevant to building reliable {sector} products."
    elif skills:
        p3_b = f"That hands-on work with {', '.join(skills[:2])} connects directly to shipping reliable product features."
    else:
        p3_b = "That experience shipping reliable software systems connects directly to your product work."
    p3 = f"{p3_a} {p3_b}"

    # Paragraph 4: scenario-adapted small ask
    p4 = _scenario_ask(scenario_key, startup_name)

    body_only = f"{intro}\n\n{p2}\n\n{p3}\n\n{p4}"
    if len(body_only.split()) < 110:
        intro = f"{intro} I enjoy building practical systems and shipping product features end to end."
        body_only = f"{intro}\n\n{p2}\n\n{p3}\n\n{p4}"
    if len(body_only.split()) < 110:
        p4 = f"{p4} I can also walk through any of these projects on a brief call."
        body_only = f"{intro}\n\n{p2}\n\n{p3}\n\n{p4}"

    subject = build_subject_options(founder_facts)[0]
    return subject, _append_signature_and_links(body_only, user_facts)


def _call_llm_draft(
    provider: str,
    user_facts: dict[str, Any],
    founder_facts: dict[str, Any],
    match_reasons: str = "",
    scenario: str = "auto",
    extra_instruction: str = "",
) -> tuple[tuple[str, str] | None, str]:
    clean_user = {**user_facts, "skills": filter_skills(user_facts.get("skills") or [])}
    candidate_name = str(clean_user.get("name") or "Candidate").strip()
    founder_name = str(founder_facts.get("founder_name") or "Founder").replace("(Sample)", "").strip()
    founder_first = founder_name.split()[0] if founder_name else "there"
    founder_role = str(founder_facts.get("role") or "Founder").strip()
    startup_name = str(founder_facts.get("startup_name") or "your team").replace("(Sample)", "").strip()

    scenario_key = _resolve_scenario(scenario, clean_user, founder_facts)
    scenario_label, scenario_guidance = OUTREACH_SCENARIOS[scenario_key]
    company = research_company(founder_facts)
    recipient = research_recipient(founder_facts)
    relevance = match_relevance(clean_user, company, recipient, match_reasons)
    research_brief = format_pipeline_brief(company, recipient, relevance, match_reasons)

    prompt_tpl = _PROMPT_PATH.read_text(encoding="utf-8")
    extra_block = f"\nCORRECTION REQUIRED:\n{extra_instruction}" if extra_instruction else ""
    prompt = (
        prompt_tpl.replace("{candidate_name}", candidate_name)
        .replace("{founder_name}", founder_name)
        .replace("{founder_first}", founder_first)
        .replace("{founder_role}", founder_role)
        .replace("{startup_name}", startup_name)
        .replace("{scenario_label}", scenario_label)
        .replace("{scenario_guidance}", scenario_guidance)
        .replace("{research_brief}", research_brief)
        .replace("{user_facts}", json.dumps(clean_user, ensure_ascii=False))
        .replace("{startup_description}", str(founder_facts.get("description") or ""))
        .replace("{founder_facts}", json.dumps(founder_facts, ensure_ascii=False))
        .replace("{extra_instruction}", extra_block)
    )
    res, reason = generate_json_with_provider(
        provider=provider,
        prompt=prompt,
        system=_SYSTEM_PROMPT,
        temperature=0.3,
        timeout=90.0,
    )
    if not res:
        return None, reason or "empty_response"
    subj = str(res.get("subject") or "").strip()
    body = str(res.get("body") or "").strip()
    if not subj or not body:
        return None, "missing_subject_or_body"
    return (subj, _append_signature_and_links(body, clean_user)), ""


def draft_and_verify_email(
    user_facts: dict[str, Any],
    founder_facts: dict[str, Any],
    match_reasons: str,
    scenario: str = "auto",
) -> dict[str, Any]:
    """Try LLM providers in LLM_PROVIDER_ORDER, run quality/grounding control, then fall back to Basic draft."""
    clean_user = {**user_facts, "skills": filter_skills(user_facts.get("skills") or [])}
    startup_name = str(founder_facts.get("startup_name") or "")
    allowed_text = f"{json.dumps(clean_user)} {json.dumps(founder_facts)}"

    total_attempts = 0
    for provider in get_provider_order():
        if not is_provider_configured(provider):
            logger.info("Skipping unconfigured LLM provider '%s'.", provider)
            continue

        total_attempts += 1
        llm_out, reason = _call_llm_draft(
            provider,
            clean_user,
            founder_facts,
            match_reasons=match_reasons,
            scenario=scenario,
        )
        if llm_out is None:
            logger.warning("Provider '%s' failed (%s); moving to next provider.", provider, reason)
            continue

        subject, body = llm_out
        check = verify_grounding(subject, body, clean_user, founder_facts)
        banned = _find_banned_phrases(f"{subject} {body}", allowed_text)
        dup_company = _has_duplicated_company_in_sentence(body, startup_name)
        glitch = _has_grammar_glitch(body)
        swapped = _has_swapped_roles(body, clean_user, founder_facts)
        misattributed = bool(
            re.search(r"\b(?:you|your team)\s+(?:built|implemented|created|developed)\b[^.\n]*(?:" + "|".join(
                re.escape(p.split(":")[0].strip()) for p in (clean_user.get("projects") or []) if p.strip()
            ) + r")", body, re.IGNORECASE)
        ) if clean_user.get("projects") else False
        words = count_body_words(body)
        bad_length = words < 85 or words > 175

        if not check["passed"] or banned or dup_company or glitch or swapped or misattributed or bad_length:
            total_attempts += 1
            issues = list(check["unsupported_claims"])
            if swapped:
                issues.append(
                    f"Swapped sender/recipient: you MUST start with 'Hi {str(founder_facts.get('founder_name', 'there')).split()[0]}, I'm {clean_user.get('name', 'Candidate')}'"
                )
            if misattributed:
                issues.append("You attributed the candidate's project to the founder; those projects were built by the candidate")
            if banned:
                issues.append(f"Banned AI/filler phrases used: {', '.join(banned)}")
            if dup_company:
                issues.append("Startup name repeated twice in one sentence")
            if glitch:
                issues.append("Grammar/punctuation glitch")
            if bad_length:
                issues.append(f"Body word count ({words}) must be between 110 and 150 words")
            logger.info("Provider '%s' attempt 1 issues (%s); regenerating once.", provider, "; ".join(issues))

            llm_out2, reason2 = _call_llm_draft(
                provider,
                clean_user,
                founder_facts,
                match_reasons=match_reasons,
                scenario=scenario,
                extra_instruction="Revise to fix these quality issues: " + "; ".join(issues),
            )
            if llm_out2 is not None:
                subject, body = llm_out2
                check = verify_grounding(subject, body, clean_user, founder_facts)
                banned = _find_banned_phrases(f"{subject} {body}", allowed_text)
                dup_company = _has_duplicated_company_in_sentence(body, startup_name)
                glitch = _has_grammar_glitch(body)
                swapped = _has_swapped_roles(body, clean_user, founder_facts)
            else:
                logger.warning("Provider '%s' regeneration failed (%s).", provider, reason2)

            if (not swapped) and (not check["passed"] or banned or dup_company or glitch):
                subject, body = _repair_draft(
                    subject, body, clean_user, founder_facts, check["unsupported_claims"]
                )
                check = verify_grounding(subject, body, clean_user, founder_facts)

        if not swapped and check["passed"] and count_body_words(body) >= 40:
            label = PROVIDER_DISPLAY_NAMES.get(provider, provider.title())
            draft_mode = f"AI draft ({label})"
            logger.info(
                "Draft generated: mode=%s words=%d passed=%s",
                draft_mode,
                count_body_words(body),
                check["passed"],
            )
            return {
                "subject": subject,
                "subject_options": build_subject_options(founder_facts),
                "body": body,
                "grounding_passed": check["passed"],
                "startup_claims": check["startup_claims"],
                "candidate_claims": check["candidate_claims"],
                "claims": check["claims"],
                "unsupported_claims": check["unsupported_claims"],
                "notes": check["notes"],
                "attempts": total_attempts,
                "draft_mode": draft_mode,
                "draft_path": "llm",
                "fallback_reason": "",
            }

        logger.warning("Provider '%s' draft failed grounding/quality; moving to next provider.", provider)

    # All configured providers unavailable or failed -> Basic draft template fallback
    subject, body = _template_draft(clean_user, founder_facts, scenario=scenario)
    check = verify_grounding(subject, body, clean_user, founder_facts)
    fallback_reason = "AI model unavailable"
    logger.info(
        "Draft generated: mode=Basic draft: %s words=%d",
        fallback_reason,
        count_body_words(body),
    )
    return {
        "subject": subject,
        "subject_options": build_subject_options(founder_facts),
        "body": body,
        "grounding_passed": check["passed"],
        "startup_claims": check["startup_claims"],
        "candidate_claims": check["candidate_claims"],
        "claims": check["claims"],
        "unsupported_claims": check["unsupported_claims"],
        "notes": check["notes"],
        "attempts": max(1, total_attempts),
        "draft_mode": "Basic draft",
        "draft_path": "template",
        "fallback_reason": fallback_reason,
    }
