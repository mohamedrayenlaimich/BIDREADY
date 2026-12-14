from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.database.base import Base, TimestampMixin


class Tender(TimestampMixin, Base):
    __tablename__ = "tenders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'under_review', 'in_progress', 'ready', 'submitted', "
            "'archived', 'active', 'awarded', 'lost')",
            name="ck_tenders_status",
        ),
        CheckConstraint(
            "estimated_budget IS NULL OR estimated_budget >= 0",
            name="ck_tenders_estimated_budget_nonnegative",
        ),
        Index("ix_tenders_org_status_deadline", "organization_id", "status", "submission_deadline"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(120), index=True)
    issuing_authority: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    published_on: Mapped[date | None] = mapped_column(Date)
    submission_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estimated_budget: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="TND", server_default="TND")
    source_url: Mapped[str | None] = mapped_column(String(2048))
    description: Mapped[str | None] = mapped_column(Text)

    organization: Mapped[Organization] = relationship(back_populates="tenders")
    documents: Mapped[list[TenderDocument]] = relationship(
        back_populates="tender",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    requirements: Mapped[list[Requirement]] = relationship(
        back_populates="tender",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    compliance_items: Mapped[list[ComplianceItem]] = relationship(
        back_populates="tender",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Requirement(TimestampMixin, Base):
    __tablename__ = "requirements"
    __table_args__ = (
        CheckConstraint(
            "category IN ('eligibility', 'administrative', 'technical', 'financial', 'legal', "
            "'submission', 'evaluation', 'other', 'ELIGIBILITY', 'ADMINISTRATIVE', "
            "'TECHNICAL', 'FINANCIAL', 'LEGAL', 'SUBMISSION', 'EVALUATION')",
            name="ck_requirements_category",
        ),
        CheckConstraint(
            "status IN ('unreviewed', 'compliant', 'needs_review', 'missing', 'not_applicable')",
            name="ck_requirements_status",
        ),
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
    description: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="other")
    mandatory: Mapped[bool] = mapped_column(nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="unreviewed")
    review_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="NEEDS_REVIEW", server_default="NEEDS_REVIEW"
    )
    confidence: Mapped[float | None] = mapped_column(Float)
    evidence_excerpt: Mapped[str | None] = mapped_column(Text)
    source_document_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tender_documents.id", ondelete="SET NULL"),
    )
    source_page: Mapped[int | None] = mapped_column()
    source_reference: Mapped[str | None] = mapped_column(Text)

    organization: Mapped[Organization] = relationship(back_populates="requirements")
    tender: Mapped[Tender] = relationship(back_populates="requirements")
    source_document: Mapped[TenderDocument | None] = relationship(
        back_populates="requirements",
        foreign_keys=[source_document_id],
    )
    evidence_matches: Mapped[list[EvidenceMatch]] = relationship(
        back_populates="requirement",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    compliance_items: Mapped[list[ComplianceItem]] = relationship(
        back_populates="requirement",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


from app.models.compliance import ComplianceItem
from app.models.documents import TenderDocument
from app.models.evidence import EvidenceMatch
from app.models.organization import Organization
