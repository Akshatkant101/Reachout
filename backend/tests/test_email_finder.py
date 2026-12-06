"""Unit tests for founder email pattern generation and non-sending verification."""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import email_finder  # noqa: E402


def test_generate_candidates_and_syntax() -> None:
    cands = email_finder.generate_candidates("Dr. Kavya Reddy (Sample)", "vaidyalink.example")
    assert cands == [
        "kavya@vaidyalink.example",
        "kavya.reddy@vaidyalink.example",
        "k.reddy@vaidyalink.example",
        "kavya_reddy@vaidyalink.example",
    ]
    assert all(email_finder.check_syntax(c) for c in cands)
    assert email_finder.check_syntax("not-an-email") is False


def test_email_finder_verified_when_non_catch_all_accepts(monkeypatch) -> None:
    monkeypatch.setattr(email_finder, "lookup_mx", lambda domain, timeout=3.0: ["mx.example.com"])
    monkeypatch.setattr(email_finder, "detect_catch_all", lambda domain, mx, timeout=4.0: False)
    monkeypatch.setattr(
        email_finder,
        "probe_smtp_rcpt",
        lambda email, mx, timeout=4.0: (email == "aarav@kinetiq.in", "accepted" if email == "aarav@kinetiq.in" else "rejected"),
    )

    res = email_finder.find_and_verify_email("Aarav Sharma", "kinetiq.in")
    assert res["status"] == "verified"
    assert res["email"] == "aarav@kinetiq.in"
    assert res["mx_found"] is True
    assert res["catch_all"] is False


def test_email_finder_catch_all_returns_likely(monkeypatch) -> None:
    monkeypatch.setattr(email_finder, "lookup_mx", lambda domain, timeout=3.0: ["mx.example.com"])
    monkeypatch.setattr(email_finder, "detect_catch_all", lambda domain, mx, timeout=4.0: True)

    res = email_finder.find_and_verify_email("Aarav Sharma", "kinetiq.in")
    assert res["status"] == "likely"
    assert res["catch_all"] is True


def test_email_finder_blocked_or_timeout_returns_unverified(monkeypatch) -> None:
    monkeypatch.setattr(email_finder, "lookup_mx", lambda domain, timeout=3.0: ["mx.example.com"])
    monkeypatch.setattr(email_finder, "detect_catch_all", lambda domain, mx, timeout=4.0: None)

    res = email_finder.find_and_verify_email("Aarav Sharma", "kinetiq.in")
    assert res["status"] == "unverified"
    assert res["catch_all"] is None
