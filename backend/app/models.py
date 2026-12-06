"""SQLAlchemy 2 ORM models with pgvector(384) embeddings."""

from datetime import datetime, timezone
from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

EMBEDDING_TYPE = Vector(384).with_variant(JSON, "sqlite")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Startup(Base):
    __tablename__ = "startups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    domain: Mapped[str] = mapped_column(String(200), nullable=False)
    sector: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    stage: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    why_work_here: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    embedding: Mapped[list[float] | None] = mapped_column(EMBEDDING_TYPE, nullable=True)

    founders: Mapped[list["Founder"]] = relationship("Founder", back_populates="startup")


class Founder(Base):
    __tablename__ = "founders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    startup_id: Mapped[int] = mapped_column(ForeignKey("startups.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(150), nullable=False, default="")
    college: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    past_companies: Mapped[str] = mapped_column(Text, nullable=False, default="")
    skills: Mapped[str] = mapped_column(Text, nullable=False, default="")
    bio: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    email_status: Mapped[str] = mapped_column(String(50), nullable=False, default="unverified")
    email_checked_at: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    embedding: Mapped[list[float] | None] = mapped_column(EMBEDDING_TYPE, nullable=True)

    startup: Mapped["Startup"] = relationship("Startup", back_populates="founders")
    matches: Mapped[list["Match"]] = relationship("Match", back_populates="founder")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    fact_sheet: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    resume_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    github_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    portfolio_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    linkedin_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    embedding: Mapped[list[float] | None] = mapped_column(EMBEDDING_TYPE, nullable=True)

    matches: Mapped[list["Match"]] = relationship("Match", back_populates="user")


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    founder_id: Mapped[int] = mapped_column(ForeignKey("founders.id"), nullable=False, index=True)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    reasons: Mapped[str] = mapped_column(Text, nullable=False, default="")

    user: Mapped["User"] = relationship("User", back_populates="matches")
    founder: Mapped["Founder"] = relationship("Founder", back_populates="matches")
    emails: Mapped[list["Email"]] = relationship("Email", back_populates="match")


class Email(Base):
    __tablename__ = "emails"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    grounding_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="draft")

    match: Mapped["Match"] = relationship("Match", back_populates="emails")
    outreach: Mapped["Outreach | None"] = relationship("Outreach", back_populates="email", uselist=False)


class Outreach(Base):
    __tablename__ = "outreach"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email_id: Mapped[int] = mapped_column(ForeignKey("emails.id"), nullable=False, unique=True, index=True)
    stage: Mapped[str] = mapped_column(String(50), nullable=False, default="Drafted")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    email: Mapped["Email"] = relationship("Email", back_populates="outreach")
