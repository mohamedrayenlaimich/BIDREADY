from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

GenerationStatus = Literal[
    "COMPLETED",
    "GENERATING",
    "INSUFFICIENT_INFORMATION",
    "MISSING_COMPANY_INFORMATION",
    "NEEDS_HUMAN_INPUT",
    "FAILED",
]

ReviewStatus = Literal[
    "DRAFT",
    "GENERATING",
    "NEEDS_INPUT",
    "NEEDS_REVIEW",
    "APPROVED",
    "REJECTED",
]

ProposalSectionKey = Literal[
    "executive_summary",
    "company_profile",
    "understanding_of_requirements",
    "technical_approach",
    "methodology",
    "project_timeline",
    "human_resources",
    "relevant_experience",
    "quality_assurance",
    "supporting_evidence",
]

ProposalSectionStatus = Literal[
    "POPULATED",
    "INCOMPLETE",
    "NEEDS_INPUT",
    "NEEDS_REVIEW",
    "APPROVED",
    "REJECTED",
]


class ResponseEvidenceItem(BaseModel):
    id: UUID
    company_document_id: UUID | None = None
    evidence_match_id: UUID | None = None
    source_kind: str
    document_name: str | None = None
    source_excerpt: str | None = None
    source_page: int | None = None


class BidResponseReviewItem(BaseModel):
    id: UUID
    action: str
    reviewer_id: UUID
    notes: str | None = None
    reviewed_at: datetime


class BidResponseOut(BaseModel):
    id: UUID
    tender_id: UUID
    requirement_id: UUID
    requirement_title: str
    requirement_description: str
    requirement_category: str
    mandatory: bool
    draft_text: str | None = None
    generation_status: GenerationStatus
    review_status: ReviewStatus
    missing_information: list[str]
    ai_provider: str
    ai_model: str | None = None
    is_ai_generated: bool
    generated_by: UUID
    generated_at: datetime
    reviewed_by: UUID | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    evidence: list[ResponseEvidenceItem]
    reviews: list[BidResponseReviewItem]


class GenerateResponsesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_ids: list[UUID] | None = None


class BidResponseUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_text: str | None = Field(default=None, max_length=30_000)
    review_notes: str | None = Field(default=None, max_length=2_000)


class BidResponseDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(default=None, max_length=2_000)


class ProposalSectionOut(BaseModel):
    id: UUID
    tender_id: UUID
    section_key: ProposalSectionKey
    title: str
    sort_order: int
    content: str | None = None
    status: ProposalSectionStatus
    missing_information: list[str]
    source_document_ids: list[UUID]
    source_response_ids: list[UUID]
    ai_provider: str
    ai_model: str | None = None
    is_ai_generated: bool
    generated_at: datetime


class TenderProposalOut(BaseModel):
    tender_id: UUID
    tender_title: str
    is_draft: bool = True
    populated_sections: int
    incomplete_sections: int
    total_sections: int
    sections: list[ProposalSectionOut]
