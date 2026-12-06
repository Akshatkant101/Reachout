"""Initial pgvector schema

Revision ID: 0001_initial_pgvector
Revises:
Create Date: 2026-12-06
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision: str = "0001_initial_pgvector"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "startups",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("domain", sa.String(length=200), nullable=False),
        sa.Column("sector", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("stage", sa.String(length=50), nullable=False, server_default=""),
        sa.Column("city", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("why_work_here", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("embedding", Vector(384), nullable=True),
    )

    op.create_table(
        "founders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("startup_id", sa.Integer(), sa.ForeignKey("startups.id"), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("role", sa.String(length=150), nullable=False, server_default=""),
        sa.Column("college", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("past_companies", sa.Text(), nullable=False, server_default=""),
        sa.Column("skills", sa.Text(), nullable=False, server_default=""),
        sa.Column("bio", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("email", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("email_status", sa.String(length=50), nullable=False, server_default="unverified"),
        sa.Column("email_checked_at", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("embedding", Vector(384), nullable=True),
    )
    op.create_index("ix_founders_startup_id", "founders", ["startup_id"])

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("fact_sheet", sa.JSON(), nullable=False),
        sa.Column("embedding", Vector(384), nullable=True),
    )

    op.create_table(
        "matches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("founder_id", sa.Integer(), sa.ForeignKey("founders.id"), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("reasons", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_matches_user_id", "matches", ["user_id"])
    op.create_index("ix_matches_founder_id", "matches", ["founder_id"])

    op.create_table(
        "emails",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id"), nullable=False),
        sa.Column("subject", sa.String(length=300), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("grounding_passed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="draft"),
    )
    op.create_index("ix_emails_match_id", "emails", ["match_id"])

    op.create_table(
        "outreach",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email_id", sa.Integer(), sa.ForeignKey("emails.id"), nullable=False, unique=True),
        sa.Column("stage", sa.String(length=50), nullable=False, server_default="Drafted"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_outreach_email_id", "outreach", ["email_id"])


def downgrade() -> None:
    op.drop_table("outreach")
    op.drop_table("emails")
    op.drop_table("matches")
    op.drop_table("users")
    op.drop_table("founders")
    op.drop_table("startups")
