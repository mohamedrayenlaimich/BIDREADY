"""add tender analysis and extraction pipeline

Revision ID: f4a91d2c7b10
Revises: e1230a6b93c4
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f4a91d2c7b10"
down_revision: Union[str, None] = "e1230a6b93c4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REQUIREMENT_CATEGORIES = (
    "'eligibility', 'administrative', 'technical', 'financial', 'legal', "
    "'submission', 'evaluation', 'other', 'ELIGIBILITY', 'ADMINISTRATIVE', "
    "'TECHNICAL', 'FINANCIAL', 'LEGAL', 'SUBMISSION', 'EVALUATION'"
)


def _replace_requirement_category_constraint(expression: str) -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("requirements", recreate="always") as batch:
            batch.drop_constraint("ck_requirements_category", type_="check")
            batch.create_check_constraint("ck_requirements_category", f"category IN ({expression})")
    else:
        op.drop_constraint("ck_requirements_category", "requirements", type_="check")
        op.create_check_constraint(
            "ck_requirements_category",
            "requirements",
            f"category IN ({expression})",
        )


def upgrade() -> None:
    op.add_column("requirements", sa.Column("title", sa.String(length=300), nullable=True))
    op.add_column("requirements", sa.Column("confidence", sa.Float(), nullable=True))
    op.add_column("requirements", sa.Column("evidence_excerpt", sa.Text(), nullable=True))
    op.add_column(
        "requirements",
        sa.Column(
            "review_status",
            sa.String(length=20),
            server_default="NEEDS_REVIEW",
            nullable=False,
        ),
    )
    _replace_requirement_category_constraint(REQUIREMENT_CATEGORIES)

    op.create_table(
        "tender_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')",
            name="ck_tender_analyses_status",
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_tender_analyses_org_tender_created",
        "tender_analyses",
        ["organization_id", "tender_id", "created_at"],
    )

    op.create_table(
        "extraction_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')",
            name="ck_extraction_jobs_status",
        ),
        sa.CheckConstraint("attempts >= 0", name="ck_extraction_jobs_attempts"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["analysis_id"], ["tender_analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("analysis_id"),
    )
    op.create_index(
        "uq_extraction_jobs_active_tender",
        "extraction_jobs",
        ["tender_id"],
        unique=True,
        sqlite_where=sa.text("status IN ('PENDING', 'PROCESSING')"),
        postgresql_where=sa.text("status IN ('PENDING', 'PROCESSING')"),
    )
    op.create_index("ix_extraction_jobs_status_created", "extraction_jobs", ["status", "created_at"])

    op.create_table(
        "document_extractions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("source_document_id", sa.Uuid(), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("blocks", sa.JSON(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["analysis_id"], ["tender_analyses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_document_id"], ["tender_documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("analysis_id", "source_document_id", name="uq_extraction_analysis_document"),
    )
    op.create_index(
        "ix_document_extractions_org_document",
        "document_extractions",
        ["organization_id", "source_document_id"],
    )

    op.create_table(
        "requirement_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("requirement_id", sa.Uuid(), nullable=False),
        sa.Column("source_document_id", sa.Uuid(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("section_heading", sa.String(length=500), nullable=True),
        sa.Column("evidence_excerpt", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "page_number IS NULL OR page_number > 0",
            name="ck_requirement_evidence_page",
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["analysis_id"], ["tender_analyses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requirement_id"], ["requirements.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_document_id"], ["tender_documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_requirement_evidence_org_requirement",
        "requirement_evidence",
        ["organization_id", "requirement_id"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    new_categories = bind.execute(
        sa.text(
            "SELECT count(*) FROM requirements "
            "WHERE category IN ('legal', 'submission', 'evaluation', "
            "'LEGAL', 'SUBMISSION', 'EVALUATION')"
        )
    ).scalar_one()
    if new_categories:
        raise RuntimeError(
            "Cannot downgrade while requirements use Phase 4 categories; migrate those records first."
        )

    op.drop_index("ix_requirement_evidence_org_requirement", table_name="requirement_evidence")
    op.drop_table("requirement_evidence")
    op.drop_index("ix_document_extractions_org_document", table_name="document_extractions")
    op.drop_table("document_extractions")
    op.drop_index("ix_extraction_jobs_status_created", table_name="extraction_jobs")
    op.drop_index("uq_extraction_jobs_active_tender", table_name="extraction_jobs")
    op.drop_table("extraction_jobs")
    op.drop_index("ix_tender_analyses_org_tender_created", table_name="tender_analyses")
    op.drop_table("tender_analyses")
    _replace_requirement_category_constraint(
        "'eligibility', 'administrative', 'technical', 'financial', 'other'"
    )
    op.drop_column("requirements", "review_status")
    op.drop_column("requirements", "evidence_excerpt")
    op.drop_column("requirements", "confidence")
    op.drop_column("requirements", "title")
