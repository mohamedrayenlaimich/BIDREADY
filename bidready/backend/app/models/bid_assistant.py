from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.database.base import Base, TimestampMixin


class BidResponse(TimestampMixin, Base):
    __tablename__ = "bid_responses"
    __table_args__ = (
        UniqueConstraint(
            "tender_id",
            "requirement_id",
            name="uq_bid_responses_tender_requirement",
        ),
        CheckConstraint(
            "generation_status IN ('COMPLETED', 'GENERATING', 'INSUFFICIENT_INFORMATION', "
            "'MISSING_COMPANY_INFORMATION', 'NEEDS_HUMAN_INPUT', 'FAILED')",
            name="ck_bid_responses_generation_status",
        ),
        CheckConstraint(
            "review_status IN ('DRAFT', 'GENERATING', 'NEEDS_INPUT', 'NEEDS_REVIEW', "
            "'APPROVED', 'REJECTED')",
            name="ck_bid_responses_review_status",
        ),
        Index("ix_bid_responses_org_tender", "organization_id", "tender_id"),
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
    requirement_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("requirements.id", ondelete="CASCADE"),
        nullable=False,
    )
    draft_text: Mapped[str | None] = mapped_column(Text)
    generation_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="COMPLETED"
    )
    review_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="NEEDS_REVIEW"
    )
    missing_information: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    ai_provider: Mapped[str] = mapped_column(String(60), nullable=False, default="rules")
    ai_model: Mapped[str | None] = mapped_column(String(120))
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    generated_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    reviewed_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="SET NULL"),
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_notes: Mapped[str | None] = mapped_column(Text)

    evidence_links: Mapped[list[ResponseEvidence]] = relationship(
        back_populates="bid_response",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    reviews: Mapped[list[BidResponseReview]] = relationship(
        back_populates="bid_response",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ResponseEvidence(TimestampMixin, Base):
    __tablename__ = "response_evidence"
    __table_args__ = (
        CheckConstraint(
            "source_kind IN ('organization_profile', 'accepted_evidence', "
            "'company_document', 'compliance_review')",
            name="ck_response_evidence_source_kind",
        ),
        CheckConstraint(
            "source_page IS NULL OR source_page > 0",
            name="ck_response_evidence_source_page",
        ),
        Index("ix_response_evidence_org_response", "organization_id", "bid_response_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    bid_response_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bid_responses.id", ondelete="CASCADE"),
        nullable=False,
    )
    company_document_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("company_documents.id", ondelete="SET NULL"),
    )
    evidence_match_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evidence_matches.id", ondelete="SET NULL"),
    )
    source_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    document_name: Mapped[str | None] = mapped_column(String(300))
    source_excerpt: Mapped[str | None] = mapped_column(Text)
    source_page: Mapped[int | None] = mapped_column(Integer)

    bid_response: Mapped[BidResponse] = relationship(back_populates="evidence_links")


class BidResponseReview(TimestampMixin, Base):
    __tablename__ = "bid_response_reviews"
    __table_args__ = (
        CheckConstraint(
            "action IN ('GENERATED', 'EDITED', 'APPROVED', 'REJECTED')",
            name="ck_bid_response_reviews_action",
        ),
        Index("ix_bid_response_reviews_org_response", "organization_id", "bid_response_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    bid_response_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bid_responses.id", ondelete="CASCADE"),
        nullable=False,
    )
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    reviewer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    bid_response: Mapped[BidResponse] = relationship(back_populates="reviews")


class ProposalSection(TimestampMixin, Base):
    __tablename__ = "proposal_sections"
    __table_args__ = (
        UniqueConstraint(
            "tender_id",
            "section_key",
            name="uq_proposal_sections_tender_key",
        ),
        CheckConstraint(
            "status IN ('POPULATED', 'INCOMPLETE', 'NEEDS_INPUT', 'NEEDS_REVIEW', "
            "'APPROVED', 'REJECTED')",
            name="ck_proposal_sections_status",
        ),
        Index("ix_proposal_sections_org_tender", "organization_id", "tender_id"),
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
    section_key: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="INCOMPLETE")
    missing_information: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    source_document_ids: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    source_response_ids: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    ai_provider: Mapped[str] = mapped_column(String(60), nullable=False, default="rules")
    ai_model: Mapped[str | None] = mapped_column(String(120))
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    reviewed_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="SET NULL"),
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
