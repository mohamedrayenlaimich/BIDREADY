from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator

from app.schemas.analysis import RequirementEvidenceResponse


ComplianceStatus = Literal[
    "SATISFIED",
    "MISSING",
    "EXPIRED",
    "NEEDS_REVIEW",
    "NOT_APPLICABLE",
]
EvidenceMatchStatus = Literal["suggested", "accepted", "rejected"]
ReviewDecision = Literal[
    "ACCEPT_MATCH",
    "REJECT_MATCH",
    "MARK_MISSING",
    "CONFIRM_EXPIRED",
    "NOT_APPLICABLE",
    "ADD_NOTE",
]


class ComplianceEvidenceMatchResponse(BaseModel):
    id: UUID
    document_id: UUID
    document_name: str
    category: str | None
    score: float = Field(ge=0, le=1)
    explanation: str
    source_excerpt: str | None
    page_number: int | None
    expiration_date: date | None
    evidence_status: str
    status: EvidenceMatchStatus


class ComplianceReviewResponse(BaseModel):
    id: UUID
    decision: str
    reviewer_id: UUID = Field(validation_alias=AliasChoices("reviewed_by", "reviewer_id"))
    reason: str | None
    notes: str | None
    reviewed_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RequirementComplianceResponse(BaseModel):
    id: UUID
    requirement_id: UUID
    title: str
    description: str
    category: str
    mandatory: bool
    status: ComplianceStatus
    explanation: str
    notes: str | None
    tender_evidence: list[RequirementEvidenceResponse]
    matches: list[ComplianceEvidenceMatchResponse]
    reviews: list[ComplianceReviewResponse]


class ComplianceSummary(BaseModel):
    total_requirements: int
    satisfied: int
    missing: int
    expired: int
    needs_review: int
    not_applicable: int
    progress_percent: float


class ComplianceAssessmentResponse(BaseModel):
    id: UUID
    tender_id: UUID
    status: Literal["COMPLETED", "FAILED"]
    generated_at: datetime
    warnings: list[str]
    summary: ComplianceSummary
    items: list[RequirementComplianceResponse]


class EvidenceMatchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_document_id: UUID


class ComplianceReviewUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: UUID
    decision: ReviewDecision
    match_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def validate_decision_fields(self) -> "ComplianceReviewUpdate":
        if self.decision in {"ACCEPT_MATCH", "REJECT_MATCH", "CONFIRM_EXPIRED"}:
            if self.match_id is None:
                raise ValueError(f"{self.decision} requires a match_id.")
        if self.decision == "NOT_APPLICABLE" and not (self.reason and self.reason.strip()):
            raise ValueError("NOT_APPLICABLE requires a reason.")
        if self.decision == "ADD_NOTE" and not (
            (self.notes and self.notes.strip()) or (self.reason and self.reason.strip())
        ):
            raise ValueError("ADD_NOTE requires notes or a reason.")
        return self


class ComplianceReviewResult(BaseModel):
    assessment_id: UUID
    item: RequirementComplianceResponse
