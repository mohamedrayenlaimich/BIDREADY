from __future__ import annotations

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.database.base import Base, TimestampMixin


class ComplianceItem(TimestampMixin, Base):
    __tablename__ = "compliance_items"
    __table_args__ = (
        UniqueConstraint(
            "assessment_id",
            "requirement_id",
            name="uq_compliance_assessment_requirement",
        ),
        CheckConstraint(
            "status IN ('compliant', 'needs_review', 'missing', 'not_applicable', "
            "'SATISFIED', 'MISSING', 'EXPIRED', 'NEEDS_REVIEW', 'NOT_APPLICABLE')",
            name="ck_compliance_items_status",
        ),
        Index("ix_compliance_items_org_assessment", "organization_id", "assessment_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tender_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    requirement_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("requirements.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assessment_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("compliance_assessments.id", ondelete="CASCADE"),
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="NEEDS_REVIEW")
    notes: Mapped[str | None] = mapped_column(Text)

    organization: Mapped[Organization] = relationship(back_populates="compliance_items")
    tender: Mapped[Tender] = relationship(back_populates="compliance_items")
    requirement: Mapped[Requirement] = relationship(back_populates="compliance_items")


class ComplianceAssessment(TimestampMixin, Base):
    __tablename__ = "compliance_assessments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('COMPLETED', 'FAILED')",
            name="ck_compliance_assessments_status",
        ),
        Index(
            "ix_compliance_assessments_org_tender_created",
            "organization_id",
            "tender_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    tender_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenders.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="COMPLETED")
    warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    assessed_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ComplianceReview(TimestampMixin, Base):
    __tablename__ = "compliance_reviews"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('ACCEPT_MATCH', 'REJECT_MATCH', 'MARK_MISSING', "
            "'CONFIRM_EXPIRED', 'NOT_APPLICABLE', 'ADD_NOTE', 'ASSOCIATE_DOCUMENT')",
            name="ck_compliance_reviews_decision",
        ),
        Index(
            "ix_compliance_reviews_org_assessment_requirement",
            "organization_id",
            "assessment_id",
            "requirement_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("compliance_assessments.id", ondelete="CASCADE"),
        nullable=False,
    )
    requirement_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("requirements.id", ondelete="CASCADE"),
        nullable=False,
    )
    match_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evidence_matches.id", ondelete="SET NULL"),
    )
    decision: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ComplianceReport(TimestampMixin, Base):
    __tablename__ = "compliance_reports"
    __table_args__ = (
        Index("ix_compliance_reports_org_assessment", "organization_id", "assessment_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("compliance_assessments.id", ondelete="CASCADE"),
        nullable=False,
    )
    generated_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


from app.models.organization import Organization
from app.models.tender import Requirement, Tender
from app.models.evidence import EvidenceMatch

RequirementEvidenceMatch = EvidenceMatch
