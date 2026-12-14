"""add tender and document metadata

Revision ID: e1230a6b93c4
Revises: 8c4f6b2a1d93
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e1230a6b93c4"
down_revision: Union[str, None] = "8c4f6b2a1d93"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENDER_STATUSES = (
    "'draft', 'under_review', 'in_progress', 'ready', 'submitted', "
    "'archived', 'active', 'awarded', 'lost'"
)
LEGACY_TENDER_STATUSES = "'draft', 'active', 'submitted', 'awarded', 'lost', 'archived'"
NEW_TENDER_STATUSES = ("under_review", "in_progress", "ready")


def _replace_tender_status_constraint(expression: str) -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("tenders", recreate="always") as batch:
            batch.drop_constraint("ck_tenders_status", type_="check")
            batch.create_check_constraint(
                "ck_tenders_status",
                f"status IN ({expression})",
            )
    else:
        op.drop_constraint("ck_tenders_status", "tenders", type_="check")
        op.create_check_constraint(
            "ck_tenders_status",
            "tenders",
            f"status IN ({expression})",
        )


def upgrade() -> None:
    op.add_column("tenders", sa.Column("published_on", sa.Date(), nullable=True))
    op.add_column(
        "tenders",
        sa.Column("estimated_budget", sa.Numeric(15, 2), nullable=True),
    )
    op.add_column(
        "tenders",
        sa.Column("currency", sa.String(length=3), server_default="TND", nullable=False),
    )
    op.add_column("tenders", sa.Column("source_url", sa.String(length=2048), nullable=True))
    op.add_column("tender_documents", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("company_documents", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("company_documents", sa.Column("issued_on", sa.Date(), nullable=True))
    _replace_tender_status_constraint(TENDER_STATUSES)

    op.create_index(
        "ix_tenders_org_status_deadline",
        "tenders",
        ["organization_id", "status", "submission_deadline"],
    )
    op.create_index(
        "ix_tender_documents_org_created",
        "tender_documents",
        ["organization_id", "created_at"],
    )
    op.create_index(
        "ix_company_documents_org_expiry",
        "company_documents",
        ["organization_id", "expires_on"],
    )
    op.create_index(
        "ix_company_documents_org_created",
        "company_documents",
        ["organization_id", "created_at"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    existing_new_statuses = bind.execute(
        sa.text(
            "SELECT count(*) FROM tenders "
            "WHERE status IN ('under_review', 'in_progress', 'ready')"
        )
    ).scalar_one()
    if existing_new_statuses:
        raise RuntimeError(
            "Cannot downgrade while tenders use Phase 3 statuses; migrate those records first."
        )

    op.drop_index("ix_company_documents_org_created", table_name="company_documents")
    op.drop_index("ix_company_documents_org_expiry", table_name="company_documents")
    op.drop_index("ix_tender_documents_org_created", table_name="tender_documents")
    op.drop_index("ix_tenders_org_status_deadline", table_name="tenders")
    _replace_tender_status_constraint(LEGACY_TENDER_STATUSES)
    op.drop_column("company_documents", "issued_on")
    op.drop_column("company_documents", "description")
    op.drop_column("tender_documents", "description")
    op.drop_column("tenders", "source_url")
    op.drop_column("tenders", "currency")
    op.drop_column("tenders", "estimated_budget")
    op.drop_column("tenders", "published_on")
