"""Pydantic request and response schemas for Reachout API."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class FactSheet(BaseModel):
    name: str = ""
    college: str = ""
    degree: str = ""
    role: str = ""
    city: str = ""
    skills: list[str] = Field(default_factory=list)
    past_companies: list[str] = Field(default_factory=list)
    projects: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    summary: str = ""
    links: dict[str, str] = Field(default_factory=dict)
    resume_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""
    linkedin_url: str = ""
    inferred_fields: list[str] = Field(default_factory=list)


class ProfileResponse(BaseModel):
    id: int
    name: str
    fact_sheet: FactSheet


class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    fact_sheet: FactSheet


class StartupSummary(BaseModel):
    id: int
    name: str
    domain: str
    sector: str
    stage: str
    city: str
    description: str
    why_work_here: str
    source_url: str = ""


class FounderSummary(BaseModel):
    id: int
    startup_id: int
    name: str
    role: str
    college: str
    past_companies: str
    skills: str
    bio: str
    source_url: str = ""
    email: str = ""
    email_status: str = "unverified"
    email_checked_at: str = ""
    startup: StartupSummary


class MatchItem(BaseModel):
    id: int
    user_id: int
    founder_id: int
    score: float
    label: str = "Weak"
    reasons: str
    founder: FounderSummary


class DraftEmailRequest(BaseModel):
    match_id: int | None = None
    user_id: int | None = None
    founder_id: int | None = None
    scenario: str = "auto"


class UpdateEmailRequest(BaseModel):
    subject: str
    body: str


class ClaimCheck(BaseModel):
    claim: str
    supported: bool


class EmailResponse(BaseModel):
    id: int
    match_id: int
    subject: str
    subject_options: list[str] = Field(default_factory=list)
    body: str
    grounding_passed: bool
    status: str
    startup_claims: list[ClaimCheck] = Field(default_factory=list)
    candidate_claims: list[ClaimCheck] = Field(default_factory=list)
    claims: list[ClaimCheck] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    attempts: int = 1
    draft_mode: str = "AI draft"
    draft_path: str = "llm"
    fallback_reason: str = ""
    founder_name: str = ""
    startup_name: str = ""


class SendEmailResponse(BaseModel):
    id: int
    status: str
    sent_to: str
    outreach_stage: str


OutreachStage = Literal["Drafted", "Sent", "Replied", "Follow-up"]


class OutreachUpdateRequest(BaseModel):
    id: int | None = None
    stage: OutreachStage
    notes: str | None = None


class OutreachItem(BaseModel):
    id: int
    email_id: int
    match_id: int
    stage: str
    notes: str
    updated_at: datetime
    subject: str
    email_status: str
    founder_id: int
    founder_name: str
    startup_name: str
    startup_sector: str

