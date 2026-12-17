from __future__ import annotations

from tests.benchmark.evaluator import format_report, run_benchmark


def test_extraction_benchmark_is_reproducible_and_meets_baseline() -> None:
    report = run_benchmark()
    assert len(report.documents) >= 1

    sample_doc = next(d for d in report.documents if d.document_id == "bdr-it-2026-014")
    m = sample_doc.metrics
    assert m.total_expected == 31
    assert m.total_predicted == 31
    assert m.matched_unique == 31
    assert m.exact_evidence_matches == 31
    assert m.approximate_matches == 0
    assert m.duplicate_count == 0
    assert m.precision == 1.0
    assert m.recall == 1.0
    assert m.f1_score == 1.0
    assert m.category_accuracy == 1.0
    assert m.obligation_type_accuracy == 1.0
    assert m.duplicate_rate == 0.0
    assert m.evidence_quotation_accuracy == 1.0
    assert m.page_reference_accuracy == 1.0

    # Ensure report formatting is readable and includes key sections
    rendered = format_report(report)
    assert "BidReady Phase 4.2 Extraction Validation Benchmark" in rendered
    assert "bdr-it-2026-014" in rendered
    assert "Precision:" in rendered
    assert "Recall:" in rendered
    assert "F1 Score:" in rendered


def test_synthetic_french_benchmark_passes_without_regressing_english() -> None:
    report = run_benchmark()
    french_doc = next(
        d for d in report.documents if d.document_id == "fr-synthetic-2026-001"
    )
    m = french_doc.metrics
    assert m.total_expected == 14
    assert m.total_predicted == 14
    assert m.matched_unique == 14
    assert m.exact_evidence_matches == 14
    assert m.approximate_matches == 0
    assert m.duplicate_count == 0
    assert m.precision == 1.0
    assert m.recall == 1.0
    assert m.f1_score == 1.0
    assert m.category_accuracy == 1.0
    assert m.obligation_type_accuracy == 1.0
    assert m.evidence_quotation_accuracy == 1.0
    assert m.page_reference_accuracy == 1.0
