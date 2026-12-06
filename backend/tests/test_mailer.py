"""Unit tests for mailer TEST_RECIPIENT lock and SMTP error handling."""

from pathlib import Path
import smtplib
import sys

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.services import mailer  # noqa: E402


def test_mailer_rejects_any_recipient_other_than_test_recipient(monkeypatch) -> None:
    monkeypatch.setenv("TEST_RECIPIENT", "owner@example.com")
    monkeypatch.setenv("EMAIL_PROVIDER", "mailpit")
    get_settings.cache_clear()

    called = False

    class NeverCalledSMTP:
        def __init__(self, *args, **kwargs):
            nonlocal called
            called = True

    monkeypatch.setattr(mailer.smtplib, "SMTP", NeverCalledSMTP)

    with pytest.raises(ValueError, match="locked to TEST_RECIPIENT"):
        mailer.send_test_email(
            subject="Hello",
            body="Test body",
            to_email="real.founder@startup.in",
        )

    assert called is False
    get_settings.cache_clear()


def test_mailer_rejects_missing_test_recipient(monkeypatch) -> None:
    monkeypatch.setenv("TEST_RECIPIENT", "")
    get_settings.cache_clear()

    with pytest.raises(ValueError, match="TEST_RECIPIENT is not set"):
        mailer.send_test_email(subject="Hello", body="Test body")

    get_settings.cache_clear()


def test_mailer_surfaces_clear_smtp_auth_error(monkeypatch) -> None:
    monkeypatch.setenv("TEST_RECIPIENT", "owner@example.com")
    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("SMTP_USER", "owner@gmail.com")
    monkeypatch.setenv("SMTP_PASS", "wrong-pass")
    get_settings.cache_clear()

    class AuthFailSMTP:
        def __init__(self, host, port, timeout=15):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")

    monkeypatch.setattr(mailer.smtplib, "SMTP", AuthFailSMTP)

    with pytest.raises(mailer.MailerDeliveryError, match="SMTP authentication failed"):
        mailer.send_test_email(subject="Hello", body="Test body")

    get_settings.cache_clear()


def test_mailer_attaches_documents_and_keeps_test_recipient_lock(monkeypatch) -> None:
    monkeypatch.setenv("TEST_RECIPIENT", "owner@example.com")
    monkeypatch.setenv("EMAIL_PROVIDER", "mailpit")
    get_settings.cache_clear()

    captured = {}

    class CaptureSMTP:
        def __init__(self, host, port, timeout=15):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def send_message(self, msg):
            captured["msg"] = msg

    monkeypatch.setattr(mailer.smtplib, "SMTP", CaptureSMTP)

    result = mailer.send_test_email(
        subject="Resume attached",
        body="Hi, please find my resume attached.",
        intended_founder_name="Arjun",
        intended_founder_email="arjun@startup.in",
        attachments=[("resume.pdf", b"%PDF-1.4 sample", "application/pdf")],
    )

    msg = captured["msg"]
    assert result == "owner@example.com"
    assert msg["To"] == "owner@example.com"
    attachments = list(msg.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_filename() == "resume.pdf"
    assert attachments[0].get_payload(decode=True) == b"%PDF-1.4 sample"
    get_settings.cache_clear()
