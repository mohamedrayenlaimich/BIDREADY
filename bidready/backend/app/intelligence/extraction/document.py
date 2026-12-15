from __future__ import annotations

from dataclasses import asdict, dataclass
from io import BytesIO
import re
import shutil
import subprocess
from typing import Literal
from zipfile import BadZipFile

import pymupdf as fitz
from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException


MAX_EXTRACTED_CHARACTERS = 2_000_000
MAX_DOCUMENT_PAGES = 1_000


class DocumentExtractionError(Exception):
    error_code = "DOCUMENT_EXTRACTION_FAILED"


class EmptyDocumentError(DocumentExtractionError):
    error_code = "EMPTY_DOCUMENT"


class OCRRequiredError(DocumentExtractionError):
    error_code = "OCR_REQUIRED"


class UnsupportedDocumentError(DocumentExtractionError):
    error_code = "UNSUPPORTED_DOCUMENT"


class ExtractionLimitError(DocumentExtractionError):
    error_code = "EXTRACTION_LIMIT_EXCEEDED"


@dataclass(frozen=True)
class ExtractionBlock:
    kind: Literal["heading", "paragraph", "table", "page"]
    text: str
    page_number: int | None = None
    section_heading: str | None = None


@dataclass(frozen=True)
class ExtractedDocument:
    text: str
    blocks: list[ExtractionBlock]
    page_count: int | None
    warnings: list[str]

    def serialized_blocks(self) -> list[dict[str, object]]:
        return [asdict(block) for block in self.blocks]


def normalize_text(value: str) -> str:
    value = value.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(
        re.sub(r"[^\S\n]+", " ", line).strip() for line in value.split("\n")
    ).strip()


def identify_heading(value: str) -> bool:
    normalized = value.strip()
    if len(normalized) > 180:
        return False
    if re.match(
        r"^(?:\d+(?:\.\d+)*[.)]?\s+|[IVXLC]+[.)]\s+)",
        normalized,
        re.IGNORECASE,
    ):
        return True
    letters = [character for character in normalized if character.isalpha()]
    return len(letters) >= 4 and all(character.isupper() for character in letters)


def extract_document(
    filename: str,
    content: bytes,
    *,
    ocr_enabled: bool = True,
) -> ExtractedDocument:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension == "pdf":
        extracted = _extract_pdf(content, ocr_enabled=ocr_enabled)
    elif extension == "docx":
        extracted = _extract_docx(content)
    elif extension == "xlsx":
        extracted = _extract_xlsx(content)
    else:
        raise UnsupportedDocumentError("Only PDF, DOCX, and XLSX files can be analyzed.")

    blocks = [
        ExtractionBlock(
            kind=block.kind,
            text=normalized,
            page_number=block.page_number,
            section_heading=block.section_heading,
        )
        for block in extracted.blocks
        if (normalized := normalize_text(block.text))
    ]
    text = "\n".join(block.text for block in blocks)
    if not text:
        if "OCR_REQUIRED" in extracted.warnings:
            raise OCRRequiredError(
                "This PDF appears to be scanned and has no selectable text. "
                "Install Tesseract OCR and retry."
            )
        raise EmptyDocumentError("No readable text was found in the document.")
    if len(text) > MAX_EXTRACTED_CHARACTERS:
        raise ExtractionLimitError("Extracted text exceeds the safe processing limit.")
    return ExtractedDocument(
        text=text,
        blocks=blocks,
        page_count=extracted.page_count,
        warnings=extracted.warnings,
    )


def _starts_list_item(line: str) -> bool:
    return bool(
        re.match(
            r"^(?:[•\-\*]\s+|[A-Z]?\d+[.)]\s+|\([a-z0-9]+\)\s+)",
            line,
        )
    )


def _extract_pdf(content: bytes, *, ocr_enabled: bool) -> ExtractedDocument:
    blocks: list[ExtractionBlock] = []
    warnings: list[str] = []
    scanned_pages = 0
    page_count = 0
    tesseract = shutil.which("tesseract") if ocr_enabled else None
    try:
        pdf = fitz.open(stream=content, filetype="pdf")
    except (fitz.FileDataError, fitz.EmptyFileError) as exc:
        raise DocumentExtractionError("The PDF could not be opened.") from exc

    with pdf:
        page_count = pdf.page_count
        if page_count > MAX_DOCUMENT_PAGES:
            raise ExtractionLimitError("PDF exceeds the safe page-count limit.")
        heading: str | None = None
        for page_index, page in enumerate(pdf):
            page_number = page_index + 1
            raw_page_text = page.get_text("text", sort=True).replace("\x00", " ")
            raw_lines = [
                re.sub(r"[^\S\n]+", " ", ln).strip()
                for ln in raw_page_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
            ]
            page_text = "\n".join(raw_lines).strip()
            if len(page_text) < 20:
                scanned_pages += 1
                if tesseract:
                    pixmap = page.get_pixmap(dpi=150, alpha=False)
                    try:
                        result = subprocess.run(
                            [tesseract, "stdin", "stdout"],
                            input=pixmap.tobytes("png"),
                            capture_output=True,
                            check=False,
                            timeout=30,
                        )
                    except subprocess.TimeoutExpired:
                        warnings.append(f"OCR timed out on page {page_number}.")
                    else:
                        if result.returncode == 0:
                            ocr_text = normalize_text(
                                result.stdout.decode("utf-8", errors="replace")
                            )
                            raw_lines = ocr_text.splitlines()
                            page_text = ocr_text
                        else:
                            warnings.append(f"OCR failed on page {page_number}.")
            if page_text:
                buffer: list[str] = []

                def flush_buffer() -> None:
                    if buffer:
                        blocks.append(
                            ExtractionBlock(
                                kind="paragraph",
                                text=" ".join(buffer),
                                page_number=page_number,
                                section_heading=heading,
                            )
                        )
                        buffer.clear()

                for line in raw_lines:
                    if not line:
                        flush_buffer()
                        continue
                    if identify_heading(line):
                        flush_buffer()
                        heading = line
                        blocks.append(
                            ExtractionBlock(
                                kind="heading",
                                text=line,
                                page_number=page_number,
                                section_heading=heading,
                            )
                        )
                        continue
                    if _starts_list_item(line):
                        flush_buffer()
                        buffer.append(line)
                        continue
                    buffer.append(line)
                flush_buffer()

            table_finder = page.find_tables()
            for table in table_finder.tables:
                for row in table.extract():
                    cells = [
                        " ".join(normalize_text(cell or "").splitlines())
                        for cell in row
                    ]
                    row_text = " | ".join(cell for cell in cells if cell)
                    if row_text:
                        blocks.append(
                            ExtractionBlock(
                                kind="table",
                                text=row_text,
                                page_number=page_number,
                                section_heading=heading,
                            )
                        )
    if scanned_pages and not tesseract:
        warnings.append("OCR_REQUIRED")
    elif scanned_pages:
        warnings.append(f"Scanned pages detected: {scanned_pages}.")
    return ExtractedDocument(
        text="\n".join(block.text for block in blocks),
        blocks=blocks,
        page_count=page_count,
        warnings=list(dict.fromkeys(warnings)),
    )


def _extract_docx(content: bytes) -> ExtractedDocument:
    try:
        document = Document(BytesIO(content))
    except (PackageNotFoundError, BadZipFile, ValueError) as exc:
        raise DocumentExtractionError("The DOCX document could not be opened.") from exc
    blocks: list[ExtractionBlock] = []
    current_heading: str | None = None
    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            paragraph = Paragraph(child, document)
            text = normalize_text(paragraph.text)
            if not text:
                continue
            is_heading = (
                paragraph.style is not None
                and paragraph.style.name.lower().startswith("heading")
            )
            if is_heading:
                current_heading = text
            blocks.append(
                ExtractionBlock(
                    kind="heading" if is_heading else "paragraph",
                    text=text,
                    section_heading=current_heading,
                )
            )
        elif isinstance(child, CT_Tbl):
            table = Table(child, document)
            for row in table.rows:
                cells = [normalize_text(cell.text) for cell in row.cells]
                row_text = " | ".join(cell for cell in cells if cell)
                if row_text:
                    blocks.append(
                        ExtractionBlock(
                            kind="table",
                            text=row_text,
                            section_heading=current_heading,
                        )
                    )
    return ExtractedDocument(
        text="\n".join(block.text for block in blocks),
        blocks=blocks,
        page_count=None,
        warnings=[],
    )


def _extract_xlsx(content: bytes) -> ExtractedDocument:
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except (InvalidFileException, BadZipFile, ValueError) as exc:
        raise DocumentExtractionError("The XLSX workbook could not be opened.") from exc
    blocks: list[ExtractionBlock] = []
    character_count = 0
    try:
        for worksheet in workbook.worksheets:
            heading = normalize_text(worksheet.title)
            sheet_blocks: list[ExtractionBlock] = []
            for row in worksheet.iter_rows(values_only=True):
                cells = [normalize_text(str(value)) for value in row if value is not None]
                row_text = " | ".join(cell for cell in cells if cell)
                if row_text:
                    character_count += len(row_text)
                    if character_count > MAX_EXTRACTED_CHARACTERS:
                        raise ExtractionLimitError(
                            "Extracted text exceeds the safe processing limit."
                        )
                    sheet_blocks.append(
                        ExtractionBlock(
                            kind="table",
                            text=row_text,
                            section_heading=heading,
                        )
                    )
            if sheet_blocks:
                blocks.append(
                    ExtractionBlock(kind="heading", text=heading, section_heading=heading)
                )
                blocks.extend(sheet_blocks)
                character_count += len(heading)
    finally:
        workbook.close()
    return ExtractedDocument(
        text="\n".join(block.text for block in blocks),
        blocks=blocks,
        page_count=None,
        warnings=[],
    )
