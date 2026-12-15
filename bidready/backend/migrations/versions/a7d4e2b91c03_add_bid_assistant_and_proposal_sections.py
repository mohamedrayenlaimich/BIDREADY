"""add bid assistant responses, evidence links, reviews, and proposal sections

Revision ID: a7d4e2b91c03
Revises: c57be2d94a61
Create Date: 2026-12-14
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a7d4e2b91c03"
down_revision: Union[str, None] = "c57be2d94a61"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "bid_responses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("requirement_id", sa.Uuid(), nullable=False),
        sa.Column("draft_text", sa.Text(), nullable=True),
        sa.Column("generation_status", sa.String(length=40), nullable=False),
        sa.Column("review_status", sa.String(length=30), nullable=False),
        sa.Column("missing_information", sa.JSON(), nullable=False),
        sa.Column("ai_provider", sa.String(length=60), nullable=False),
        sa.Column("ai_model", sa.String(length=120), nullable=True),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False),
        sa.Column("generated_by", sa.Uuid(), nullable=False),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "generation_status IN ('COMPLETED', 'GENERATING', 'INSUFFICIENT_INFORMATION', "
            "'MISSING_COMPANY_INFORMATION', 'NEEDS_HUMAN_INPUT', 'FAILED')",
            name="ck_bid_responses_generation_status",
        ),
        sa.CheckConstraint(
            "review_status IN ('DRAFT', 'GENERATING', 'NEEDS_INPUT', 'NEEDS_REVIEW', "
            "'APPROVED', 'REJECTED')",
            name="ck_bid_responses_review_status",
        ),
        sa.ForeignKeyConstraint(["generated_by"], ["user_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requirement_id"], ["requirements.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["user_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tender_id",
            "requirement_id",
            name="uq_bid_responses_tender_requirement",
        ),
    )
    op.create_index(
        "ix_bid_responses_org_tender",
        "bid_responses",
        ["organization_id", "tender_id"],
    )

    op.create_table(
        "response_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("bid_response_id", sa.Uuid(), nullable=False),
        sa.Column("company_document_id", sa.Uuid(), nullable=True),
        sa.Column("evidence_match_id", sa.Uuid(), nullable=True),
        sa.Column("source_kind", sa.String(length=40), nullable=False),
        sa.Column("document_name", sa.String(length=300), nullable=True),
        sa.Column("source_excerpt", sa.Text(), nullable=True),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_kind IN ('organization_profile', 'accepted_evidence', "
            "'company_document', 'compliance_review')",
            name="ck_response_evidence_source_kind",
        ),
        sa.CheckConstraint(
            "source_page IS NULL OR source_page > 0",
            name="ck_response_evidence_source_page",
        ),
        sa.ForeignKeyConstraint(["bid_response_id"], ["bid_responses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_document_id"], ["company_documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["evidence_match_id"], ["evidence_matches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_response_evidence_org_response",
        "response_evidence",
        ["organization_id", "bid_response_id"],
    )

    op.create_table(
        "bid_response_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("bid_response_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=30), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('GENERATED', 'EDITED', 'APPROVED', 'REJECTED')",
            name="ck_bid_response_reviews_action",
        ),
        sa.ForeignKeyConstraint(["bid_response_id"], ["bid_responses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["user_profiles.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_bid_response_reviews_org_response",
        "bid_response_reviews",
        ["organization_id", "bid_response_id"],
    )

    op.create_table(
        "proposal_sections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("section_key", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("missing_information", sa.JSON(), nullable=False),
        sa.Column("source_document_ids", sa.JSON(), nullable=False),
        sa.Column("source_response_ids", sa.JSON(), nullable=False),
        sa.Column("ai_provider", sa.String(length=60), nullable=False),
        sa.Column("ai_model", sa.String(length=120), nullable=True),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('POPULATED', 'INCOMPLETE', 'NEEDS_INPUT', 'NEEDS_REVIEW', "
            "'APPROVED', 'REJECTED')",
            name="ck_proposal_sections_status",
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["user_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tender_id",
            "section_key",
            name="uq_proposal_sections_tender_key",
        ),
    )
    op.create_index(
        "ix_proposal_sections_org_tender",
        "proposal_sections",
        ["organization_id", "tender_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_proposal_sections_org_tender", table_name="proposal_sections")
    op.drop_table("proposal_sections")
    op.drop_index("ix_bid_response_reviews_org_response", table_name="bid_response_reviews")
    op.drop_table("bid_response_reviews")
    op.drop_index("ix_response_evidence_org_response", table_name="response_evidence")
    op.drop_table("response_evidence")
    op.drop_index("ix_bid_responses_org_tender", table_name="bid_responses")
    op.drop_table("bid_responses")
