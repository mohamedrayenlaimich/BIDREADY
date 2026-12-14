"""add organization company details

Revision ID: 8c4f6b2a1d93
Revises: 19173aabc1bf
Create Date: 2026-12-09
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8c4f6b2a1d93"
down_revision: Union[str, None] = "19173aabc1bf"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("legal_identifier", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("industry", sa.String(length=150), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("address", sa.Text(), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("contact_email", sa.String(length=320), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("phone_number", sa.String(length=50), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("organizations", "phone_number")
    op.drop_column("organizations", "contact_email")
    op.drop_column("organizations", "address")
    op.drop_column("organizations", "industry")
    op.drop_column("organizations", "legal_identifier")
