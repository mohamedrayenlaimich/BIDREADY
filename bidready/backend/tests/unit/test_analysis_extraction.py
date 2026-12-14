from io import BytesIO
from uuid import uuid4

import fitz
from docx import Document
from openpyxl import Workbook
import pytest

from app.intelligence.classification.requirements import (
    classify_category,
    detect_requirements,
)
from app.intelligence.extraction import document as extraction
from app.intelligence.extraction.document import (
    EmptyDocumentError,
    OCRRequiredError,
    extract_document,
)


def _pdf(text: str | None) -> bytes:
    output = BytesIO()
    pdf = fitz.open()
    page = pdf.new_page()
    if text:
        page.insert_text((72, 72), text)
    pdf.save(output)
    pdf.close()
    return output.getvalue()


def _pdf_with_table() -> bytes:
    output = BytesIO()
    pdf = fitz.open()
    page = pdf.new_page()
    for x in (72, 220, 420):
        page.draw_line((x, 72), (x, 132))
    for y in (72, 102, 132):
        page.draw_line((72, y), (420, y))
    page.insert_text((78, 94), "Requirement")
    page.insert_text((226, 94), "Value")
    page.insert_text((78, 124), "Tax certificate")
    page.insert_text((226, 124), "Required")
    pdf.save(output)
    pdf.close()
    return output.getvalue()


def _docx() -> bytes:
    output = BytesIO()
    document = Document()
    document.add_heading("Administrative documents", level=1)
    document.add_paragraph("The bidder must submit a valid tax certificate.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Bid validity"
    table.cell(0, 1).text = "The offer shall remain valid for 90 days."
    document.save(output)
    return output.getvalue()


def _xlsx() -> bytes:
    output = BytesIO()
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Financial conditions"
    worksheet.append(["Turnover", "The bidder must provide audited financial statements."])
    workbook.save(output)
    workbook.close()
    return output.getvalue()


def _empty_docx() -> bytes:
    output = BytesIO()
    Document().save(output)
    return output.getvalue()


def test_extract_pdf_preserves_page_and_exact_text() -> None:
    result = extract_document("notice.pdf", _pdf("The bidder must submit a tax certificate."))

    assert result.page_count == 1
    assert result.blocks[0].page_number == 1
    assert "The bidder must submit a tax certificate." in result.text


def test_extract_pdf_preserves_detected_table_cells() -> None:
    result = extract_document("notice.pdf", _pdf_with_table())

    assert any(
        block.kind == "table" and "Tax certificate" in block.text and "Required" in block.text
        for block in result.blocks
    )


def test_extract_docx_preserves_heading_paragraph_and_table() -> None:
    result = extract_document("notice.docx", _docx())

    assert any(block.kind == "heading" and block.text == "Administrative documents" for block in result.blocks)
    assert any(block.kind == "paragraph" and "tax certificate" in block.text for block in result.blocks)
    assert any(block.kind == "table" and "Bid validity" in block.text for block in result.blocks)
    assert all(block.page_number is None for block in result.blocks)
    kinds = [block.kind for block in result.blocks]
    assert kinds.index("heading") < kinds.index("paragraph") < kinds.index("table")


def test_extract_xlsx_preserves_sheet_heading_and_rows() -> None:
    result = extract_document("notice.xlsx", _xlsx())

    assert result.blocks[0].kind == "heading"
    assert result.blocks[0].text == "Financial conditions"
    assert any(block.kind == "table" and "audited financial statements" in block.text for block in result.blocks)
    assert all(block.page_number is None for block in result.blocks)


def test_empty_documents_and_scanned_pdf_are_not_reported_as_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(extraction.shutil, "which", lambda _: None)

    with pytest.raises(EmptyDocumentError):
        extract_document("empty.docx", _empty_docx())
    with pytest.raises(EmptyDocumentError):
        extract_document("empty.xlsx", _empty_xlsx())
    with pytest.raises(OCRRequiredError, match="Tesseract"):
        extract_document("scan.pdf", _pdf(None))


def test_requirement_detection_requires_exact_obligation_evidence() -> None:
    document_id = uuid4()
    source_text = "The bidder must submit a valid tax certificate."
    candidates = detect_requirements(
        document_id,
        [extraction.ExtractionBlock(kind="paragraph", text=source_text, page_number=2)],
    )

    assert len(candidates) == 1
    assert candidates[0].evidence_excerpt == source_text
    assert candidates[0].page_number == 2
    assert candidates[0].category == "ADMINISTRATIVE"
    assert candidates[0].mandatory is True
    assert candidates[0].confidence < 1
    assert classify_category("award criteria and points") == "EVALUATION"
    assert classify_category("minimum annual turnover") == "FINANCIAL"


def _empty_xlsx() -> bytes:
    output = BytesIO()
    workbook = Workbook()
    workbook.active.title = "Empty sheet"
    workbook.save(output)
    workbook.close()
    return output.getvalue()
