from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.database.base import Base, TimestampMixin


class TenderDocument(TimestampMixin, Base):
    __tablename__ = "tender_documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('uploaded', 'processing', 'processed', 'failed')",
            name="ck_tender_documents_status",
        ),
        Index("ix_tender_documents_org_created", "organization_id", "created_at"),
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
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    media_type: Mapped[str] = mapped_column(String(150), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="uploaded")
    description: Mapped[str | None] = mapped_column(Text)
    extracted_text: Mapped[str | None] = mapped_column(Text)

    organization: Mapped[Organization] = relationship(back_populates="tender_documents")
    tender: Mapped[Tender] = relationship(back_populates="documents")
    requirements: Mapped[list[Requirement]] = relationship(
        back_populates="source_document",
        foreign_keys="Requirement.source_document_id",
    )
    processing_jobs: Mapped[list[ProcessingJob]] = relationship(
        back_populates="tender_document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class CompanyDocument(TimestampMixin, Base):
    __tablename__ = "company_documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'expired', 'archived')",
            name="ck_company_documents_status",
        ),
        Index("ix_company_documents_org_expiry", "organization_id", "expires_on"),
        Index("ix_company_documents_org_created", "organization_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    media_type: Mapped[str] = mapped_column(String(150), nullable=False)
    document_type: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    issued_on: Mapped[date | None] = mapped_column(Date)
    expires_on: Mapped[date | None]
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    organization: Mapped[Organization] = relationship(back_populates="company_documents")
    evidence_matches: Mapped[list[EvidenceMatch]] = relationship(
        back_populates="company_document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


from app.models.evidence import EvidenceMatch
from app.models.jobs import ProcessingJob
from app.models.organization import Organization
from app.models.tender import Requirement, Tender
