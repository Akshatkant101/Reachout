"""Add user link columns

Revision ID: 0002_add_user_links
Revises: 0001_initial_pgvector
Create Date: 2026-12-06
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_add_user_links"
down_revision: Union[str, None] = "0001_initial_pgvector"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("resume_url", sa.String(length=500), nullable=False, server_default=""))
    op.add_column("users", sa.Column("github_url", sa.String(length=500), nullable=False, server_default=""))
    op.add_column("users", sa.Column("portfolio_url", sa.String(length=500), nullable=False, server_default=""))
    op.add_column("users", sa.Column("linkedin_url", sa.String(length=500), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("users", "linkedin_url")
    op.drop_column("users", "portfolio_url")
    op.drop_column("users", "github_url")
    op.drop_column("users", "resume_url")
