from __future__ import annotations

import argparse
from pathlib import Path

from tests.benchmark.evaluator import format_report, run_benchmark


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the BidReady Phase 4.2 Extraction Validation Benchmark."
    )
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        default=None,
        help="Optional path to a benchmark dataset directory containing ground-truth JSON files.",
    )
    args = parser.parse_args()
    report = run_benchmark(args.dataset_dir)
    print(format_report(report))


if __name__ == "__main__":
    main()
