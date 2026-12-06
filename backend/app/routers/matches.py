"""Match ranking routes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, defer, joinedload

from app.db import get_db
from app.models import Founder, Match, Startup, User
from app.schemas import FounderSummary, MatchItem, StartupSummary
from app.services.matcher import compute_and_store_matches, match_label

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("/{user_id}", response_model=list[MatchItem])
def get_matches(user_id: int, db: Session = Depends(get_db)) -> list[MatchItem]:
    """Return ranked founders with scores and plain-English match reasons."""
    user = db.query(User).options(defer(User.embedding)).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User profile not found.")

    existing = (
        db.query(Match)
        .options(
            joinedload(Match.founder)
            .defer(Founder.embedding)
            .joinedload(Founder.startup)
            .defer(Startup.embedding)
        )
        .filter(Match.user_id == user_id)
        .order_by(Match.score.desc())
        .all()
    )
    if not existing:
        full_user = db.get(User, user_id)
        if full_user:
            compute_and_store_matches(db, full_user)
        existing = (
            db.query(Match)
            .options(
                joinedload(Match.founder)
                .defer(Founder.embedding)
                .joinedload(Founder.startup)
                .defer(Startup.embedding)
            )
            .filter(Match.user_id == user_id)
            .order_by(Match.score.desc())
            .all()
        )

    items: list[MatchItem] = []
    for m in existing:
        f = m.founder
        s = f.startup
        items.append(
            MatchItem(
                id=m.id,
                user_id=m.user_id,
                founder_id=m.founder_id,
                score=m.score,
                label=match_label(m.score),
                reasons=m.reasons,
                founder=FounderSummary(
                    id=f.id,
                    startup_id=f.startup_id,
                    name=f.name,
                    role=f.role,
                    college=f.college,
                    past_companies=f.past_companies,
                    skills=f.skills,
                    bio=f.bio,
                    source_url=f.source_url,
                    email=f.email,
                    email_status=f.email_status or "unverified",
                    email_checked_at=f.email_checked_at,
                    startup=StartupSummary(
                        id=s.id,
                        name=s.name,
                        domain=s.domain,
                        sector=s.sector,
                        stage=s.stage,
                        city=s.city,
                        description=s.description,
                        why_work_here=s.why_work_here,
                        source_url=s.source_url,
                    ),
                ),
            )
        )
    return items

