"""Tests for seed CSV validation and loading in data/build_db.py."""

from pathlib import Path
import sys

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.db as app_db  # noqa: E402
from app.models import Founder, Startup  # noqa: E402
import data.build_db as build_db_mod  # noqa: E402


def test_build_db_rejects_missing_name_or_domain(monkeypatch, tmp_path) -> None:
    db_file = tmp_path / "test_seed.db"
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

    startups_csv = tmp_path / "startups.csv"
    startups_csv.write_text(
        "id,name,domain,sector,stage,city,description,why_work_here,source_url\n"
        "1,ValidStartup,valid.in,AI/ML,Seed,Bengaluru,Desc,Why,https://valid.in\n"
        "2,,missingname.in,AI/ML,Seed,Bengaluru,Desc,Why,https://missingname.in\n"
        "3,BadDomain,nodomain,AI/ML,Seed,Bengaluru,Desc,Why,https://baddomain\n",
        encoding="utf-8",
    )

    founders_csv = tmp_path / "founders.csv"
    founders_csv.write_text(
        "id,startup_id,name,role,college,past_companies,skills,bio,source_url,email,email_status,email_checked_at\n"
        "1,1,Valid Founder,CEO,IIT Delhi,Flipkart,Python,Bio,https://valid.in,v@valid.in,verified,2026-12-06T00:00:00Z\n"
        "2,1,,CTO,IIT Delhi,Flipkart,Python,Bio,https://valid.in,,unverified,\n"
        "3,2,Orphan Founder,CEO,IIT Delhi,Flipkart,Python,Bio,https://missingname.in,,unverified,\n",
        encoding="utf-8",
    )

    summary = build_db_mod.build_database(startups_csv=startups_csv, founders_csv=founders_csv)
    assert summary.loaded_startups == 1
    assert summary.rejected_startups == 2
    assert summary.loaded_founders == 1
    assert summary.rejected_founders == 2

    db = test_session_local()
    try:
        assert db.query(Startup).count() == 1
        assert db.query(Founder).count() == 1
    finally:
        db.close()
        test_engine.dispose()
