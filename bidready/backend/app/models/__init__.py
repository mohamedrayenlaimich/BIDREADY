"""SQLAlchemy models and metadata registration for Alembic."""

from app.models.audit import AuditLog
from app.models.analysis import DocumentExtraction, ExtractionJob, RequirementEvidence, TenderAnalysis
from app.models.bid_assistant import (
    BidResponse,
    BidResponseReview,
    ProposalSection,
    ResponseEvidence,
)
from app.models.compliance import (
    ComplianceAssessment,
    ComplianceItem,
    ComplianceReport,
    ComplianceReview,
    RequirementEvidenceMatch,
)
from app.models.documents import CompanyDocument, TenderDocument
from app.models.evidence import EvidenceMatch
from app.models.jobs import ProcessingJob
from app.models.organization import Organization, OrganizationMember
from app.models.tender import Requirement, Tender
from app.models.user import UserProfile

__all__ = [
    "AuditLog",
    "BidResponse",
    "BidResponseReview",
    "CompanyDocument",
    "ProposalSection",
    "ResponseEvidence",
    "ComplianceItem",
    "ComplianceAssessment",
    "ComplianceReport",
    "ComplianceReview",
    "EvidenceMatch",
    "DocumentExtraction",
    "ExtractionJob",
    "Organization",
    "OrganizationMember",
    "ProcessingJob",
    "Requirement",
    "RequirementEvidenceMatch",
    "RequirementEvidence",
    "Tender",
    "TenderAnalysis",
    "TenderDocument",
    "UserProfile",
]
