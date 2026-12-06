"""Profile routes: CV PDF upload and fact-sheet editing."""

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.db import get_db
from app.models import User
from app.schemas import FactSheet, ProfileResponse, ProfileUpdateRequest
from app.services.cv_parser import (
    fact_sheet_to_text,
    normalize_fact_sheet,
    parse_cv_pdf,
)
from app.services.embeddings import embed_text
from app.services.matcher import compute_and_store_matches

router = APIRouter(prefix="/profile", tags=["profile"])


def _sync_user_links(user: User, facts: dict) -> None:
    links = facts.get("links") if isinstance(facts.get("links"), dict) else {}
    user.resume_url = str(facts.get("resume_url") or links.get("resume") or user.resume_url or "").strip()
    user.github_url = str(facts.get("github_url") or links.get("github") or user.github_url or "").strip()
    user.portfolio_url = str(facts.get("portfolio_url") or links.get("portfolio") or user.portfolio_url or "").strip()
    user.linkedin_url = str(facts.get("linkedin_url") or links.get("linkedin") or user.linkedin_url or "").strip()
    facts["resume_url"] = user.resume_url
    facts["github_url"] = user.github_url
    facts["portfolio_url"] = user.portfolio_url
    facts["linkedin_url"] = user.linkedin_url
    facts["links"] = {
        "resume": user.resume_url,
        "github": user.github_url,
        "portfolio": user.portfolio_url,
        "linkedin": user.linkedin_url,
    }


@router.post("", response_model=ProfileResponse)
def create_profile(
    payload: ProfileUpdateRequest,
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Create a user profile directly from manual answers/fact sheet (no PDF required)."""
    facts = normalize_fact_sheet(payload.fact_sheet.model_dump())
    facts["inferred_fields"] = []
    user_name = (payload.name or facts["name"] or "Candidate").strip()
    facts["name"] = user_name
    embedding = embed_text(fact_sheet_to_text(facts))

    user = User(name=user_name, fact_sheet=facts, embedding=embedding)
    _sync_user_links(user, facts)
    user.fact_sheet = facts
    db.add(user)
    db.commit()
    db.refresh(user)

    compute_and_store_matches(db, user)

    return ProfileResponse(id=user.id, name=user.name, fact_sheet=FactSheet(**user.fact_sheet))


@router.post("/upload", response_model=ProfileResponse)
def upload_cv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Upload a PDF CV, extract structured facts, save user profile, and compute matches."""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")

    file.file.seek(0)
    pdf_bytes = file.file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")

    try:
        _, raw_facts = parse_cv_pdf(pdf_bytes)
    except Exception as exc:
        logger.exception("Failed to parse uploaded CV '%s'", file.filename)
        raise HTTPException(status_code=400, detail=f"Could not read PDF: {exc}") from exc

    facts = normalize_fact_sheet(raw_facts)
    user_name = facts["name"] or "Candidate"
    embedding = embed_text(fact_sheet_to_text(facts))

    user = User(name=user_name, fact_sheet=facts, embedding=embedding)
    _sync_user_links(user, facts)
    user.fact_sheet = facts
    db.add(user)
    db.commit()
    db.refresh(user)

    compute_and_store_matches(db, user)

    return ProfileResponse(id=user.id, name=user.name, fact_sheet=FactSheet(**user.fact_sheet))


@router.get("/{user_id}", response_model=ProfileResponse)
def get_profile(user_id: int, db: Session = Depends(get_db)) -> ProfileResponse:
    """Fetch a stored user profile and fact sheet."""
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return ProfileResponse(
        id=user.id,
        name=user.name,
        fact_sheet=FactSheet(**normalize_fact_sheet(user.fact_sheet or {})),
    )


@router.put("/{user_id}", response_model=ProfileResponse)
def update_profile(
    user_id: int,
    payload: ProfileUpdateRequest,
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Update a user's editable fact sheet, re-embed, and refresh matches."""
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Profile not found.")

    facts = normalize_fact_sheet(payload.fact_sheet.model_dump())
    facts["inferred_fields"] = []
    user.name = (payload.name or facts["name"] or user.name or "Candidate").strip()
    facts["name"] = user.name
    _sync_user_links(user, facts)
    user.fact_sheet = facts
    user.embedding = embed_text(fact_sheet_to_text(facts))

    db.commit()
    db.refresh(user)

    compute_and_store_matches(db, user)

    return ProfileResponse(id=user.id, name=user.name, fact_sheet=FactSheet(**user.fact_sheet))

