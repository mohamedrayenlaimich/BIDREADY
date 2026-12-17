from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


RequirementCategory = Literal[
    "ADMINISTRATIVE",
    "TECHNICAL",
    "FINANCIAL",
    "ELIGIBILITY",
    "LEGAL",
    "SUBMISSION",
    "EVALUATION",
]
ReviewStatus = Literal["NEEDS_REVIEW", "VERIFIED", "REJECTED"]
AnalysisStatus = Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED"]
ObligationType = Literal["mandatory", "conditional", "optional", "evaluation", "contractual"]
EvidenceQuality = Literal["exact", "reconstructed", "ocr", "incomplete"]


class AnalysisJobResponse(BaseModel):
    id: UUID
    analysis_id: UUID
    status: AnalysisStatus
    attempts: int
    error_code: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class RequirementEvidenceResponse(BaseModel):
    id: UUID
    source_document_id: UUID
    document_name: str
    page_number: int | None
    section_heading: str | None
    evidence_excerpt: str


class TenderRequirementResponse(BaseModel):
    id: UUID
    title: str
    description: str
    category: RequirementCategory
    mandatory: bool
    requirement_code: str | None = None
    obligation_type: ObligationType = "mandatory"
    condition_text: str | None = None
    confidence: float | None = Field(ge=0, le=1)
    extraction_confidence: float | None = Field(default=None, ge=0, le=1)
    classification_confidence: float | None = Field(default=None, ge=0, le=1)
    evidence_quality: EvidenceQuality | None = None
    actor: str | None = None
    lifecycle_stage: str | None = None
    clause_type: str | None = None
    warnings: list[str] = Field(default_factory=list)
    review_status: ReviewStatus
    evidence: list[RequirementEvidenceResponse]
    created_at: datetime
    updated_at: datetime


class TenderAnalysisResponse(BaseModel):
    id: UUID
    tender_id: UUID
    status: AnalysisStatus
    provider: str
    error_message: str | None
    job_id: UUID | None
    requirement_count: int
    warnings: list[str]
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class TenderRequirementUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, min_length=1, max_length=20_000)
    category: RequirementCategory | None = None
    mandatory: bool | None = None

    @model_validator(mode="after")
    def require_updates(self) -> "TenderRequirementUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one requirement field must be provided.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Requirement fields cannot be null.")
        return self


class TenderAnalysisReport(BaseModel):
    tender_id: UUID
    analysis_id: UUID
    status: AnalysisStatus
    provider: str
    generated_at: datetime
    requirements: list[TenderRequirementResponse]
    limitations: list[str]
