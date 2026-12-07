"""Email drafting, editing, grounding check, and test-send routes."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import Email, Founder, Match, Outreach, User
from app.schemas import (
    ClaimCheck,
    DraftEmailRequest,
    EmailResponse,
    SendEmailResponse,
    UpdateEmailRequest,
)
from app.services.drafter import (
    build_founder_fact_sheet,
    build_subject_options,
    draft_and_verify_email,
)
from app.services.grounding import verify_grounding
from app.services.mailer import MailerDeliveryError, send_test_email
from app.services.matcher import score_match

router = APIRouter(prefix="/emails", tags=["emails"])


def _to_email_response(
    email: Email,
    startup_claims: list[dict] | None = None,
    candidate_claims: list[dict] | None = None,
    claims: list[dict] | None = None,
    subject_options: list[str] | None = None,
    unsupported_claims: list[str] | None = None,
    attempts: int = 1,
    draft_mode: str = "AI draft",
    draft_path: str = "llm",
    fallback_reason: str = "",
) -> EmailResponse:
    founder = email.match.founder if email.match else None
    startup = founder.startup if founder else None
    if subject_options is None and founder and startup:
        subject_options = build_subject_options(build_founder_fact_sheet(founder, startup))
    return EmailResponse(
        id=email.id,
        match_id=email.match_id,
        subject=email.subject,
        subject_options=subject_options or [email.subject],
        body=email.body,
        grounding_passed=email.grounding_passed,
        status=email.status,
        startup_claims=[ClaimCheck(**c) for c in (startup_claims or [])],
        candidate_claims=[ClaimCheck(**c) for c in (candidate_claims or [])],
        claims=[ClaimCheck(**c) for c in (claims or [])],
        unsupported_claims=unsupported_claims or [],
        attempts=attempts,
        draft_mode=draft_mode,
        draft_path=draft_path,
        fallback_reason=fallback_reason,
        founder_name=founder.name if founder else "",
        startup_name=startup.name if startup else "",
    )


@router.post("/draft", response_model=EmailResponse)
def create_draft(
    payload: DraftEmailRequest,
    db: Session = Depends(get_db),
) -> EmailResponse:
    """Generate and ground-check a cold-email draft for a match."""
    match: Match | None = None
    if payload.match_id is not None:
        match = (
            db.query(Match)
            .options(
                joinedload(Match.user),
                joinedload(Match.founder).joinedload(Founder.startup),
            )
            .filter(Match.id == payload.match_id)
            .first()
        )
    elif payload.user_id is not None and payload.founder_id is not None:
        match = (
            db.query(Match)
            .options(
                joinedload(Match.user),
                joinedload(Match.founder).joinedload(Founder.startup),
            )
            .filter(Match.user_id == payload.user_id, Match.founder_id == payload.founder_id)
            .first()
        )
        if match is None:
            user = db.get(User, payload.user_id)
            founder = (
                db.query(Founder)
                .options(joinedload(Founder.startup))
                .filter(Founder.id == payload.founder_id)
                .first()
            )
            if user and founder and founder.startup:
                score, reasons = score_match(user.fact_sheet or {}, user.embedding, founder, founder.startup)
                match = Match(user_id=user.id, founder_id=founder.id, score=score, reasons=reasons)
                db.add(match)
                db.commit()
                db.refresh(match)
                match = (
                    db.query(Match)
                    .options(
                        joinedload(Match.user),
                        joinedload(Match.founder).joinedload(Founder.startup),
                    )
                    .filter(Match.id == match.id)
                    .first()
                )

    if not match or not match.user or not match.founder or not match.founder.startup:
        raise HTTPException(status_code=404, detail="Match not found.")

    user_facts = match.user.fact_sheet or {}
    founder_facts = build_founder_fact_sheet(match.founder, match.founder.startup)
    result = draft_and_verify_email(
        user_facts,
        founder_facts,
        match.reasons,
        scenario=payload.scenario,
    )

    email = Email(
        match_id=match.id,
        subject=result["subject"],
        body=result["body"],
        grounding_passed=bool(result["grounding_passed"]),
        status="draft",
    )
    db.add(email)
    db.flush()

    outreach = Outreach(email_id=email.id, stage="Drafted", notes="")
    db.add(outreach)
    db.commit()
    db.refresh(email)

    return _to_email_response(
        email,
        startup_claims=result["startup_claims"],
        candidate_claims=result["candidate_claims"],
        claims=result["claims"],
        subject_options=result["subject_options"],
        unsupported_claims=result["unsupported_claims"],
        attempts=result["attempts"],
        draft_mode=result["draft_mode"],
        draft_path=result.get("draft_path", "llm"),
        fallback_reason=result.get("fallback_reason", ""),
    )


@router.get("/{email_id}", response_model=EmailResponse)
def get_email(email_id: int, db: Session = Depends(get_db)) -> EmailResponse:
    """Get a drafted or sent email by ID with live claim checks."""
    email = (
        db.query(Email)
        .options(
            joinedload(Email.match).joinedload(Match.user),
            joinedload(Email.match).joinedload(Match.founder).joinedload(Founder.startup),
        )
        .filter(Email.id == email_id)
        .first()
    )
    if not email:
        raise HTTPException(status_code=404, detail="Email not found.")

    user_facts = email.match.user.fact_sheet or {}
    founder_facts = build_founder_fact_sheet(email.match.founder, email.match.founder.startup)
    check = verify_grounding(email.subject, email.body, user_facts, founder_facts)
    return _to_email_response(
        email,
        startup_claims=check["startup_claims"],
        candidate_claims=check["candidate_claims"],
        claims=check["claims"],
        unsupported_claims=check["unsupported_claims"],
    )


@router.put("/{email_id}", response_model=EmailResponse)
def update_email(
    email_id: int,
    payload: UpdateEmailRequest,
    db: Session = Depends(get_db),
) -> EmailResponse:
    """Save user edits to an email draft and re-run grounding verification."""
    email = (
        db.query(Email)
        .options(
            joinedload(Email.match).joinedload(Match.user),
            joinedload(Email.match).joinedload(Match.founder).joinedload(Founder.startup),
        )
        .filter(Email.id == email_id)
        .first()
    )
    if not email:
        raise HTTPException(status_code=404, detail="Email not found.")

    email.subject = payload.subject.strip()
    email.body = payload.body.strip()

    user_facts = email.match.user.fact_sheet or {}
    founder_facts = build_founder_fact_sheet(email.match.founder, email.match.founder.startup)
    check = verify_grounding(email.subject, email.body, user_facts, founder_facts)
    email.grounding_passed = bool(check["passed"])

    db.commit()
    db.refresh(email)

    return _to_email_response(
        email,
        startup_claims=check["startup_claims"],
        candidate_claims=check["candidate_claims"],
        claims=check["claims"],
        unsupported_claims=check["unsupported_claims"],
    )


MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024


@router.post("/{email_id}/send", response_model=SendEmailResponse)
def send_email(
    email_id: int,
    files: list[UploadFile] | None = File(default=None),
    db: Session = Depends(get_db),
) -> SendEmailResponse:
    """Test-send the email (with optional attachments) strictly to TEST_RECIPIENT; blocks if grounding fails."""
    email = (
        db.query(Email)
        .options(
            joinedload(Email.match).joinedload(Match.user),
            joinedload(Email.match).joinedload(Match.founder).joinedload(Founder.startup),
            joinedload(Email.outreach),
        )
        .filter(Email.id == email_id)
        .first()
    )
    if not email:
        raise HTTPException(status_code=404, detail="Email not found.")

    user_facts = email.match.user.fact_sheet or {}
    founder_facts = build_founder_fact_sheet(email.match.founder, email.match.founder.startup)
    check = verify_grounding(email.subject, email.body, user_facts, founder_facts)
    if not check["passed"]:
        email.grounding_passed = False
        db.commit()
        raise HTTPException(
            status_code=400,
            detail="Send blocked: email contains unsupported claims ("
            + "; ".join(check["unsupported_claims"])
            + "). Edit or regenerate the draft first.",
        )

    attachments: list[tuple[str, bytes, str]] = []
    if isinstance(files, list):
        if len(files) > 5:
            raise HTTPException(status_code=400, detail="You can attach at most 5 files.")
        for upload in files:
            data = upload.file.read()
            if len(data) > MAX_ATTACHMENT_BYTES:
                raise HTTPException(
                    status_code=400,
                    detail=f"Attachment '{upload.filename}' exceeds the 10 MB limit.",
                )
            if data:
                attachments.append(
                    (
                        upload.filename or "attachment",
                        data,
                        upload.content_type or "application/octet-stream",
                    )
                )

    founder = email.match.founder if email.match else None
    try:
        sent_to = send_test_email(
            subject=email.subject,
            body=email.body,
            intended_founder_name=founder.name if founder else "",
            intended_founder_email=founder.email if founder else "",
            attachments=attachments,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MailerDeliveryError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"SMTP send failed: {exc}") from exc

    email.status = "sent"
    if email.outreach:
        email.outreach.stage = "Sent"
    else:
        db.add(Outreach(email_id=email.id, stage="Sent", notes=""))

    db.commit()
    return SendEmailResponse(
        id=email.id,
        status=email.status,
        sent_to=sent_to,
        outreach_stage="Sent",
    )

