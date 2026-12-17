# BidReady Phase 4.2 Extraction Validation Benchmark

Repeatable evaluation framework for measuring PDF extraction and requirement classification quality against manually verified ground-truth annotations.

## Running the Benchmark

From `bidready/backend`:

```powershell
.\.venv\Scripts\python.exe -m tests.benchmark.run_benchmark
```

Or via `pytest`:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_extraction_benchmark.py
```

## Adding Another Tender Document

1. Place the tender PDF fixture in `tests/fixtures/` (or `tests/benchmark/dataset/`).
2. Manually review every page of the PDF and create a new JSON file in `tests/benchmark/dataset/<document_id>.json`:

```json
{
  "document_id": "unique-doc-id",
  "title": "Human-readable tender title",
  "pdf_path": "tests/fixtures/your_tender.pdf",
  "verified_by": "Reviewer name / date",
  "expected_requirements": [
    {
      "id": "REQ-1",
      "requirement_code": "A1",
      "category": "ADMINISTRATIVE",
      "obligation_type": "mandatory",
      "page_number": 1,
      "evidence_quotation": "Exact verbatim text from the PDF."
    }
  ]
}
```

3. Re-run `.\.venv\Scripts\python.exe -m tests.benchmark.run_benchmark` to see overall and per-document metrics.

## Current Datasets and Limits

- `bdr-it-2026-014`: English simulated IT-equipment tender fixture, manually annotated.
- `fr-synthetic-2026-001`: synthetic French regression fixture covering categories, conditional/optional/contractual obligations, prohibition and negation. It is not the confidential uploaded French tender and does not replace human validation of that document.
