"""Load startups_seed.csv and founders_seed.csv, validate rows, compute embeddings, and populate PostgreSQL + pgvector."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import SessionLocal, init_db  # noqa: E402
from app.models import Founder, Startup  # noqa: E402
from app.services.embeddings import embed_texts  # noqa: E402

VALID_EMAIL_STATUSES = {"verified", "likely", "unverified"}


@dataclass
class BuildSummary:
    loaded_startups: int
    loaded_founders: int
    rejected_startups: int
    rejected_founders: int


def _is_valid_domain(domain: str) -> bool:
    d = domain.strip()
    return bool(d) and "." in d and " " not in d and "/" not in d


def _startup_text(row: dict[str, str]) -> str:
    return (
        f"{row.get('name', '')} ({row.get('sector', '')}, {row.get('stage', '')}, {row.get('city', '')}). "
        f"{row.get('description', '')} Why work here: {row.get('why_work_here', '')}"
    )


def _founder_text(row: dict[str, str], startup_row: dict[str, str] | None) -> str:
    startup_part = ""
    if startup_row:
        startup_part = (
            f" Startup: {startup_row.get('name', '')} in {startup_row.get('sector', '')} "
            f"({startup_row.get('city', '')}). {startup_row.get('description', '')}"
        )
    return (
        f"{row.get('name', '')}, {row.get('role', '')}. College: {row.get('college', '')}. "
        f"Past companies: {row.get('past_companies', '')}. Skills: {row.get('skills', '')}. "
        f"Bio: {row.get('bio', '')}.{startup_part}"
    )


def build_database(
    startups_csv: Path | None = None,
    founders_csv: Path | None = None,
) -> BuildSummary:
    """Validate seed CSVs, embed records, and upsert into the database."""
    init_db()

    startups_path = startups_csv or (ROOT_DIR / "data" / "startups_seed.csv")
    founders_path = founders_csv or (ROOT_DIR / "data" / "founders_seed.csv")

    with startups_path.open("r", encoding="utf-8") as f:
        raw_startups = list(csv.DictReader(f))
    with founders_path.open("r", encoding="utf-8") as f:
        raw_founders = list(csv.DictReader(f))

    valid_startups: list[dict[str, str]] = []
    rejected_startups = 0
    for idx, row in enumerate(raw_startups, start=1):
        name = (row.get("name") or "").strip()
        domain = (row.get("domain") or "").strip()
        if not name or not _is_valid_domain(domain):
            rejected_startups += 1
            print(f"[build_db] Rejected startup row #{idx}: missing/invalid name or domain ({name!r}, {domain!r})")
            continue
        valid_startups.append(row)

    startup_by_id = {int(r["id"]): r for r in valid_startups if (r.get("id") or "").strip().isdigit()}

    valid_founders: list[dict[str, str]] = []
    rejected_founders = 0
    for idx, row in enumerate(raw_founders, start=1):
        name = (row.get("name") or "").strip()
        sid_raw = (row.get("startup_id") or "").strip()
        if not name or not sid_raw.isdigit() or int(sid_raw) not in startup_by_id:
            rejected_founders += 1
            print(f"[build_db] Rejected founder row #{idx}: missing name or unknown startup_id ({name!r}, {sid_raw!r})")
            continue
        valid_founders.append(row)

    startup_embeddings = embed_texts([_startup_text(r) for r in valid_startups])
    founder_embeddings = embed_texts(
        [_founder_text(r, startup_by_id.get(int(r["startup_id"]))) for r in valid_founders]
    )

    db = SessionLocal()
    try:
        for row, emb in zip(valid_startups, startup_embeddings):
            sid = int(row["id"])
            startup = db.get(Startup, sid)
            if startup is None:
                startup = Startup(id=sid)
                db.add(startup)
            startup.name = (row.get("name") or "").strip()
            startup.domain = (row.get("domain") or "").strip()
            startup.sector = (row.get("sector") or "").strip()
            startup.stage = (row.get("stage") or "").strip()
            startup.city = (row.get("city") or "").strip()
            startup.description = (row.get("description") or "").strip()
            startup.why_work_here = (row.get("why_work_here") or "").strip()
            startup.source_url = (row.get("source_url") or "").strip()
            startup.embedding = emb

        db.flush()

        for row, emb in zip(valid_founders, founder_embeddings):
            fid = int(row["id"])
            founder = db.get(Founder, fid)
            if founder is None:
                founder = Founder(id=fid)
                db.add(founder)
            status = (row.get("email_status") or "unverified").strip().lower()
            if status not in VALID_EMAIL_STATUSES:
                status = "unverified"

            founder.startup_id = int(row["startup_id"])
            founder.name = (row.get("name") or "").strip()
            founder.role = (row.get("role") or "").strip()
            founder.college = (row.get("college") or "").strip()
            founder.past_companies = (row.get("past_companies") or "").strip()
            founder.skills = (row.get("skills") or "").strip()
            founder.bio = (row.get("bio") or "").strip()
            founder.source_url = (row.get("source_url") or "").strip()
            founder.email = (row.get("email") or "").strip()
            founder.email_status = status
            founder.email_checked_at = (row.get("email_checked_at") or "").strip()
            founder.embedding = emb

        db.commit()
    finally:
        db.close()

    return BuildSummary(
        loaded_startups=len(valid_startups),
        loaded_founders=len(valid_founders),
        rejected_startups=rejected_startups,
        rejected_founders=rejected_founders,
    )


if __name__ == "__main__":
    summary = build_database()
    print(
        f"Loaded {summary.loaded_startups} startups and {summary.loaded_founders} founders "
        f"(rejected {summary.rejected_startups} startups, {summary.rejected_founders} founders)."
    )
