from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import textwrap
from typing import Literal

from docx import Document
from docx.shared import Pt
import pymupdf

from app.models.organization import Organization
from app.models.tender import Tender
from app.schemas.bid_assistant import BidResponseOut, ProposalSectionOut

ExportFormat = Literal["pdf", "docx"]
ExportKind = Literal["proposal", "responses", "evidence"]

DRAFT_DISCLAIMER = (
    "DRAFT BID PREPARATION PACKAGE — Requires human review and approval before submission. "
    "No automatic tender submission is performed. All statements must be verified against "
    "original supporting company documents."
)


def export_proposal_package(
    *,
    organization: Organization,
    tender: Tender,
    sections: list[ProposalSectionOut],
    responses: list[BidResponseOut],
    export_format: ExportFormat,
    export_kind: ExportKind,
) -> tuple[bytes, str, str]:
    generated_at = datetime.now(timezone.utc)
    if export_format == "pdf":
        content = _render_pdf(
            organization=organization,
            tender=tender,
            sections=sections,
            responses=responses,
            export_kind=export_kind,
            generated_at=generated_at,
        )
        filename = f"bidready-{export_kind}-{tender.id}.pdf"
        return content, "application/pdf", filename

    content = _render_docx(
        organization=organization,
        tender=tender,
        sections=sections,
        responses=responses,
        export_kind=export_kind,
        generated_at=generated_at,
    )
    filename = f"bidready-{export_kind}-{tender.id}.docx"
    return (
        content,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename,
    )


def _render_pdf(
    *,
    organization: Organization,
    tender: Tender,
    sections: list[ProposalSectionOut],
    responses: list[BidResponseOut],
    export_kind: ExportKind,
    generated_at: datetime,
) -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page()
    y = 52

    def add_watermark(p: pymupdf.Page) -> None:
        p.insert_text(
            (410, 28),
            "STATUS: DRAFT",
            fontsize=9,
            color=(0.55, 0.25, 0.1),
        )

    add_watermark(page)

    def write(text: str, *, size: int = 10, indent: int = 0) -> None:
        nonlocal page, y
        for raw_line in (text or "").splitlines() or [""]:
            wrapped = textwrap.wrap(raw_line, width=max(30, 94 - indent)) or [""]
            for line in wrapped:
                if y > 770:
                    page = pdf.new_page()
                    add_watermark(page)
                    y = 52
                page.insert_text((50 + indent, y), line, fontsize=size)
                y += size + 5

    title_map = {
        "proposal": "BidReady Draft Proposal Package",
        "responses": "BidReady Requirement Response Summary",
        "evidence": "BidReady Supporting Evidence Index",
    }
    write(title_map[export_kind], size=17)
    y += 4
    write(f"Organization: {organization.name}", size=11)
    write(f"Tender: {tender.title}", size=11)
    if tender.reference_number:
        write(f"Reference: {tender.reference_number}")
    write(f"Generated: {generated_at.isoformat()}")
    write(DRAFT_DISCLAIMER, size=9)
    y += 8

    if export_kind == "proposal":
        for section in sections:
            write(f"{section.sort_order}. {section.title} [{section.status}]", size=13)
            if section.content:
                write(section.content, indent=10)
            else:
                write("[INCOMPLETE SECTION — Human input required]", indent=10)
            for item in section.missing_information:
                write(f"Missing info: {item}", size=9, indent=14)
            if section.source_document_ids:
                write(
                    "Source documents: "
                    + ", ".join(str(doc_id) for doc_id in section.source_document_ids),
                    size=9,
                    indent=14,
                )
            write(
                f"Origin: {'AI-generated (' + (section.ai_model or section.ai_provider) + ')' if section.is_ai_generated else 'Rule-based grounded assembly'}",
                size=9,
                indent=14,
            )
            y += 6

    elif export_kind == "responses":
        if not responses:
            write("No requirement responses have been generated yet.")
        for resp in responses:
            write(
                f"{resp.requirement_title} [{resp.requirement_category}] — "
                f"Review: {resp.review_status} | Gen: {resp.generation_status}",
                size=12,
            )
            if resp.draft_text:
                write(resp.draft_text, indent=10)
            else:
                write("No grounded draft generated; human input required.", indent=10)
            for m in resp.missing_information:
                write(f"Missing info: {m}", size=9, indent=14)
            for ev in resp.evidence:
                page_label = f" (page {ev.source_page})" if ev.source_page else ""
                write(
                    f"Source [{ev.source_kind}]: {ev.document_name or 'Organization profile'}{page_label}",
                    size=9,
                    indent=14,
                )
            y += 6

    else:  # evidence
        if not responses:
            write("No supporting evidence links recorded yet.")
        for resp in responses:
            write(f"Requirement: {resp.requirement_title} ({resp.review_status})", size=12)
            if not resp.evidence:
                write("No supporting evidence linked.", indent=10)
            for ev in resp.evidence:
                page_label = f", page {ev.source_page}" if ev.source_page else ""
                write(
                    f"- [{ev.source_kind}] {ev.document_name or 'Organization profile'}{page_label}",
                    indent=10,
                )
                if ev.source_excerpt:
                    write(f"Excerpt: {ev.source_excerpt}", size=9, indent=18)
            y += 6

    content = pdf.tobytes()
    pdf.close()
    return content


def _render_docx(
    *,
    organization: Organization,
    tender: Tender,
    sections: list[ProposalSectionOut],
    responses: list[BidResponseOut],
    export_kind: ExportKind,
    generated_at: datetime,
) -> bytes:
    doc = Document()
    title_map = {
        "proposal": "BidReady Draft Proposal Package (DRAFT)",
        "responses": "BidReady Requirement Response Summary (DRAFT)",
        "evidence": "BidReady Supporting Evidence Index (DRAFT)",
    }
    doc.add_heading(title_map[export_kind], level=0)
    meta = doc.add_paragraph()
    meta.add_run(f"Organization: {organization.name}\n").bold = True
    meta.add_run(f"Tender: {tender.title}\n")
    if tender.reference_number:
        meta.add_run(f"Reference: {tender.reference_number}\n")
    meta.add_run(f"Generated: {generated_at.isoformat()}\n")
    disclaimer_p = doc.add_paragraph(DRAFT_DISCLAIMER)
    if disclaimer_p.runs:
        disclaimer_p.runs[0].font.size = Pt(9)

    if export_kind == "proposal":
        for section in sections:
            doc.add_heading(f"{section.sort_order}. {section.title} [{section.status}]", level=1)
            if section.content:
                doc.add_paragraph(section.content)
            else:
                doc.add_paragraph("[INCOMPLETE SECTION — Human input required]")
            for item in section.missing_information:
                doc.add_paragraph(f"Missing information: {item}", style="List Bullet")
            if section.source_document_ids:
                doc.add_paragraph(
                    "Source Document IDs: "
                    + ", ".join(str(doc_id) for doc_id in section.source_document_ids)
                )
    elif export_kind == "responses":
        if not responses:
            doc.add_paragraph("No requirement responses have been generated yet.")
        for resp in responses:
            doc.add_heading(
                f"{resp.requirement_title} [{resp.review_status}]",
                level=1,
            )
            doc.add_paragraph(
                f"Category: {resp.requirement_category} | Generation: {resp.generation_status} | "
                f"Provider: {resp.ai_provider}"
            )
            if resp.draft_text:
                doc.add_paragraph(resp.draft_text)
            else:
                doc.add_paragraph("No grounded draft generated; human input required.")
            for m in resp.missing_information:
                doc.add_paragraph(f"Missing information: {m}", style="List Bullet")
            for ev in resp.evidence:
                page_label = f" (page {ev.source_page})" if ev.source_page else ""
                doc.add_paragraph(
                    f"Source [{ev.source_kind}]: {ev.document_name or 'Organization profile'}{page_label}",
                    style="List Bullet",
                )
    else:
        if not responses:
            doc.add_paragraph("No supporting evidence links recorded yet.")
        for resp in responses:
            doc.add_heading(f"{resp.requirement_title} ({resp.review_status})", level=1)
            if not resp.evidence:
                doc.add_paragraph("No supporting evidence linked.")
            for ev in resp.evidence:
                page_label = f", page {ev.source_page}" if ev.source_page else ""
                doc.add_paragraph(
                    f"[{ev.source_kind}] {ev.document_name or 'Organization profile'}{page_label}",
                    style="List Bullet",
                )
                if ev.source_excerpt:
                    doc.add_paragraph(f"Excerpt: {ev.source_excerpt}")

    output = BytesIO()
    doc.save(output)
    return output.getvalue()
