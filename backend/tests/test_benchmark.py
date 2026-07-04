"""Regression gate: the scripted engine must satisfy the benchmark ground truth.

When a real engine is wired (Phase 5), point this (or a marked variant) at it to
measure real reasoning against the same expected results.
"""

from benchmark.calibration import build_pairs, calibrate
from benchmark.runner import load_scenarios, run_all
from app.infrastructure.reasoning.scripted import ScriptedReasoningEngine


def test_scripted_engine_passes_all_benchmark_scenarios():
    results = run_all(ScriptedReasoningEngine())
    assert results, "no scenarios loaded"
    failed = [r.id for r in results if not r.passed]
    assert not failed, f"benchmark scenarios failed: {failed}"


def test_calibration_computes_brier_over_labeled_outcomes():
    results = run_all(ScriptedReasoningEngine())
    points, skipped = build_pairs(load_scenarios(), results)
    report = calibrate(points, skipped)
    assert report.n == 5  # all five scenarios are labeled
    assert report.brier is not None and 0.0 <= report.brier <= 1.0
    assert report.ece is not None and 0.0 <= report.ece <= 1.0
    # bins partition every point exactly once
    assert sum(b.count for b in report.bins) == report.n
