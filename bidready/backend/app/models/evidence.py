from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.database.base import Base, TimestampMixin


class EvidenceMatch(TimestampMixin, Base):
    __tablename__ = "evidence_matches"
    __table_args__ = (
        UniqueConstraint(
            "assessment_id",
            "requirement_id",
            "company_document_id",
            name="uq_evidence_assessment_requirement_document",
        ),
        CheckConstraint(
            "status IN ('suggested', 'accepted', 'rejected')",
            name="ck_evidence_matches_status",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_evidence_matches_confidence",
        ),
        CheckConstraint(
            "source_page IS NULL OR source_page > 0",
            name="ck_evidence_matches_source_page",
        ),
        Index(
            "ix_evidence_matches_org_assessment",
            "organization_id",
            "assessment_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    assessment_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("compliance_assessments.id", ondelete="CASCADE"),
    )
    requirement_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("requirements.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    company_document_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("company_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="suggested")
    confidence: Mapped[float | None]
    rationale: Mapped[str | None] = mapped_column(Text)
    source_excerpt: Mapped[str | None] = mapped_column(Text)
    source_page: Mapped[int | None]
    expires_on: Mapped[date | None] = mapped_column(Date)

    requirement: Mapped[Requirement] = relationship(back_populates="evidence_matches")
    company_document: Mapped[CompanyDocument] = relationship(back_populates="evidence_matches")


from app.models.documents import CompanyDocument
from app.models.tender import Requirement
