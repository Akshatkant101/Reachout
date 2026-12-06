"""Founder profile routes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import Founder
from app.schemas import FounderSummary, StartupSummary

router = APIRouter(prefix="/founders", tags=["founders"])


@router.get("/{founder_id}", response_model=FounderSummary)
def get_founder(founder_id: int, db: Session = Depends(get_db)) -> FounderSummary:
    """Get founder profile along with their startup details."""
    founder = (
        db.query(Founder)
        .options(joinedload(Founder.startup))
        .filter(Founder.id == founder_id)
        .first()
    )
    if not founder or not founder.startup:
        raise HTTPException(status_code=404, detail="Founder not found.")

    s = founder.startup
    return FounderSummary(
        id=founder.id,
        startup_id=founder.startup_id,
        name=founder.name,
        role=founder.role,
        college=founder.college,
        past_companies=founder.past_companies,
        skills=founder.skills,
        bio=founder.bio,
        source_url=founder.source_url,
        email=founder.email,
        email_status=founder.email_status,
        email_checked_at=founder.email_checked_at,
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
    )

