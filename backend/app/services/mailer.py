"""SMTP mailer strictly locked to TEST_RECIPIENT from .env."""

from __future__ import annotations

from email.message import EmailMessage
import smtplib

from email_validator import EmailNotValidError, validate_email

from app.config import get_settings


class MailerDeliveryError(RuntimeError):
    """Raised when SMTP or Mailpit delivery fails with a user-facing reason."""


def send_test_email(
    subject: str,
    body: str,
    intended_founder_name: str = "",
    intended_founder_email: str = "",
    to_email: str | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None,
) -> str:
    """Send an email strictly to TEST_RECIPIENT. Rejects any other recipient."""
    settings = get_settings()
    recipient = settings.test_recipient

    if not recipient:
        raise ValueError("TEST_RECIPIENT is not set in .env. Refusing to send.")

    try:
        validated = validate_email(recipient, check_deliverability=False)
        safe_recipient = validated.normalized
    except EmailNotValidError as exc:
        raise ValueError(f"TEST_RECIPIENT '{recipient}' is not a valid email address: {exc}") from exc

    if to_email is not None and to_email.strip().lower() != safe_recipient.lower():
        raise ValueError(
            f"Refusing to send to '{to_email}': all outgoing sends are locked to TEST_RECIPIENT ({safe_recipient})."
        )

    msg = EmailMessage()
    sender = settings.smtp_user.strip() if settings.smtp_user.strip() else safe_recipient
    msg["From"] = sender
    msg["To"] = safe_recipient
    msg["Subject"] = f"[TEST] {subject}"

    header_note = ""
    if intended_founder_name or intended_founder_email:
        header_note = (
            f"[Reachout Test Mode — Locked to TEST_RECIPIENT ({safe_recipient})]\n"
            f"[Simulated target: {intended_founder_name} <{intended_founder_email}>]\n\n"
        )
    msg.set_content(f"{header_note}{body}")

    for filename, data, content_type in attachments or []:
        if not data:
            continue
        if content_type and "/" in content_type:
            maintype, subtype = content_type.split("/", 1)
        else:
            maintype, subtype = "application", "octet-stream"
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)

    if settings.email_provider == "mailpit":
        try:
            with smtplib.SMTP(settings.mailpit_host, settings.mailpit_port, timeout=10) as smtp:
                smtp.send_message(msg)
        except (OSError, TimeoutError, smtplib.SMTPException) as exc:
            raise MailerDeliveryError(
                f"Could not reach Mailpit at {settings.mailpit_host}:{settings.mailpit_port} ({exc}). "
                "Start Mailpit with `docker compose up mailpit` or switch EMAIL_PROVIDER=smtp."
            ) from exc
    else:
        if not settings.smtp_user or not settings.smtp_pass:
            raise ValueError("SMTP_USER and SMTP_PASS must be set in .env when EMAIL_PROVIDER=smtp.")
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                smtp.starttls()
                smtp.login(settings.smtp_user, settings.smtp_pass)
                smtp.send_message(msg)
        except smtplib.SMTPAuthenticationError as exc:
            raise MailerDeliveryError(
                "SMTP authentication failed: verify SMTP_USER and your Gmail App Password in .env."
            ) from exc
        except (OSError, TimeoutError) as exc:
            raise MailerDeliveryError(
                f"Network error connecting to SMTP server {settings.smtp_host}:{settings.smtp_port} ({exc})."
            ) from exc
        except smtplib.SMTPException as exc:
            raise MailerDeliveryError(f"SMTP delivery error: {exc}") from exc

    return safe_recipient
