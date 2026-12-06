"""End-to-end backend flow test covering upload -> match -> founder -> draft -> send -> tracker."""

from io import BytesIO
from pathlib import Path
import sys

from fastapi import UploadFile
import pymupdf
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
import app.db as app_db  # noqa: E402
from app.routers.emails import create_draft, send_email, update_email  # noqa: E402
from app.routers.founders import get_founder  # noqa: E402
from app.routers.matches import get_matches  # noqa: E402
from app.routers.outreach import list_outreach, patch_outreach  # noqa: E402
from app.routers.profile import update_profile, upload_cv  # noqa: E402
from app.schemas import (  # noqa: E402
    DraftEmailRequest,
    OutreachUpdateRequest,
    ProfileUpdateRequest,
    UpdateEmailRequest,
)
from app.services import grounding, llm, mailer  # noqa: E402
import data.build_db as build_db_mod  # noqa: E402


def _make_sample_cv_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    text = (
        "Ananya Verma\n"
        "Bengaluru, India\n"
        "Education\n"
        "B.Tech CSE, IIT Roorkee\n"
        "Experience\n"
        "Software Intern at Flipkart\n"
        "Skills\n"
        "Python, FastAPI, LLM agents, RAG, React, Docker\n"
        "Projects\n"
        "- Built an open-source RAG evaluation tool for AI/ML teams\n"
    )
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_full_end_to_end_flow(monkeypatch, tmp_path) -> None:
    db_file = tmp_path / "test_reachout.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("TEST_RECIPIENT", "dev-tester@example.com")
    monkeypatch.setenv("EMAIL_PROVIDER", "mailpit")
    get_settings.cache_clear()

    test_engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    test_session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, future=True)
    monkeypatch.setattr(app_db, "engine", test_engine)
    monkeypatch.setattr(app_db, "SessionLocal", test_session_local)
    monkeypatch.setattr(build_db_mod, "SessionLocal", test_session_local)
    monkeypatch.setattr(build_db_mod, "init_db", lambda: app_db.Base.metadata.create_all(bind=test_engine))
    build_db_mod.build_database()

    # Keep LLM offline for deterministic speed
    monkeypatch.setattr(llm, "is_ollama_available", lambda: False)
    monkeypatch.setattr(grounding, "generate_json", lambda *args, **kwargs: None)

    sent_messages: list[tuple[str, str, str]] = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=10):
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def send_message(self, msg):
            sent_messages.append((msg["To"], msg["Subject"], msg.get_content()))

    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)

    db = test_session_local()
    try:
        # 1. Upload CV
        upload_file = UploadFile(filename="cv.pdf", file=BytesIO(_make_sample_cv_pdf()))
        profile = upload_cv(file=upload_file, db=db)
        user_id = profile.id
        assert profile.fact_sheet.college == "IIT Roorkee"
        assert "Python" in profile.fact_sheet.skills

        # 2. Edit fact sheet
        facts = profile.fact_sheet.model_copy(update={"city": "Bengaluru"})
        updated_profile = update_profile(
            user_id=user_id,
            payload=ProfileUpdateRequest(name="Ananya Verma", fact_sheet=facts),
            db=db,
        )
        assert updated_profile.fact_sheet.city == "Bengaluru"

        # 3. Get ranked matches
        matches = get_matches(user_id=user_id, db=db)
        assert len(matches) == 62
        top_match = matches[0]
        assert top_match.score > 0
        assert top_match.reasons

        # 4. View founder profile
        founder = get_founder(founder_id=top_match.founder_id, db=db)
        assert founder.startup.name

        # 5. Draft email + verify grounding
        draft = create_draft(payload=DraftEmailRequest(match_id=top_match.id), db=db)
        assert draft.grounding_passed is True
        email_id = draft.id

        # 6. Edit draft
        edited = update_email(
            email_id=email_id,
            payload=UpdateEmailRequest(
                subject=draft.subject,
                body=draft.body + "\n\nLooking forward to chatting.",
            ),
            db=db,
        )
        assert edited.grounding_passed is True

        # 6b. Verify sending is blocked if user edits in an unsupported claim
        bad_edit = update_email(
            email_id=email_id,
            payload=UpdateEmailRequest(
                subject=draft.subject,
                body=draft.body + "\n\nCongrats on raising $50M from Sequoia!",
            ),
            db=db,
        )
        assert bad_edit.grounding_passed is False
        assert any(not c.supported for c in bad_edit.claims)

        import pytest
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as exc_info:
            send_email(email_id=email_id, db=db)
        assert exc_info.value.status_code == 400
        assert "Send blocked" in exc_info.value.detail

        # Restore grounded body before sending
        edited = update_email(
            email_id=email_id,
            payload=UpdateEmailRequest(
                subject=draft.subject,
                body=draft.body,
            ),
            db=db,
        )
        assert edited.grounding_passed is True

        # 7. Test-send locked to TEST_RECIPIENT
        send_data = send_email(email_id=email_id, db=db)
        assert send_data.sent_to == "dev-tester@example.com"
        assert send_data.outreach_stage == "Sent"
        assert len(sent_messages) == 1
        assert sent_messages[0][0] == "dev-tester@example.com"

        # 8. Outreach tracker list + update
        items = list_outreach(user_id=user_id, db=db)
        assert len(items) == 1
        assert items[0].stage == "Sent"

        patched = patch_outreach(
            payload=OutreachUpdateRequest(
                id=items[0].id,
                stage="Replied",
                notes="Founder asked for a call",
            ),
            db=db,
        )
        assert patched.stage == "Replied"
        assert patched.notes == "Founder asked for a call"
    finally:
        db.close()
        test_engine.dispose()
        get_settings.cache_clear()
