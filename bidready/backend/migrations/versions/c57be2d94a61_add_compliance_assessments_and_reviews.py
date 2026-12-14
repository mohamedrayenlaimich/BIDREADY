"""add compliance assessments, evidence details, and review history

Revision ID: c57be2d94a61
Revises: f4a91d2c7b10
Create Date: 2026-12-13
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c57be2d94a61"
down_revision: Union[str, None] = "f4a91d2c7b10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COMPLIANCE_STATUSES = (
    "'compliant', 'needs_review', 'missing', 'not_applicable', "
    "'SATISFIED', 'MISSING', 'EXPIRED', 'NEEDS_REVIEW', 'NOT_APPLICABLE'"
)


def _replace_compliance_item_constraints() -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("compliance_items", recreate="always") as batch:
            batch.drop_constraint("uq_compliance_tender_requirement", type_="unique")
            batch.drop_constraint("ck_compliance_items_status", type_="check")
            batch.create_foreign_key(
                "fk_compliance_items_assessment",
                "compliance_assessments",
                ["assessment_id"],
                ["id"],
                ondelete="CASCADE",
            )
            batch.create_unique_constraint(
                "uq_compliance_assessment_requirement",
                ["assessment_id", "requirement_id"],
            )
            batch.create_check_constraint(
                "ck_compliance_items_status",
                f"status IN ({COMPLIANCE_STATUSES})",
            )
    else:
        op.drop_constraint(
            "uq_compliance_tender_requirement",
            "compliance_items",
            type_="unique",
        )
        op.drop_constraint(
            "ck_compliance_items_status",
            "compliance_items",
            type_="check",
        )
        op.create_foreign_key(
            "fk_compliance_items_assessment",
            "compliance_items",
            "compliance_assessments",
            ["assessment_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.create_unique_constraint(
            "uq_compliance_assessment_requirement",
            "compliance_items",
            ["assessment_id", "requirement_id"],
        )
        op.create_check_constraint(
            "ck_compliance_items_status",
            "compliance_items",
            f"status IN ({COMPLIANCE_STATUSES})",
        )


def _replace_evidence_match_unique_constraint() -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("evidence_matches", recreate="always") as batch:
            batch.drop_constraint(
                "uq_evidence_requirement_company_document",
                type_="unique",
            )
            batch.alter_column(
                "organization_id",
                existing_type=sa.Uuid(),
                nullable=False,
            )
            batch.create_foreign_key(
                "fk_evidence_matches_organization",
                "organizations",
                ["organization_id"],
                ["id"],
                ondelete="CASCADE",
            )
            batch.create_foreign_key(
                "fk_evidence_matches_assessment",
                "compliance_assessments",
                ["assessment_id"],
                ["id"],
                ondelete="CASCADE",
            )
            batch.create_unique_constraint(
                "uq_evidence_assessment_requirement_document",
                ["assessment_id", "requirement_id", "company_document_id"],
            )
            batch.create_check_constraint(
                "ck_evidence_matches_source_page",
                "source_page IS NULL OR source_page > 0",
            )
    else:
        op.drop_constraint(
            "uq_evidence_requirement_company_document",
            "evidence_matches",
            type_="unique",
        )
        op.alter_column(
            "evidence_matches",
            "organization_id",
            existing_type=sa.Uuid(),
            nullable=False,
        )
        op.create_unique_constraint(
            "uq_evidence_assessment_requirement_document",
            "evidence_matches",
            ["assessment_id", "requirement_id", "company_document_id"],
        )
        op.create_check_constraint(
            "ck_evidence_matches_source_page",
            "evidence_matches",
            "source_page IS NULL OR source_page > 0",
        )
        op.create_foreign_key(
            "fk_evidence_matches_organization",
            "evidence_matches",
            "organizations",
            ["organization_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.create_foreign_key(
            "fk_evidence_matches_assessment",
            "evidence_matches",
            "compliance_assessments",
            ["assessment_id"],
            ["id"],
            ondelete="CASCADE",
        )


def upgrade() -> None:
    op.create_table(
        "compliance_assessments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("assessed_by", sa.Uuid(), nullable=False),
        sa.Column(
            "completed_at",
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
            "status IN ('COMPLETED', 'FAILED')",
            name="ck_compliance_assessments_status",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["assessed_by"],
            ["user_profiles.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_compliance_assessments_org_tender_created",
        "compliance_assessments",
        ["organization_id", "tender_id", "created_at"],
    )

    op.add_column(
        "compliance_items",
        sa.Column("assessment_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "evidence_matches",
        sa.Column("organization_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "evidence_matches",
        sa.Column("assessment_id", sa.Uuid(), nullable=True),
    )
    op.add_column("evidence_matches", sa.Column("source_excerpt", sa.Text(), nullable=True))
    op.add_column("evidence_matches", sa.Column("source_page", sa.Integer(), nullable=True))
    op.add_column("evidence_matches", sa.Column("expires_on", sa.Date(), nullable=True))
    op.execute(
        sa.text(
            "UPDATE evidence_matches AS em "
                "SET organization_id = ("
                "SELECT r.organization_id FROM requirements AS r "
                "WHERE r.id = em.requirement_id"
                ") WHERE organization_id IS NULL"
        )
    )
    _replace_evidence_match_unique_constraint()
    op.create_index(
        "ix_evidence_matches_org_assessment",
        "evidence_matches",
        ["organization_id", "assessment_id"],
    )
    _replace_compliance_item_constraints()
    op.create_index(
        "ix_compliance_items_org_assessment",
        "compliance_items",
        ["organization_id", "assessment_id"],
    )

    op.create_table(
        "compliance_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("requirement_id", sa.Uuid(), nullable=False),
        sa.Column("match_id", sa.Uuid(), nullable=True),
        sa.Column("decision", sa.String(length=30), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=False),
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
            "decision IN ('ACCEPT_MATCH', 'REJECT_MATCH', 'MARK_MISSING', "
            "'CONFIRM_EXPIRED', 'NOT_APPLICABLE', 'ADD_NOTE', 'ASSOCIATE_DOCUMENT')",
            name="ck_compliance_reviews_decision",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["compliance_assessments.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requirement_id"],
            ["requirements.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["evidence_matches.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["user_profiles.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_compliance_reviews_org_assessment_requirement",
        "compliance_reviews",
        ["organization_id", "assessment_id", "requirement_id"],
    )
    op.create_table(
        "compliance_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("generated_by", sa.Uuid(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "generated_at",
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
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["compliance_assessments.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["generated_by"],
            ["user_profiles.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_compliance_reports_org_assessment",
        "compliance_reports",
        ["organization_id", "assessment_id"],
    )


def downgrade() -> None:
    has_phase5_data = op.get_bind().execute(
        sa.text(
            "SELECT "
            "(SELECT COUNT(*) FROM compliance_assessments) + "
            "(SELECT COUNT(*) FROM compliance_reviews) + "
            "(SELECT COUNT(*) FROM compliance_reports) + "
            "(SELECT COUNT(*) FROM compliance_items WHERE assessment_id IS NOT NULL) + "
            "(SELECT COUNT(*) FROM evidence_matches WHERE assessment_id IS NOT NULL)"
        )
    ).scalar_one()
    if has_phase5_data:
        raise RuntimeError(
            "Refusing to downgrade while Phase 5 compliance data exists; "
            "export or explicitly remove that data first."
        )
    op.drop_index("ix_compliance_reports_org_assessment", table_name="compliance_reports")
    op.drop_table("compliance_reports")
    op.drop_index(
        "ix_compliance_reviews_org_assessment_requirement",
        table_name="compliance_reviews",
    )
    op.drop_table("compliance_reviews")
    op.drop_index("ix_compliance_items_org_assessment", table_name="compliance_items")
    op.drop_index(
        "ix_evidence_matches_org_assessment",
        table_name="evidence_matches",
    )
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint(
            "fk_evidence_matches_assessment",
            "evidence_matches",
            type_="foreignkey",
        )
        op.drop_constraint(
            "fk_evidence_matches_organization",
            "evidence_matches",
            type_="foreignkey",
        )
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("evidence_matches", recreate="always") as batch:
            batch.drop_constraint(
                "fk_evidence_matches_assessment",
                type_="foreignkey",
            )
            batch.drop_constraint(
                "fk_evidence_matches_organization",
                type_="foreignkey",
            )
            batch.drop_constraint(
                "uq_evidence_assessment_requirement_document",
                type_="unique",
            )
            batch.drop_constraint(
                "ck_evidence_matches_source_page",
                type_="check",
            )
            batch.alter_column(
                "organization_id",
                existing_type=sa.Uuid(),
                nullable=True,
            )
            batch.create_unique_constraint(
                "uq_evidence_requirement_company_document",
                ["requirement_id", "company_document_id"],
            )
    else:
        op.drop_constraint(
            "uq_evidence_assessment_requirement_document",
            "evidence_matches",
            type_="unique",
        )
        op.drop_constraint(
            "ck_evidence_matches_source_page",
            "evidence_matches",
            type_="check",
        )
        op.alter_column(
            "evidence_matches",
            "organization_id",
            existing_type=sa.Uuid(),
            nullable=True,
        )
        op.create_unique_constraint(
            "uq_evidence_requirement_company_document",
            "evidence_matches",
            ["requirement_id", "company_document_id"],
        )
    op.drop_column("evidence_matches", "expires_on")
    op.drop_column("evidence_matches", "source_page")
    op.drop_column("evidence_matches", "source_excerpt")
    op.drop_column("evidence_matches", "assessment_id")
    op.drop_column("evidence_matches", "organization_id")
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("compliance_items", recreate="always") as batch:
            batch.drop_constraint(
                "fk_compliance_items_assessment",
                type_="foreignkey",
            )
            batch.drop_constraint(
                "uq_compliance_assessment_requirement",
                type_="unique",
            )
            batch.drop_constraint("ck_compliance_items_status", type_="check")
            batch.drop_column("assessment_id")
            batch.create_unique_constraint(
                "uq_compliance_tender_requirement",
                ["tender_id", "requirement_id"],
            )
            batch.create_check_constraint(
                "ck_compliance_items_status",
                "status IN ('compliant', 'needs_review', 'missing', 'not_applicable')",
            )
    else:
        op.drop_constraint(
            "fk_compliance_items_assessment",
            "compliance_items",
            type_="foreignkey",
        )
        op.drop_constraint(
            "uq_compliance_assessment_requirement",
            "compliance_items",
            type_="unique",
        )
        op.drop_constraint(
            "ck_compliance_items_status",
            "compliance_items",
            type_="check",
        )
        op.drop_column("compliance_items", "assessment_id")
        op.create_unique_constraint(
            "uq_compliance_tender_requirement",
            "compliance_items",
            ["tender_id", "requirement_id"],
        )
        op.create_check_constraint(
            "ck_compliance_items_status",
            "compliance_items",
            "status IN ('compliant', 'needs_review', 'missing', 'not_applicable')",
        )
    op.drop_index(
        "ix_compliance_assessments_org_tender_created",
        table_name="compliance_assessments",
    )
    op.drop_table("compliance_assessments")
