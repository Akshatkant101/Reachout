"""Founder email pattern generation and non-sending verification (syntax, MX, SMTP RCPT + catch-all)."""

from __future__ import annotations

from datetime import datetime, timezone
import re
import smtplib
from typing import Any

import dns.exception
import dns.resolver
from email_validator import EmailNotValidError, validate_email

_HONORIFICS = {"dr", "mr", "ms", "mrs", "prof"}


def _clean_name_parts(full_name: str) -> list[str]:
    cleaned = re.sub(r"\([^)]*\)", "", full_name or "")
    tokens = re.findall(r"[a-zA-Z]+", cleaned.lower())
    return [t for t in tokens if t not in _HONORIFICS]


def generate_candidates(full_name: str, domain: str) -> list[str]:
    """Generate common founder email patterns from full name and company domain."""
    dom = (domain or "").strip().lower().lstrip("@")
    if not dom or "." not in dom:
        return []

    parts = _clean_name_parts(full_name)
    if not parts:
        return []

    first = parts[0]
    last = parts[-1] if len(parts) > 1 else ""

    raw_candidates = [f"{first}@{dom}"]
    if last:
        raw_candidates.extend(
            [
                f"{first}.{last}@{dom}",
                f"{first[0]}.{last}@{dom}",
                f"{first}_{last}@{dom}",
            ]
        )

    seen: set[str] = set()
    unique: list[str] = []
    for cand in raw_candidates:
        if cand not in seen:
            seen.add(cand)
            unique.append(cand)
    return unique


def check_syntax(email: str) -> bool:
    """Validate email syntax without network deliverability checks."""
    if not email or not email.strip():
        return False
    try:
        validate_email(email.strip(), check_deliverability=False)
        return True
    except EmailNotValidError:
        return False


def lookup_mx(domain: str, timeout: float = 3.0) -> list[str]:
    """Resolve MX records for a domain sorted by priority. Returns [] on failure/timeout."""
    dom = (domain or "").strip().lower()
    if not dom or "." not in dom:
        return []
    try:
        resolver = dns.resolver.Resolver()
        resolver.lifetime = timeout
        answers = resolver.resolve(dom, "MX")
        records = sorted(
            ((int(rdata.preference), str(rdata.exchange).rstrip(".")) for rdata in answers),
            key=lambda item: item[0],
        )
        return [host for _, host in records if host]
    except (dns.exception.DNSException, OSError, TimeoutError):
        return []


def probe_smtp_rcpt(email: str, mx_host: str, timeout: float = 4.0) -> tuple[bool | None, str]:
    """Probe SMTP RCPT TO without sending any message body. Returns (accepted|rejected|None, reason)."""
    if not mx_host or not check_syntax(email):
        return None, "invalid_input"
    try:
        with smtplib.SMTP(mx_host, 25, timeout=timeout) as smtp:
            smtp.helo("reachout.local")
            smtp.mail("probe@reachout.local")
            code, _ = smtp.rcpt(email)
            try:
                smtp.quit()
            except Exception:
                pass
        if code in (250, 251):
            return True, "accepted"
        if code >= 500:
            return False, f"rejected_{code}"
        return None, f"inconclusive_{code}"
    except (OSError, TimeoutError, smtplib.SMTPException):
        return None, "blocked_or_timeout"


def detect_catch_all(domain: str, mx_host: str, timeout: float = 4.0) -> bool | None:
    """Probe a nonexistent address to detect catch-all domains."""
    fake_addr = f"reachout-catchall-check-9f3a2c@{domain.strip().lower()}"
    accepted, _ = probe_smtp_rcpt(fake_addr, mx_host, timeout=timeout)
    return accepted


def find_and_verify_email(
    full_name: str,
    domain: str,
    known_email: str = "",
    probe_smtp: bool = True,
    timeout: float = 4.0,
) -> dict[str, Any]:
    """Generate and verify founder email candidates; safely returns unverified when blocked."""
    checked_at = datetime.now(timezone.utc).isoformat()
    candidates = generate_candidates(full_name, domain)
    known = known_email.strip()
    known_valid = check_syntax(known)

    probe_list: list[str] = []
    if known_valid:
        probe_list.append(known)
    for cand in candidates:
        if cand not in probe_list and check_syntax(cand):
            probe_list.append(cand)

    mx_hosts = lookup_mx(domain, timeout=timeout)
    if not mx_hosts:
        return {
            "email": known if known_valid else (candidates[0] if candidates else ""),
            "status": "unverified",
            "checked_at": checked_at,
            "mx_found": False,
            "catch_all": None,
            "candidates": candidates,
        }

    if not probe_smtp:
        return {
            "email": known if known_valid else (candidates[0] if candidates else ""),
            "status": "likely" if known_valid else "unverified",
            "checked_at": checked_at,
            "mx_found": True,
            "catch_all": None,
            "candidates": candidates,
        }

    mx_host = mx_hosts[0]
    catch_all = detect_catch_all(domain, mx_host, timeout=timeout)
    if catch_all is True:
        return {
            "email": known if known_valid else (candidates[0] if candidates else ""),
            "status": "likely",
            "checked_at": checked_at,
            "mx_found": True,
            "catch_all": True,
            "candidates": candidates,
        }

    if catch_all is None:
        return {
            "email": known if known_valid else (candidates[0] if candidates else ""),
            "status": "unverified",
            "checked_at": checked_at,
            "mx_found": True,
            "catch_all": None,
            "candidates": candidates,
        }

    # Non-catch-all domain: probe candidates safely
    for cand in probe_list:
        accepted, _ = probe_smtp_rcpt(cand, mx_host, timeout=timeout)
        if accepted is True:
            return {
                "email": cand,
                "status": "verified",
                "checked_at": checked_at,
                "mx_found": True,
                "catch_all": False,
                "candidates": candidates,
            }
        if accepted is None:
            return {
                "email": known if known_valid else cand,
                "status": "unverified",
                "checked_at": checked_at,
                "mx_found": True,
                "catch_all": False,
                "candidates": candidates,
            }

    return {
        "email": known if known_valid else (candidates[0] if candidates else ""),
        "status": "unverified",
        "checked_at": checked_at,
        "mx_found": True,
        "catch_all": False,
        "candidates": candidates,
    }
