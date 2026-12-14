from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import re
import unicodedata
from uuid import UUID

from app.intelligence.extraction.document import ExtractionBlock
from app.models.documents import CompanyDocument
from app.models.tender import Requirement


MIN_MATCH_SCORE = 0.18
MAX_EXCERPT_LENGTH = 500
STOP_WORDS = {
    "a", "an", "and", "as", "at", "be", "by", "for", "from", "in", "is",
    "it", "of", "on", "or", "the", "to", "with", "must", "shall", "should",
    "bidder", "company", "provide", "submit", "valid", "required", "requirement",
}
CONCEPTS: dict[str, set[str]] = {
    "tax": {"tax", "fiscal", "revenue", "impot", "taxation"},
    "registration": {"registration", "registered", "incorporation", "registry", "rc"},
    "social_security": {"social", "security", "sociale", "cnss", "contribution"},
    "financial_statement": {"financial", "statement", "accounts", "accounting", "audit", "balance"},
    "insurance": {"insurance", "insured", "coverage", "policy"},
    "technical_certificate": {"technical", "certificate", "certification", "qualification"},
    "turnover": {"turnover", "revenue", "sales", "chiffre", "affaires"},
    "experience": {"experience", "projects", "references", "similar", "track"},
}
CATEGORY_CONCEPTS = {
    "tax_certificate": {"tax"},
    "company_registration": {"registration"},
    "social_security": {"social_security"},
    "financial_statement": {"financial_statement"},
    "insurance": {"insurance"},
    "technical_certificate": {"technical_certificate"},
    "other": set(),
}


@dataclass(frozen=True)
class EvidenceProposal:
    document_id: UUID
    score: float
    explanation: str
    excerpt: str | None
    page_number: int | None
    expires_on: date | None
    expired: bool


def _normalized_words(value: str) -> set[str]:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    ascii_text = "".join(char for char in normalized if not unicodedata.combining(char))
    words = set(re.findall(r"[a-z0-9]+", ascii_text))
    expanded = set(words)
    for concept, synonyms in CONCEPTS.items():
        if words.intersection(synonyms):
            expanded.add(concept)
    return expanded - STOP_WORDS


def _requirement_concepts(requirement: Requirement) -> set[str]:
    words = _normalized_words(
        " ".join(
            value
            for value in (requirement.title or "", requirement.description or "")
            if value
        )
    )
    concepts = {concept for concept in CONCEPTS if concept in words}
    for category, category_concepts in CATEGORY_CONCEPTS.items():
        if requirement.category.casefold() == category:
            concepts.update(category_concepts)
    return concepts


def _matching_excerpt(
    requirement_terms: set[str],
    blocks: list[ExtractionBlock],
) -> tuple[str | None, int | None]:
    best: tuple[int, str, int | None] | None = None
    for block in blocks:
        if not block.text.strip():
            continue
        overlap = len(requirement_terms.intersection(_normalized_words(block.text)))
        if overlap == 0:
            continue
        excerpt = block.text.strip()
        if len(excerpt) > MAX_EXCERPT_LENGTH:
            excerpt = excerpt[: MAX_EXCERPT_LENGTH - 3].rstrip() + "..."
        if best is None or overlap > best[0]:
            best = (overlap, excerpt, block.page_number)
    if best is None:
        return None, None
    return best[1], best[2]


def propose_evidence_match(
    requirement: Requirement,
    document: CompanyDocument,
    blocks: list[ExtractionBlock],
    company_identity: tuple[str, ...] = (),
) -> EvidenceProposal | None:
    requirement_terms = _normalized_words(
        " ".join((requirement.title or "", requirement.description or ""))
    )
    requirement_concepts = _requirement_concepts(requirement)
    metadata = " ".join(
        value
        for value in (document.filename, document.document_type or "", document.description or "")
        if value
    )
    metadata_terms = _normalized_words(metadata)
    document_terms = _normalized_words("\n".join(block.text for block in blocks))
    company_terms = _normalized_words(" ".join(company_identity))
    metadata_overlap = (
        len(requirement_terms.intersection(metadata_terms)) / len(requirement_terms)
        if requirement_terms
        else 0
    )
    content_overlap = (
        len(requirement_terms.intersection(document_terms)) / len(requirement_terms)
        if requirement_terms
        else 0
    )
    document_concepts = _normalized_words(metadata + " " + "\n".join(block.text for block in blocks))
    concept_overlap = requirement_concepts.intersection(document_concepts)
    category_match = document.document_type in {
        *(
            category
            for category, concepts in CATEGORY_CONCEPTS.items()
            if concepts.intersection(requirement_concepts)
        )
    }

    score = 0.0
    reasons: list[str] = []
    if category_match:
        score += 0.45
        reasons.append("the evidence category matches the requirement type")
    if metadata_overlap:
        score += min(0.25, metadata_overlap * 0.25)
        reasons.append("the document title or description shares requirement terms")
    if content_overlap:
        score += min(0.30, content_overlap * 0.30)
        reasons.append("the extracted document text shares requirement terms")
    if concept_overlap:
        score = min(1.0, score + min(0.25, 0.12 * len(concept_overlap)))
        reasons.append("recognized document concepts overlap")
    if company_terms.intersection(document_terms):
        score = min(1.0, score + 0.1)
        reasons.append("the extracted text references the company identity")
    if not reasons or score < MIN_MATCH_SCORE:
        return None

    excerpt, page_number = _matching_excerpt(requirement_terms, blocks)
    if excerpt:
        reasons.append("a matching source excerpt was found")
    if document.expires_on and document.expires_on < date.today():
        reasons.append("the document expiration date has passed")

    return EvidenceProposal(
        document_id=document.id,
        score=round(min(score, 1.0), 4),
        explanation="Evidence is a candidate because " + "; ".join(reasons) + ".",
        excerpt=excerpt,
        page_number=page_number,
        expires_on=document.expires_on,
        expired=document.status == "expired"
        or (document.expires_on is not None and document.expires_on < date.today()),
    )


def candidate_compliance_status(
    *,
    mandatory: bool,
    candidates: list[EvidenceProposal],
    accepted_document_ids: set[UUID],
    requirement_verified: bool,
    extraction_uncertain: bool,
) -> str:
    accepted = [
        proposal
        for proposal in candidates
        if proposal.document_id in accepted_document_ids
    ]
    if any(not proposal.expired for proposal in accepted):
        if requirement_verified:
            return "SATISFIED"
        return "NEEDS_REVIEW"
    if accepted:
        return "EXPIRED"
    if candidates and all(proposal.expired for proposal in candidates):
        return "EXPIRED"
    if candidates or extraction_uncertain or not mandatory:
        return "NEEDS_REVIEW"
    return "MISSING"
