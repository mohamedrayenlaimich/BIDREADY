from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
from uuid import uuid4

from app.intelligence.classification.requirements import (
    RequirementCandidate,
    detect_requirements,
)
from app.intelligence.extraction.document import extract_document

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_DIR = Path(__file__).resolve().parent / "dataset"


@dataclass(frozen=True)
class ExpectedRequirement:
    id: str
    requirement_code: str | None
    category: str
    obligation_type: str
    page_number: int | None
    evidence_quotation: str


@dataclass(frozen=True)
class BenchmarkDocument:
    document_id: str
    title: str
    pdf_path: Path
    verified_by: str
    expected_requirements: list[ExpectedRequirement]


@dataclass(frozen=True)
class MatchedRequirement:
    expected: ExpectedRequirement
    predicted: RequirementCandidate
    match_kind: str  # "exact" or "approximate"
    similarity: float
    category_correct: bool
    obligation_correct: bool
    evidence_exact: bool
    page_correct: bool


@dataclass(frozen=True)
class DuplicateMatch:
    expected_id: str | None
    predicted: RequirementCandidate
    reason: str


@dataclass(frozen=True)
class BenchmarkMetrics:
    total_expected: int
    total_predicted: int
    matched_unique: int
    exact_evidence_matches: int
    approximate_matches: int
    duplicate_count: int
    precision: float
    recall: float
    f1_score: float
    category_accuracy: float
    obligation_type_accuracy: float
    duplicate_rate: float
    evidence_quotation_accuracy: float
    page_reference_accuracy: float


@dataclass(frozen=True)
class DocumentEvaluation:
    document_id: str
    title: str
    metrics: BenchmarkMetrics
    matched: list[MatchedRequirement] = field(default_factory=list)
    missing: list[ExpectedRequirement] = field(default_factory=list)
    extra_unmatched: list[RequirementCandidate] = field(default_factory=list)
    duplicates: list[DuplicateMatch] = field(default_factory=list)


@dataclass(frozen=True)
class BenchmarkReport:
    overall: BenchmarkMetrics
    documents: list[DocumentEvaluation]


def _normalize_text(text: str) -> str:
    return " ".join(text.casefold().split())


def _normalize_tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.casefold()))


def _similarity(a: str, b: str) -> float:
    na = _normalize_text(a)
    nb = _normalize_text(b)
    if na == nb:
        return 1.0
    seq_ratio = SequenceMatcher(None, na, nb).ratio()
    ta = _normalize_tokens(a)
    tb = _normalize_tokens(b)
    jaccard = len(ta & tb) / len(ta | tb) if (ta | tb) else 0.0
    return 0.6 * seq_ratio + 0.4 * jaccard


def load_dataset(dataset_dir: Path | None = None) -> list[BenchmarkDocument]:
    root = dataset_dir or DEFAULT_DATASET_DIR
    documents: list[BenchmarkDocument] = []
    for path in sorted(root.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        pdf_path = Path(payload["pdf_path"])
        if not pdf_path.is_absolute():
            pdf_path = BACKEND_ROOT / pdf_path
        expected = [
            ExpectedRequirement(
                id=item["id"],
                requirement_code=item.get("requirement_code"),
                category=item["category"],
                obligation_type=item["obligation_type"],
                page_number=item.get("page_number"),
                evidence_quotation=item["evidence_quotation"],
            )
            for item in payload["expected_requirements"]
        ]
        documents.append(
            BenchmarkDocument(
                document_id=payload["document_id"],
                title=payload.get("title", payload["document_id"]),
                pdf_path=pdf_path,
                verified_by=payload.get("verified_by", "Manual annotation"),
                expected_requirements=expected,
            )
        )
    return documents


def evaluate_document(doc: BenchmarkDocument) -> DocumentEvaluation:
    content = doc.pdf_path.read_bytes()
    extracted = extract_document(doc.pdf_path.name, content, ocr_enabled=False)
    predicted = detect_requirements(uuid4(), extracted.blocks)

    expected_by_norm = {
        _normalize_text(exp.evidence_quotation): exp
        for exp in doc.expected_requirements
    }
    matched_expected_ids: set[str] = set()
    matched: list[MatchedRequirement] = []
    duplicates: list[DuplicateMatch] = []
    unmatched_preds: list[RequirementCandidate] = []
    seen_pred_norms: set[str] = set()

    # Pass 1: exact normalized text matches
    for pred in predicted:
        pred_norm = _normalize_text(pred.evidence_excerpt)
        if pred_norm in seen_pred_norms:
            duplicates.append(
                DuplicateMatch(
                    expected_id=expected_by_norm[pred_norm].id if pred_norm in expected_by_norm else None,
                    predicted=pred,
                    reason="Identical normalized evidence_excerpt emitted more than once.",
                )
            )
            continue
        seen_pred_norms.add(pred_norm)

        exp = expected_by_norm.get(pred_norm)
        if exp is not None:
            if exp.id in matched_expected_ids:
                duplicates.append(
                    DuplicateMatch(
                        expected_id=exp.id,
                        predicted=pred,
                        reason=f"Multiple predictions matched ground-truth {exp.id}.",
                    )
                )
                continue
            matched_expected_ids.add(exp.id)
            matched.append(
                MatchedRequirement(
                    expected=exp,
                    predicted=pred,
                    match_kind="exact",
                    similarity=1.0,
                    category_correct=(pred.category == exp.category),
                    obligation_correct=(pred.obligation_type == exp.obligation_type),
                    evidence_exact=(pred.evidence_excerpt.strip() == exp.evidence_quotation.strip()),
                    page_correct=(pred.page_number == exp.page_number),
                )
            )
        else:
            unmatched_preds.append(pred)

    # Pass 2: approximate matches for remaining unmatched predictions/expectations
    remaining_expected = [
        exp for exp in doc.expected_requirements if exp.id not in matched_expected_ids
    ]
    still_unmatched: list[RequirementCandidate] = []
    for pred in unmatched_preds:
        best_exp: ExpectedRequirement | None = None
        best_sim = 0.0
        for exp in remaining_expected:
            sim = _similarity(pred.evidence_excerpt, exp.evidence_quotation)
            if sim > best_sim:
                best_sim = sim
                best_exp = exp
        if best_exp is not None and best_sim >= 0.78:
            if best_exp.id in matched_expected_ids:
                duplicates.append(
                    DuplicateMatch(
                        expected_id=best_exp.id,
                        predicted=pred,
                        reason=f"Approximate duplicate of ground-truth {best_exp.id} (sim={best_sim:.2f}).",
                    )
                )
            else:
                matched_expected_ids.add(best_exp.id)
                remaining_expected = [e for e in remaining_expected if e.id != best_exp.id]
                matched.append(
                    MatchedRequirement(
                        expected=best_exp,
                        predicted=pred,
                        match_kind="approximate",
                        similarity=best_sim,
                        category_correct=(pred.category == best_exp.category),
                        obligation_correct=(pred.obligation_type == best_exp.obligation_type),
                        evidence_exact=False,
                        page_correct=(pred.page_number == best_exp.page_number),
                    )
                )
        else:
            still_unmatched.append(pred)

    missing = [
        exp for exp in doc.expected_requirements if exp.id not in matched_expected_ids
    ]
    metrics = _compute_metrics(
        total_expected=len(doc.expected_requirements),
        total_predicted=len(predicted),
        matched=matched,
        duplicate_count=len(duplicates),
    )
    return DocumentEvaluation(
        document_id=doc.document_id,
        title=doc.title,
        metrics=metrics,
        matched=matched,
        missing=missing,
        extra_unmatched=still_unmatched,
        duplicates=duplicates,
    )


def _compute_metrics(
    *,
    total_expected: int,
    total_predicted: int,
    matched: list[MatchedRequirement],
    duplicate_count: int,
) -> BenchmarkMetrics:
    matched_unique = len(matched)
    exact_evidence = sum(1 for m in matched if m.evidence_exact)
    approx_matches = sum(1 for m in matched if m.match_kind == "approximate")
    cat_ok = sum(1 for m in matched if m.category_correct)
    obl_ok = sum(1 for m in matched if m.obligation_correct)
    page_ok = sum(1 for m in matched if m.page_correct)

    precision = matched_unique / total_predicted if total_predicted else 0.0
    recall = matched_unique / total_expected if total_expected else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    return BenchmarkMetrics(
        total_expected=total_expected,
        total_predicted=total_predicted,
        matched_unique=matched_unique,
        exact_evidence_matches=exact_evidence,
        approximate_matches=approx_matches,
        duplicate_count=duplicate_count,
        precision=precision,
        recall=recall,
        f1_score=f1,
        category_accuracy=(cat_ok / matched_unique if matched_unique else 0.0),
        obligation_type_accuracy=(obl_ok / matched_unique if matched_unique else 0.0),
        duplicate_rate=(duplicate_count / total_predicted if total_predicted else 0.0),
        evidence_quotation_accuracy=(exact_evidence / matched_unique if matched_unique else 0.0),
        page_reference_accuracy=(page_ok / matched_unique if matched_unique else 0.0),
    )


def run_benchmark(dataset_dir: Path | None = None) -> BenchmarkReport:
    docs = load_dataset(dataset_dir)
    evaluations = [evaluate_document(doc) for doc in docs]
    all_matched = [m for ev in evaluations for m in ev.matched]
    overall = _compute_metrics(
        total_expected=sum(ev.metrics.total_expected for ev in evaluations),
        total_predicted=sum(ev.metrics.total_predicted for ev in evaluations),
        matched=all_matched,
        duplicate_count=sum(ev.metrics.duplicate_count for ev in evaluations),
    )
    return BenchmarkReport(overall=overall, documents=evaluations)


def format_report(report: BenchmarkReport) -> str:
    lines: list[str] = []
    ov = report.overall
    lines.append("=== BidReady Phase 4.2 Extraction Validation Benchmark ===")
    lines.append(
        f"Overall ({len(report.documents)} document(s)): "
        f"Expected={ov.total_expected}, Predicted={ov.total_predicted}, "
        f"Matched={ov.matched_unique} (Exact={ov.exact_evidence_matches}, Approx={ov.approximate_matches}), "
        f"Duplicates={ov.duplicate_count}"
    )
    lines.append(
        f"  Precision:               {ov.precision:.2%}\n"
        f"  Recall:                  {ov.recall:.2%}\n"
        f"  F1 Score:                {ov.f1_score:.2%}\n"
        f"  Category Accuracy:       {ov.category_accuracy:.2%}\n"
        f"  Obligation Accuracy:     {ov.obligation_type_accuracy:.2%}\n"
        f"  Duplicate Rate:          {ov.duplicate_rate:.2%}\n"
        f"  Evidence Exactness:      {ov.evidence_quotation_accuracy:.2%}\n"
        f"  Page-Reference Accuracy: {ov.page_reference_accuracy:.2%}"
    )

    for doc in report.documents:
        m = doc.metrics
        lines.append("")
        lines.append(f"--- Document: {doc.document_id} ({doc.title}) ---")
        lines.append(
            f"Expected={m.total_expected}, Predicted={m.total_predicted}, "
            f"Matched={m.matched_unique} (Exact={m.exact_evidence_matches}, Approx={m.approximate_matches}), "
            f"P={m.precision:.2%}, R={m.recall:.2%}, F1={m.f1_score:.2%}, "
            f"Cat={m.category_accuracy:.2%}, Obl={m.obligation_type_accuracy:.2%}, "
            f"Dup={m.duplicate_rate:.2%}, Ev={m.evidence_quotation_accuracy:.2%}, "
            f"Page={m.page_reference_accuracy:.2%}"
        )

        lines.append(f"  Correctly detected ({len(doc.matched)}):")
        for item in doc.matched:
            tag = "EXACT" if item.match_kind == "exact" else f"APPROX({item.similarity:.2f})"
            lines.append(
                f"    [{tag}] {item.expected.id}: cat={item.predicted.category} "
                f"obl={item.predicted.obligation_type} p={item.predicted.page_number}"
            )

        lines.append(f"  Missing requirements ({len(doc.missing)}):")
        for exp in doc.missing:
            lines.append(f"    - {exp.id} (p{exp.page_number}, {exp.category}): {exp.evidence_quotation}")

        cat_obl_errors = [
            item for item in doc.matched if not item.category_correct or not item.obligation_correct
        ]
        lines.append(f"  Incorrect classifications ({len(cat_obl_errors)}):")
        for item in cat_obl_errors:
            lines.append(
                f"    - {item.expected.id}: expected ({item.expected.category}, {item.expected.obligation_type}) "
                f"got ({item.predicted.category}, {item.predicted.obligation_type})"
            )

        lines.append(f"  Duplicates ({len(doc.duplicates)}):")
        for dup in doc.duplicates:
            lines.append(f"    - {dup.reason}: {dup.predicted.evidence_excerpt[:100]}")

        ev_mismatches = [item for item in doc.matched if not item.evidence_exact]
        lines.append(f"  Evidence mismatches ({len(ev_mismatches)}):")
        for item in ev_mismatches:
            lines.append(
                f"    - {item.expected.id}: expected={item.expected.evidence_quotation!r} "
                f"got={item.predicted.evidence_excerpt!r}"
            )

        page_mismatches = [item for item in doc.matched if not item.page_correct]
        lines.append(f"  Page mismatches ({len(page_mismatches)}):")
        for item in page_mismatches:
            lines.append(
                f"    - {item.expected.id}: expected p{item.expected.page_number} "
                f"got p{item.predicted.page_number}"
            )

        if doc.extra_unmatched:
            lines.append(f"  Unmatched extra predictions ({len(doc.extra_unmatched)}):")
            for pred in doc.extra_unmatched:
                lines.append(f"    - [p{pred.page_number}][{pred.category}] {pred.evidence_excerpt}")

    return "\n".join(lines)
