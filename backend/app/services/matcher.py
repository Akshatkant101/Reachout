"""Founder matching: 0.6 * SQL pgvector cosine similarity + 0.4 * rule bonuses."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.models import Founder, Match, Startup, User
from app.services.embeddings import cosine_similarity

_CITY_ALIASES = {
    "bangalore": "bengaluru",
    "bengaluru": "bengaluru",
    "new delhi": "delhi ncr",
    "delhi": "delhi ncr",
    "gurgaon": "delhi ncr",
    "gurugram": "delhi ncr",
    "noida": "delhi ncr",
    "delhi ncr": "delhi ncr",
}


def _norm_city(city: str) -> str:
    c = (city or "").strip().lower()
    return _CITY_ALIASES.get(c, c)


def _split_csv_tokens(raw: str) -> list[str]:
    return [item.strip() for item in (raw or "").split(",") if item.strip()]


def score_match(
    user_facts: dict[str, Any],
    user_embedding: list[float] | None,
    founder: Founder,
    startup: Startup,
    precomputed_similarity: float | None = None,
) -> tuple[float, str]:
    """Compute (score, reason_string) using SQL-computed similarity when provided."""
    if precomputed_similarity is not None:
        sim = max(0.0, min(1.0, float(precomputed_similarity)))
    else:
        sim = cosine_similarity(user_embedding, founder.embedding or startup.embedding)

    rule_bonus = 0.0
    reasons: list[str] = []

    # 1. Same college (+0.30)
    u_college = str(user_facts.get("college") or "").strip()
    f_college = (founder.college or "").strip()
    if u_college and f_college:
        if u_college.lower() == f_college.lower() or (
            u_college.lower() in f_college.lower() or f_college.lower() in u_college.lower()
        ):
            rule_bonus += 0.30
            reasons.append(f"Both {f_college} alumni")

    # 2. Shared skills (+0.20 for 1 skill, +0.35 for 2+)
    u_skills = [str(s).strip() for s in (user_facts.get("skills") or []) if str(s).strip()]
    f_skills = _split_csv_tokens(founder.skills)
    f_skill_map = {s.lower(): s for s in f_skills}
    startup_text_low = f"{startup.description} {founder.bio}".lower()

    shared_skills: list[str] = []
    seen_skill_keys: set[str] = set()
    for sk in u_skills:
        low = sk.lower()
        if low in seen_skill_keys:
            continue
        if low in f_skill_map:
            shared_skills.append(f_skill_map[low])
            seen_skill_keys.add(low)
        elif len(low) >= 3 and low in startup_text_low:
            shared_skills.append(sk)
            seen_skill_keys.add(low)

    if shared_skills:
        rule_bonus += 0.35 if len(shared_skills) >= 2 else 0.20
        reasons.append(f"Shared skills: {', '.join(shared_skills[:4])}")

    # 3. Same sector/domain (+0.20)
    u_interests = [str(i).strip().lower() for i in (user_facts.get("interests") or []) if str(i).strip()]
    u_summary_low = str(user_facts.get("summary") or "").lower()
    sector_low = (startup.sector or "").strip().lower()
    if sector_low and (
        any(sector_low in interest or interest in sector_low for interest in u_interests)
        or sector_low in u_summary_low
    ):
        rule_bonus += 0.20
        reasons.append(f"Matches your {startup.sector} interest")

    # 4. Same city (+0.15)
    u_city = str(user_facts.get("city") or "").strip()
    s_city = (startup.city or "").strip()
    if u_city and s_city and _norm_city(u_city) == _norm_city(s_city):
        rule_bonus += 0.15
        reasons.append(f"Both based in {s_city}")

    # 5. Shared past company (+0.15)
    u_companies = {str(c).strip().lower(): str(c).strip() for c in (user_facts.get("past_companies") or []) if str(c).strip()}
    f_companies = {c.lower(): c for c in _split_csv_tokens(founder.past_companies)}
    shared_companies = [f_companies[k] for k in u_companies if k in f_companies]
    if shared_companies:
        rule_bonus += 0.15
        reasons.append(f"Both worked at {', '.join(shared_companies)}")

    capped_bonus = min(1.0, rule_bonus)
    final_score = round(0.6 * sim + 0.4 * capped_bonus, 4)

    if not reasons:
        reasons.append(f"Strong profile alignment with {startup.name} ({startup.sector})")

    return final_score, "; ".join(reasons)


def normalize_scores(raw_scores: list[float]) -> list[float]:
    """Normalize raw match scores to [0.0, 1.0] while preserving zero and relative ordering."""
    if not raw_scores:
        return []
    max_s = max(raw_scores)
    if max_s <= 0.0:
        return [0.0 for _ in raw_scores]
    denom = max(max_s, 0.65)
    return [round(min(1.0, max(0.0, s / denom)), 4) for s in raw_scores]


def match_label(score: float) -> str:
    """Return Strong / Good / Weak label for a normalized [0, 1] match score."""
    if score >= 0.75:
        return "Strong"
    if score >= 0.50:
        return "Good"
    return "Weak"


def _fetch_founders_with_similarity(
    db: Session,
    user_embedding: list[float] | None,
) -> list[tuple[Founder, float | None]]:
    """Use pgvector SQL cosine_distance on PostgreSQL; plain ORM load on SQLite tests."""
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "postgresql" and user_embedding is not None:
        distance_expr = Founder.embedding.cosine_distance(list(user_embedding))
        rows = (
            db.query(Founder, (1.0 - distance_expr).label("similarity"))
            .options(joinedload(Founder.startup))
            .order_by(distance_expr.asc())
            .all()
        )
        return [(founder, float(sim) if sim is not None else 0.0) for founder, sim in rows]

    founders = db.query(Founder).options(joinedload(Founder.startup)).all()
    return [(founder, None) for founder in founders]


def compute_and_store_matches(db: Session, user: User) -> list[Match]:
    """Compute ranked matches for a user, preserving existing matches linked to emails."""
    founders_with_sim = _fetch_founders_with_similarity(db, user.embedding)

    existing_by_founder = {
        m.founder_id: m
        for m in db.query(Match).filter(Match.user_id == user.id).all()
    }

    scored: list[tuple[float, Founder, str]] = []
    for founder, sql_sim in founders_with_sim:
        if not founder.startup:
            continue
        score, reason = score_match(
            user.fact_sheet or {},
            user.embedding,
            founder,
            founder.startup,
            precomputed_similarity=sql_sim,
        )
        scored.append((score, founder, reason))

    scored.sort(key=lambda item: item[0], reverse=True)
    norm_scores = normalize_scores([item[0] for item in scored])

    saved_matches: list[Match] = []
    for norm_score, (_, founder, reason) in zip(norm_scores, scored):
        match = existing_by_founder.get(founder.id)
        if match is None:
            match = Match(
                user_id=user.id,
                founder_id=founder.id,
                score=norm_score,
                reasons=reason,
            )
            db.add(match)
        else:
            match.score = norm_score
            match.reasons = reason
        saved_matches.append(match)

    db.commit()
    return saved_matches
