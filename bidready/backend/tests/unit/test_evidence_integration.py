from __future__ import annotations

from uuid import uuid4

import pytest

from app.intelligence.classification.requirements import detect_requirements
from app.intelligence.extraction.document import ExtractionBlock
from app.intelligence.validation.evidence import validate_evidence


def test_duplicate_clause_across_pages_keeps_all_evidence_occurrences() -> None:
    document_id = uuid4()
    blocks = [
        ExtractionBlock(
            kind="paragraph",
            text="The bidder must provide a valid tax compliance certificate.",
            page_number=2,
            section_heading="Administrative requirements",
        ),
        ExtractionBlock(
            kind="paragraph",
            text="The bidder must provide a valid tax compliance certificate.",
            page_number=5,
            section_heading="Administrative requirements",
        ),
    ]

    requirements = detect_requirements(document_id, blocks)

    assert len(requirements) == 1
    requirement = requirements[0]
    assert len(requirement.occurrences) == 2
    assert {occurrence.page_number for occurrence in requirement.occurrences} == {2, 5}
    assert all(
        occurrence.source_document_id == document_id
        for occurrence in requirement.occurrences
    )


def test_evidence_validation_checks_substring_pages_and_review_quality() -> None:
    source = "The bidder must submit a valid tax certificate."
    valid = validate_evidence(
        source,
        source,
        page_number=1,
        page_count=3,
    )
    assert valid.valid is True
    assert valid.quality == "exact"
    assert valid.complete is True
    assert valid.warnings == ()

    missing = validate_evidence(
        "The bidder must submit a bank guarantee.",
        source,
        page_number=1,
        page_count=3,
    )
    assert missing.valid is False
    assert any("not found verbatim" in error for error in missing.errors)

    invalid_page = validate_evidence(
        source,
        source,
        page_number=4,
        page_count=3,
    )
    assert invalid_page.valid is False
    assert any("exceeds" in error for error in invalid_page.errors)

    ocr_partial = validate_evidence(
        "The bidder must submit",
        "The bidder must submit a valid tax certificate.",
        page_number=1,
        page_count=1,
        ocr_derived=True,
        reconstructed=True,
    )
    assert ocr_partial.valid is True
    assert ocr_partial.quality == "ocr"
    assert ocr_partial.complete is False
    assert any("OCR" in warning for warning in ocr_partial.warnings)
    assert any("sentence boundary" in warning for warning in ocr_partial.warnings)


@pytest.mark.parametrize(
    ("text", "quality"),
    [
        ("The bidder must submit a valid tax certificate.", "exact"),
        ("The bidder must submit", "incomplete"),
    ],
)
def test_evidence_quality_tracks_incomplete_sentences(text: str, quality: str) -> None:
    result = validate_evidence(
        text,
        "The bidder must submit a valid tax certificate.",
        page_number=1,
        page_count=1,
    )
    assert result.valid is True
    assert result.quality == quality
