from __future__ import annotations

from dataclasses import asdict, dataclass
from io import BytesIO
import math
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

from app.intelligence.text_utils import (
    fold_text,
    has_terminal_punctuation,
    normalize_whitespace,
)


MAX_EXTRACTED_CHARACTERS = 2_000_000
MAX_DOCUMENT_PAGES = 1_000
MAX_PDF_BLOCKS = 50_000

_ARTICLE_HEADING = re.compile(
    r"^(?:article|art\.?|chapitre|partie|section|titre|annexe|livre)\s+"
    r"(?:premier|premiere|première|[0-9]+|[ivxlcdm]+|[a-z])\b",
    re.IGNORECASE,
)
_NUMBERED_HEADING = re.compile(
    r"^(?:\d+(?:\.\d+)*[.)]|\d+(?:\.\d+)+\s|[IVXLC]+[.)]|[A-Z][.)])\s+\S"
)
_PAGE_NUMBER_LINE = re.compile(
    r"^(?:page\s*)?\d+(?:\s*(?:/|sur|of)\s*\d+)?$|^[-–—]\s*\d+\s*[-–—]$",
    re.IGNORECASE,
)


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
    ocr_derived: bool = False
    reconstructed: bool = False


@dataclass(frozen=True)
class ExtractedDocument:
    text: str
    blocks: list[ExtractionBlock]
    page_count: int | None
    warnings: list[str]

    def serialized_blocks(self) -> list[dict[str, object]]:
        return [asdict(block) for block in self.blocks]


@dataclass(frozen=True)
class _PdfLine:
    text: str
    block_number: int
    x0: float
    y0: float
    x1: float
    y1: float
    font_size: float


def normalize_text(value: str) -> str:
    return normalize_whitespace(value)


def identify_heading(value: str) -> bool:
    normalized = value.strip()
    if not normalized or len(normalized) > 180:
        return False
    if _ARTICLE_HEADING.match(normalized):
        return True
    if _NUMBERED_HEADING.match(normalized):
        return True
    letters = [character for character in normalized if character.isalpha()]
    if len(letters) < 4:
        return False
    return all(character.isupper() for character in letters)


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
            ocr_derived=block.ocr_derived,
            reconstructed=block.reconstructed,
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
            r"^(?:[•\-–—*]\s+|[A-Z]?\d+[.)]\s+|\([a-z0-9]+\)\s+|"
            r"[-–—]\s+|[a-z][.)]\s+)",
            line,
        )
    )


def _page_lines(page: fitz.Page, page_index: int) -> list[_PdfLine]:
    data = page.get_text("dict", sort=True)
    lines: list[_PdfLine] = []
    block_number = 0
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        block_number += 1
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = normalize_whitespace("".join(span.get("text", "") for span in spans))
            if not text:
                continue
            bbox = line.get("bbox", (0.0, 0.0, 0.0, 0.0))
            sizes = [float(span.get("size", 0.0)) for span in spans if span.get("text")]
            lines.append(
                _PdfLine(
                    text=text,
                    block_number=block_number,
                    x0=float(bbox[0]),
                    y0=float(bbox[1]),
                    x1=float(bbox[2]),
                    y1=float(bbox[3]),
                    font_size=max(sizes) if sizes else 0.0,
                )
            )
        if len(lines) > MAX_PDF_BLOCKS:
            raise ExtractionLimitError("PDF exceeds the safe layout block limit.")
    lines.sort(key=lambda item: (round(item.y0, 1), item.x0, item.block_number))
    return lines


def _repeated_edge_lines(
    pages: list[list[_PdfLine]],
    page_sizes: list[tuple[float, float]],
) -> set[tuple[int, str]]:
    """Identify running headers/footers repeated across pages.

    Only lines inside the top/bottom page margins are considered. The returned
    set contains (page_index, line_text) pairs so identical body lines are never
    removed.
    """
    if len(pages) < 2:
        return set()
    counts: dict[str, set[int]] = {}
    for index, lines in enumerate(pages):
        height = page_sizes[index][1] or 1.0
        seen_on_page: set[str] = set()
        for line in lines:
            in_margin = line.y0 <= height * 0.085 or line.y1 >= height * 0.915
            if not in_margin:
                continue
            key = re.sub(r"\d+", "#", fold_text(line.text))
            key = re.sub(r"\s+", " ", key).strip()
            if not key:
                continue
            seen_on_page.add(key)
        for key in seen_on_page:
            counts.setdefault(key, set()).add(index)
    threshold = max(2, math.ceil(len(pages) * 0.5))
    repeated = {
        key for key, page_indexes in counts.items() if len(page_indexes) >= threshold
    }
    removable: set[tuple[int, str]] = set()
    for index, lines in enumerate(pages):
        height = page_sizes[index][1] or 1.0
        for line in lines:
            in_margin = line.y0 <= height * 0.085 or line.y1 >= height * 0.915
            if not in_margin:
                continue
            key = re.sub(r"\d+", "#", fold_text(line.text))
            key = re.sub(r"\s+", " ", key).strip()
            if key in repeated or _PAGE_NUMBER_LINE.match(line.text.strip()):
                removable.add((index, line.text))
    return removable


def _line_inside_tables(line: _PdfLine, boxes: list[tuple[float, float, float, float]]) -> bool:
    center_x = (line.x0 + line.x1) / 2
    center_y = (line.y0 + line.y1) / 2
    for x0, y0, x1, y1 in boxes:
        if x0 - 1 <= center_x <= x1 + 1 and y0 - 1 <= center_y <= y1 + 1:
            return True
    return False


def _ocr_page(
    page: fitz.Page,
    tesseract: str,
    page_number: int,
    warnings: list[str],
) -> tuple[list[_PdfLine], bool]:
    try:
        pixmap = page.get_pixmap(dpi=150, alpha=False)
        result = subprocess.run(
            [tesseract, "stdin", "stdout", "--psm", "6"],
            input=pixmap.tobytes("png"),
            capture_output=True,
            check=False,
            timeout=45,
        )
    except subprocess.TimeoutExpired:
        warnings.append(f"OCR timed out on page {page_number}.")
        return [], False
    except Exception:
        warnings.append(f"OCR failed on page {page_number}.")
        return [], False
    if result.returncode != 0:
        warnings.append(f"OCR failed on page {page_number}.")
        return [], False
    text = normalize_text(result.stdout.decode("utf-8", errors="replace"))
    lines = [
        _PdfLine(
            text=line,
            block_number=index,
            x0=0.0,
            y0=float(index),
            x1=0.0,
            y1=float(index + 1),
            font_size=0.0,
        )
        for index, line in enumerate(text.splitlines())
        if line.strip()
    ]
    if lines:
        warnings.append(
            f"OCR-derived text was used on page {page_number}; verify quoted "
            "evidence against the original scanned image."
        )
    return lines, True


def _flush_paragraph(
    blocks: list[ExtractionBlock],
    lines: list[str],
    *,
    page_number: int,
    heading: str | None,
    ocr_derived: bool,
    reconstructed: bool,
) -> None:
    if not lines:
        return
    blocks.append(
        ExtractionBlock(
            kind="paragraph",
            text=" ".join(lines),
            page_number=page_number,
            section_heading=heading,
            ocr_derived=ocr_derived,
            reconstructed=reconstructed or len(lines) > 1,
        )
    )
    lines.clear()


def _join_wrapped_lines(previous: str, current: str) -> str:
    if previous.endswith("-") and current and current[0].islower():
        return previous[:-1] + current
    return f"{previous} {current}"


def _extract_pdf(content: bytes, *, ocr_enabled: bool) -> ExtractedDocument:
    blocks: list[ExtractionBlock] = []
    warnings: list[str] = []
    scanned_pages = 0
    ocr_pages = 0
    tesseract = shutil.which("tesseract") if ocr_enabled else None
    try:
        pdf = fitz.open(stream=content, filetype="pdf")
    except (fitz.FileDataError, fitz.EmptyFileError) as exc:
        raise DocumentExtractionError("The PDF could not be opened.") from exc

    with pdf:
        page_count = pdf.page_count
        if page_count > MAX_DOCUMENT_PAGES:
            raise ExtractionLimitError("PDF exceeds the safe page-count limit.")
        raw_pages: list[list[_PdfLine]] = []
        page_texts: list[str] = []
        page_sizes: list[tuple[float, float]] = []
        for page in pdf:
            page_sizes.append((float(page.rect.width), float(page.rect.height)))
            lines = _page_lines(page, page.number)
            raw_pages.append(lines)
            page_texts.append("\n".join(line.text for line in lines))
        removable = _repeated_edge_lines(raw_pages, page_sizes)

        heading: str | None = None
        for page_index, page in enumerate(pdf):
            page_number = page_index + 1
            raw_text = page_texts[page_index]
            native_needs_ocr = len(raw_text.strip()) < 20
            ocr_derived = False
            use_ocr = False
            if native_needs_ocr:
                scanned_pages += 1
                if tesseract:
                    ocr_lines, use_ocr = _ocr_page(
                        page, tesseract, page_number, warnings
                    )
                    if use_ocr:
                        ocr_pages += 1
                    else:
                        ocr_lines = []
                else:
                    ocr_lines = []
            else:
                ocr_lines = []

            if use_ocr:
                lines = ocr_lines
                ocr_derived = True
                table_rows: list[str] = []
            else:
                lines = [
                    line
                    for line in raw_pages[page_index]
                    if (page_index, line.text) not in removable
                ]
                table_rows = []
                try:
                    table_finder = page.find_tables()
                    for table in table_finder.tables:
                        for row in table.extract():
                            cells = [
                                " ".join(normalize_text(cell or "").splitlines())
                                for cell in row
                            ]
                            row_text = " | ".join(cell for cell in cells if cell)
                            if row_text:
                                table_rows.append(row_text)
                except Exception:
                    table_rows = []

            if not lines and not table_rows:
                continue

            body_lines = [line for line in lines]
            median_size = 0.0
            sizes = sorted(
                line.font_size for line in body_lines if line.font_size > 0
            )
            if sizes:
                median_size = sizes[len(sizes) // 2]

            buffer: list[str] = []
            current_block: int | None = None
            previous_line: _PdfLine | None = None

            def flush() -> None:
                _flush_paragraph(
                    blocks,
                    buffer,
                    page_number=page_number,
                    heading=heading,
                    ocr_derived=ocr_derived,
                    reconstructed=False,
                )

            for line in body_lines:
                text = line.text.strip()
                if not text:
                    continue
                is_heading = identify_heading(text) or (
                    not ocr_derived
                    and median_size > 0
                    and line.font_size >= median_size * 1.28
                    and len(text) <= 120
                    and not text.endswith(".")
                    and not _starts_list_item(text)
                )
                if is_heading:
                    flush()
                    heading = text
                    blocks.append(
                        ExtractionBlock(
                            kind="heading",
                            text=text,
                            page_number=page_number,
                            section_heading=heading,
                            ocr_derived=ocr_derived,
                        )
                    )
                    current_block = None
                    previous_line = None
                    continue
                new_block = (
                    current_block is not None
                    and line.block_number != current_block
                    and (
                        has_terminal_punctuation(buffer[-1])
                        or text[:1].isupper()
                    )
                )
                large_gap = (
                    previous_line is not None
                    and not ocr_derived
                    and line.y0 - previous_line.y1 > max(14.0, median_size * 1.8)
                )
                column_shift = (
                    previous_line is not None
                    and not ocr_derived
                    and abs(line.x0 - previous_line.x0) > max(120.0, page_sizes[page_index][0] * 0.25)
                )
                if buffer and (
                    new_block
                    or large_gap
                    or column_shift
                    or _starts_list_item(text)
                ):
                    flush()
                if buffer:
                    previous = buffer.pop()
                    buffer.append(_join_wrapped_lines(previous, text))
                else:
                    buffer.append(text)
                current_block = line.block_number
                previous_line = line
            flush()

            if table_rows:
                for row_text in table_rows:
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
        warnings.append(
            f"Scanned pages detected: {scanned_pages}; OCR text used on {ocr_pages} page(s)."
        )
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
            ) or identify_heading(text)
            if is_heading:
                current_heading = text
            blocks.append(
                ExtractionBlock(
                    kind="heading" if is_heading else "paragraph",
                    text=text,
                    section_heading=current_heading,
                    reconstructed="\n" in text,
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
