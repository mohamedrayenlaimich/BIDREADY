from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from app.intelligence.classification.requirements import detect_requirements
from app.intelligence.extraction.document import extract_document

FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "BidReady_Sample_Tender_IT_Equipment.pdf"
)


def _find_req(reqs, substring: str):
    matches = [r for r in reqs if substring in r.evidence_excerpt]
    assert len(matches) == 1, f"Expected 1 match for {substring!r}, got {len(matches)}"
    return matches[0]


def test_sample_tender_extraction_complete_sentences_and_categories() -> None:
    content = FIXTURE_PATH.read_bytes()
    extracted = extract_document("BidReady_Sample_Tender_IT_Equipment.pdf", content, ocr_enabled=False)
    reqs = detect_requirements(uuid4(), extracted.blocks)

    # All 31 expected requirement items are identifiable with zero duplicates
    assert len(reqs) == 31
    excerpts = [r.evidence_excerpt for r in reqs]
    assert len(excerpts) == len(set(excerpts))

    # Every extracted excerpt must be an exact substring of the extracted document text
    assert all(r.evidence_excerpt in extracted.text for r in reqs)
    # Titles are concise summaries distinct from full long excerpts (no identical duplication)
    assert all(len(r.title) <= 110 for r in reqs)

    # 1. Previously fragmented sentences are now complete and preserve requirement codes
    a3 = _find_req(reqs, "not insolvent and is not subject to liquidation proceedings.")
    assert a3.requirement_code == "A3"
    assert a3.category == "ADMINISTRATIVE"
    assert a3.obligation_type == "mandatory"
    assert a3.mandatory is True
    assert a3.page_number == 2

    a5 = _find_req(reqs, "at least two completed IT equipment supply contracts during the last five years")
    assert a5.requirement_code == "A5"
    assert a5.category == "ELIGIBILITY"
    assert a5.obligation_type == "mandatory"
    assert a5.mandatory is True
    assert a5.page_number == 2

    a6 = _find_req(reqs, "manufacturer authorization or an authorized reseller certificate")
    assert a6.requirement_code == "A6"
    assert a6.category == "ELIGIBILITY"
    assert a6.obligation_type == "conditional"
    assert a6.condition_text is not None and "where applicable" in a6.condition_text.lower()
    assert a6.mandatory is False
    assert a6.page_number == 2

    a4 = _find_req(reqs, "signed offer letter identifying the tender reference and the total offer price.")
    assert a4.requirement_code == "A4"
    assert a4.category == "ADMINISTRATIVE"
    assert a4.obligation_type == "mandatory"

    a7 = _find_req(reqs, "confirm acceptance of the 30-calendar-day delivery and installation period.")
    assert a7.requirement_code == "A7"
    assert a7.category == "ADMINISTRATIVE"
    assert a7.obligation_type == "mandatory"

    # 2. Previously missing technical requirements T3 and T4 are extracted
    t3 = _find_req(reqs, "new, unused and from the current manufacturer product line.")
    assert t3.requirement_code == "T3"
    assert t3.category == "TECHNICAL"
    assert t3.obligation_type == "mandatory"
    assert t3.mandatory is True
    assert t3.page_number == 2

    t4 = _find_req(reqs, "delivery, installation, configuration and acceptance-testing methodology.")
    assert t4.requirement_code == "T4"
    assert t4.category == "TECHNICAL"
    assert t4.obligation_type == "mandatory"
    assert t4.mandatory is True
    assert t4.page_number == 2

    t5 = _find_req(reqs, "warranty statement identifying warranty duration, coverage and support contact procedure.")
    assert t5.requirement_code == "T5"
    assert t5.category == "TECHNICAL"
    assert t5.obligation_type == "mandatory"
    assert t5.mandatory is True

    # 3. Financial requirements are classified as FINANCIAL (not TECHNICAL/SUBMISSION)
    for snippet in (
        "submit prices in Tunisian dinars (TND).",
        "identify unit price, quantity, line total, applicable taxes and grand total.",
        "include delivery, installation, configuration, training and warranty obligations.",
        "financial offer must remain valid for 90 calendar days",
    ):
        fin = _find_req(reqs, snippet)
        assert fin.category == "FINANCIAL"
        assert fin.obligation_type == "mandatory"
        assert fin.mandatory is True
        assert fin.page_number == 2

    # 4. Evaluation criteria are classified as EVALUATION and non-mandatory
    for snippet in (
        "Technical compliance and quality 40 points",
        "Relevant experience 20 points",
        "Delivery and implementation plan 10 points",
        "Financial offer 30 points",
    ):
        ev = _find_req(reqs, snippet)
        assert ev.category == "EVALUATION"
        assert ev.obligation_type == "evaluation"
        assert ev.mandatory is False
        assert ev.page_number == 3

    # 5. Submission instructions are classified as SUBMISSION
    sub_pdf = _find_req(reqs, "searchable PDF files.")
    assert sub_pdf.category == "SUBMISSION"
    assert sub_pdf.obligation_type == "mandatory"
    assert sub_pdf.mandatory is True
    assert sub_pdf.page_number == 3

    sub_subj = _find_req(reqs, "BDR-IT-2026-014")
    assert sub_subj.category == "SUBMISSION"
    assert sub_subj.obligation_type == "mandatory"
    assert sub_subj.mandatory is True

    sub_late = _find_req(reqs, "Late submissions may be rejected.")
    assert sub_late.category == "SUBMISSION"
    assert sub_late.obligation_type == "optional"
    assert sub_late.mandatory is False

    sub_clar = _find_req(reqs, "Clarification questions must quote the relevant section and paragraph number.")
    assert sub_clar.category == "SUBMISSION"
    assert sub_clar.obligation_type == "mandatory"
    assert sub_clar.mandatory is True

    # 6. Contract conditions are separated into LEGAL / contractual (not TECHNICAL or SUBMISSION)
    for snippet in (
        "Payment: 30% after delivery",
        "Inspection: The procuring entity may inspect equipment before acceptance. Non-compliant or damaged items must be replaced by the supplier at no additional cost.",
        "Warranty: The supplier must coordinate warranty repairs and provide a response to support requests within two business days.",
        "Confidentiality: The supplier must protect any organizational information accessed during installation and must not disclose it to third parties.",
        "Acceptance: Final acceptance will be issued",
    ):
        cond = _find_req(reqs, snippet)
        assert cond.category == "LEGAL"
        assert cond.obligation_type == "contractual"
        assert cond.page_number == 3

    # 7. Bidder declaration retains its stated condition
    decl = _find_req(reqs, "I/We certify that the information provided in this offer is accurate")
    assert decl.category == "ADMINISTRATIVE"
    assert decl.obligation_type == "conditional"
    assert decl.condition_text is not None and "subject to" in decl.condition_text.lower()
    assert decl.page_number == 4
