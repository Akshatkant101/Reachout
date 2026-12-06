"""CLI tool to populate email, email_status, and email_checked_at in founders_seed.csv without sending any mail."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
import sys
import time

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.email_finder import find_and_verify_email  # noqa: E402


def run_finder(
    founders_csv: Path,
    startups_csv: Path,
    delay: float = 1.5,
    probe_smtp: bool = True,
    limit: int | None = None,
) -> dict[str, int]:
    """Verify/fill founder emails in CSV with a polite delay between probes."""
    with startups_csv.open("r", encoding="utf-8") as f:
        startup_domains = {
            (r.get("id") or "").strip(): (r.get("domain") or "").strip()
            for r in csv.DictReader(f)
        }

    with founders_csv.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    for col in ("email", "email_status", "email_checked_at"):
        if col not in fieldnames:
            fieldnames.append(col)

    counts = {"verified": 0, "likely": 0, "unverified": 0, "skipped": 0}
    processed = 0

    for idx, row in enumerate(rows):
        if limit is not None and processed >= limit:
            counts["skipped"] += 1
            continue

        domain = startup_domains.get((row.get("startup_id") or "").strip(), "")
        if not domain:
            counts["skipped"] += 1
            continue

        result = find_and_verify_email(
            full_name=row.get("name", ""),
            domain=domain,
            known_email=row.get("email", ""),
            probe_smtp=probe_smtp,
        )
        row["email"] = result["email"]
        row["email_status"] = result["status"]
        row["email_checked_at"] = result["checked_at"]
        counts[result["status"]] += 1
        processed += 1

        if delay > 0 and idx < len(rows) - 1:
            time.sleep(delay)

    with founders_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Find and verify founder emails in CSV (non-sending).")
    parser.add_argument("--founders", type=Path, default=ROOT_DIR / "data" / "founders_seed.csv")
    parser.add_argument("--startups", type=Path, default=ROOT_DIR / "data" / "startups_seed.csv")
    parser.add_argument("--delay", type=float, default=1.5, help="Seconds to wait between probes")
    parser.add_argument("--no-smtp", action="store_true", help="Skip SMTP RCPT probe (MX + syntax only)")
    parser.add_argument("--limit", type=int, default=None, help="Max rows to process")
    args = parser.parse_args()

    counts = run_finder(
        founders_csv=args.founders,
        startups_csv=args.startups,
        delay=args.delay,
        probe_smtp=not args.no_smtp,
        limit=args.limit,
    )
    print(f"Email finder complete: {counts}")


if __name__ == "__main__":
    main()
