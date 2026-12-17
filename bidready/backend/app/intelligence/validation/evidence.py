from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.intelligence.text_utils import has_terminal_punctuation, normalized_key


@dataclass(frozen=True)
class EvidenceOccurrence:
    source_document_id: UUID
    page_number: int | None
    section_heading: str | None
    evidence_excerpt: str
    ocr_derived: bool = False
    reconstructed: bool = False


@dataclass(frozen=True)
class EvidenceValidationResult:
    valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    quality: str
    complete: bool


def validate_evidence(
    excerpt: str,
    source_text: str,
    *,
    page_number: int | None = None,
    page_count: int | None = None,
    ocr_derived: bool = False,
    reconstructed: bool = False,
) -> EvidenceValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    stripped = excerpt.strip()
    if not stripped:
        errors.append("Evidence excerpt is empty.")
    elif stripped not in source_text:
        errors.append("Evidence excerpt was not found verbatim in the source document.")
    if not normalized_key(stripped):
        errors.append("Evidence excerpt contains no searchable text.")
    if page_number is not None and page_number <= 0:
        errors.append("Evidence page number is invalid.")
    if (
        page_number is not None
        and page_count is not None
        and page_number > page_count
    ):
        errors.append("Evidence page number exceeds the document page count.")

    table_row = " | " in stripped
    complete = (
        has_terminal_punctuation(stripped)
        or table_row
        or stripped.endswith(".")  # explicit for clarity
    )
    if stripped and not complete:
        warnings.append(
            "Evidence excerpt does not end at a clear sentence boundary; "
            "compare it with the original document."
        )
    if len(stripped) < 30 and not table_row:
        warnings.append("Evidence excerpt is short; review its surrounding context.")
    if ocr_derived:
        warnings.append(
            "Evidence text was read with OCR; compare it with the original scanned page."
        )
    if reconstructed:
        warnings.append(
            "Evidence paragraph was reconstructed from wrapped PDF lines; "
            "verify it against the source layout."
        )

    if ocr_derived:
        quality = "ocr"
    elif not complete:
        quality = "incomplete"
    elif reconstructed:
        quality = "reconstructed"
    else:
        quality = "exact"

    return EvidenceValidationResult(
        valid=not errors,
        errors=tuple(errors),
        warnings=tuple(warnings),
        quality=quality,
        complete=complete,
    )
