"""Outreach tracker routes (Drafted / Sent / Replied / Follow-up)."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import Email, Founder, Match, Outreach
from app.schemas import OutreachItem, OutreachUpdateRequest

router = APIRouter(prefix="/outreach", tags=["outreach"])


def _to_outreach_item(record: Outreach) -> OutreachItem:
    email = record.email
    match = email.match
    founder = match.founder
    startup = founder.startup
    return OutreachItem(
        id=record.id,
        email_id=record.email_id,
        match_id=match.id,
        stage=record.stage,
        notes=record.notes,
        updated_at=record.updated_at,
        subject=email.subject,
        email_status=email.status,
        founder_id=founder.id,
        founder_name=founder.name,
        startup_name=startup.name,
        startup_sector=startup.sector,
    )


@router.get("", response_model=list[OutreachItem])
def list_outreach(
    user_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[OutreachItem]:
    """List outreach tracker records, optionally filtered by user_id."""
    query = (
        db.query(Outreach)
        .join(Outreach.email)
        .join(Email.match)
        .options(
            joinedload(Outreach.email)
            .joinedload(Email.match)
            .joinedload(Match.founder)
            .joinedload(Founder.startup)
        )
        .order_by(Outreach.updated_at.desc(), Outreach.id.desc())
    )
    if user_id is not None:
        query = query.filter(Match.user_id == user_id)

    return [_to_outreach_item(row) for row in query.all()]


def _apply_update(db: Session, outreach_id: int, payload: OutreachUpdateRequest) -> OutreachItem:
    record = (
        db.query(Outreach)
        .options(
            joinedload(Outreach.email)
            .joinedload(Email.match)
            .joinedload(Match.founder)
            .joinedload(Founder.startup)
        )
        .filter(Outreach.id == outreach_id)
        .first()
    )
    if not record:
        raise HTTPException(status_code=404, detail="Outreach record not found.")

    record.stage = payload.stage
    if payload.notes is not None:
        record.notes = payload.notes

    db.commit()
    db.refresh(record)
    return _to_outreach_item(record)


@router.patch("", response_model=OutreachItem)
def patch_outreach(
    payload: OutreachUpdateRequest,
    db: Session = Depends(get_db),
) -> OutreachItem:
    """Update outreach tracker stage/notes using body id."""
    if payload.id is None:
        raise HTTPException(status_code=400, detail="Outreach record id is required.")
    return _apply_update(db, payload.id, payload)


@router.patch("/{outreach_id}", response_model=OutreachItem)
def patch_outreach_by_id(
    outreach_id: int,
    payload: OutreachUpdateRequest,
    db: Session = Depends(get_db),
) -> OutreachItem:
    """Update outreach tracker stage/notes by path id."""
    return _apply_update(db, outreach_id, payload)

