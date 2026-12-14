from __future__ import annotations

from dataclasses import dataclass
import re
from uuid import UUID

from app.intelligence.extraction.document import ExtractionBlock
from app.schemas.analysis import RequirementCategory


OBLIGATION_PATTERN = re.compile(
    r"\b(?:must|shall|required to|is required to|are required to|"
    r"should|may|submit|provide|attach|include|furnish|deliver)\b",
    re.IGNORECASE,
)
MANDATORY_PATTERN = re.compile(
    r"\b(?:must|shall|required|mandatory)\b",
    re.IGNORECASE,
)
SENTENCE_PATTERN = re.compile(r"(?<=[.!?;])\s+|\n+")
MAX_CANDIDATES = 500


@dataclass(frozen=True)
class RequirementCandidate:
    source_document_id: UUID
    page_number: int | None
    section_heading: str | None
    evidence_excerpt: str
    title: str
    category: RequirementCategory
    mandatory: bool
    confidence: float


def classify_category(text: str) -> RequirementCategory:
    value = text.casefold()
    if any(term in value for term in ("evaluation", "scoring", "award criteria", "points")):
        return "EVALUATION"
    if any(term in value for term in ("tax", "social security", "registration certificate", "declaration")):
        return "ADMINISTRATIVE"
    if any(term in value for term in ("bid bond", "bank guarantee", "turnover", "financial statement", "financial guarantee")):
        return "FINANCIAL"
    if any(term in value for term in ("submit", "submission", "envelope", "deadline", "bid validity", "tender validity")):
        return "SUBMISSION"
    if any(term in value for term in ("lawful", "legal", "legislation", "regulation", "insurance", "liability")):
        return "LEGAL"
    if any(term in value for term in ("eligible", "eligibility", "qualification", "licensed", "license")):
        return "ELIGIBILITY"
    return "TECHNICAL"


def detect_requirements(
    source_document_id: UUID,
    blocks: list[ExtractionBlock],
) -> list[RequirementCandidate]:
    candidates: list[RequirementCandidate] = []
    seen: set[str] = set()
    for block in blocks:
        for raw_sentence in SENTENCE_PATTERN.split(block.text):
            excerpt = raw_sentence.strip()
            if len(excerpt) < 20 or len(excerpt) > 2_000:
                continue
            if not OBLIGATION_PATTERN.search(excerpt):
                continue
            normalized = " ".join(excerpt.casefold().split())
            if normalized in seen:
                continue
            seen.add(normalized)
            mandatory = bool(MANDATORY_PATTERN.search(excerpt))
            confidence = 0.88 if mandatory else 0.62
            candidates.append(
                RequirementCandidate(
                    source_document_id=source_document_id,
                    page_number=block.page_number,
                    section_heading=block.section_heading,
                    evidence_excerpt=excerpt,
                    title=excerpt[:300],
                    category=classify_category(excerpt),
                    mandatory=mandatory,
                    confidence=confidence,
                )
            )
            if len(candidates) >= MAX_CANDIDATES:
                return candidates
    return candidates
