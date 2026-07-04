"""CLI: run the Decision Benchmark with one command.

    python -m benchmark                  # run scripted engine, report + regression diff
    python -m benchmark --update-baseline
    python -m benchmark --engine llm     # once a real engine is wired (Phase 5)

Exit code is non-zero if any expectation fails — so it doubles as a CI gate.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.application.ports import ReasoningEngine
from app.infrastructure.reasoning.llm import LlmReasoningEngine
from app.infrastructure.reasoning.scripted import ScriptedReasoningEngine

from . import calibration
from .report import diff_baseline, print_summary, save_baseline, write_html, write_json
from .runner import load_scenarios, run_all

HERE = Path(__file__).parent
BASELINE = HERE / "baseline.json"


def _engine(name: str) -> ReasoningEngine:
    if name == "llm":
        return LlmReasoningEngine()
    return ScriptedReasoningEngine()


def main() -> int:
    parser = argparse.ArgumentParser(prog="benchmark")
    parser.add_argument("--engine", default="scripted", choices=["scripted", "llm"])
    parser.add_argument("--report-dir", default=str(HERE / "reports"))
    parser.add_argument("--update-baseline", action="store_true")
    args = parser.parse_args()

    results = run_all(_engine(args.engine))

    report_dir = Path(args.report_dir)
    write_json(results, report_dir / "benchmark.json")
    write_html(results, report_dir / "benchmark.html")

    all_passed = print_summary(results)

    print("\nChanges vs baseline:")
    for line in diff_baseline(results, BASELINE):
        print(f"  {line}")

    # Calibration (separate harness, shares the runner): score confidence
    # against realized outcomes from the dataset.
    points, skipped = calibration.build_pairs(load_scenarios(), results)
    cal = calibration.calibrate(points, skipped)
    (report_dir / "calibration.json").write_text(
        json.dumps(calibration.to_dict(cal), indent=2), encoding="utf-8"
    )
    calibration.write_html(cal, report_dir / "calibration.html")
    calibration.print_calibration(cal)

    if args.update_baseline:
        save_baseline(results, BASELINE)
        print(f"\nBaseline updated: {BASELINE}")

    print(f"\nReports: {report_dir / 'benchmark.html'}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
