"""Confidence calibration — the headline evaluation metric (ADR-009).

Calibration asks: when the engine says p, is it right ~p of the time? Measured
over realized outcomes with the Brier score and a reliability table (and ECE).

This is a SEPARATE harness from scoring.py (regression / ground-truth verdicts).
It shares runner.py: it consumes the per-scenario confidence that run_all already
produces, joined with the realized `outcome` from the dataset.

Honesty note: with a handful of scenarios this is statistically weak — the value
now is that the machinery is correct and reproducible. It becomes meaningful as
the labeled dataset grows (real cases, or a real LLM engine).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from .scoring import ScenarioResult

# outcome string -> realized truth (1.0 right, 0.0 wrong). Anything else (e.g.
# "unknown" / null) is "not yet known" and excluded from calibration.
_OUTCOME = {"correct": 1.0, "incorrect": 0.0}


@dataclass
class CalibrationPoint:
    id: str
    confidence: float
    outcome: float


@dataclass
class ReliabilityBin:
    lo: float
    hi: float
    count: int
    mean_confidence: float | None
    observed_rate: float | None


@dataclass
class CalibrationReport:
    n: int
    brier: float | None
    ece: float | None
    bins: list[ReliabilityBin]
    points: list[CalibrationPoint]
    skipped: int  # scenarios with no known outcome


def build_pairs(
    scenarios: list[dict], results: list[ScenarioResult]
) -> tuple[list[CalibrationPoint], int]:
    by_id = {s["id"]: s for s in scenarios}
    points: list[CalibrationPoint] = []
    skipped = 0
    for r in results:
        outcome = by_id.get(r.id, {}).get("outcome")
        truth = _OUTCOME.get(outcome) if outcome is not None else None
        if truth is None or r.confidence is None:
            skipped += 1
            continue
        points.append(CalibrationPoint(r.id, r.confidence, truth))
    return points, skipped


def calibrate(
    points: list[CalibrationPoint], skipped: int = 0, n_bins: int = 5
) -> CalibrationReport:
    n = len(points)
    if n == 0:
        return CalibrationReport(0, None, None, [], [], skipped)

    brier = round(sum((p.confidence - p.outcome) ** 2 for p in points) / n, 4)

    width = 1.0 / n_bins
    bins: list[ReliabilityBin] = []
    ece = 0.0
    for i in range(n_bins):
        lo, hi = i * width, (i + 1) * width
        # last bin is inclusive of 1.0
        in_bin = [
            p
            for p in points
            if (p.confidence >= lo and (p.confidence < hi or (i == n_bins - 1 and p.confidence <= hi)))
        ]
        if in_bin:
            mean_conf = round(sum(p.confidence for p in in_bin) / len(in_bin), 4)
            obs = round(sum(p.outcome for p in in_bin) / len(in_bin), 4)
            ece += (len(in_bin) / n) * abs(mean_conf - obs)
            bins.append(ReliabilityBin(lo, hi, len(in_bin), mean_conf, obs))
        else:
            bins.append(ReliabilityBin(lo, hi, 0, None, None))

    return CalibrationReport(n, brier, round(ece, 4), bins, points, skipped)


# --- rendering -------------------------------------------------------------


def to_dict(report: CalibrationReport) -> dict:
    return asdict(report)


def print_calibration(report: CalibrationReport) -> None:
    print("\n=== Confidence calibration ===")
    if report.n == 0:
        print("No labeled outcomes — nothing to calibrate.")
        return
    print(f"N={report.n} (skipped {report.skipped} without known outcome)")
    print(f"Brier score: {report.brier}  (lower is better; 0 = perfect)")
    print(f"ECE: {report.ece}  (expected calibration error; lower is better)")
    print("Reliability (confidence bin -> observed correct rate):")
    for b in report.bins:
        if b.count:
            print(
                f"  [{b.lo:.1f},{b.hi:.1f}) n={b.count} "
                f"mean_conf={b.mean_confidence} observed={b.observed_rate}"
            )
    if report.n < 20:
        print("NOTE: N is small — calibration is indicative only, not reliable yet.")


def write_html(report: CalibrationReport, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if report.n == 0:
        path.write_text("<html><body><p>No labeled outcomes.</p></body></html>", "utf-8")
        return
    rows = []
    for b in report.bins:
        if not b.count:
            continue
        rows.append(
            f"<tr><td>[{b.lo:.1f}, {b.hi:.1f})</td><td>{b.count}</td>"
            f"<td>{b.mean_confidence}</td><td>{b.observed_rate}</td></tr>"
        )
    warn = (
        "<p style='color:#c62828'>N is small — indicative only, not reliable yet.</p>"
        if report.n < 20
        else ""
    )
    html = (
        "<html><head><meta charset='utf-8'><title>Confidence Calibration</title></head>"
        "<body style='font-family:system-ui;max-width:760px;margin:24px auto'>"
        "<h1>Confidence Calibration</h1>"
        f"<p>N={report.n} (skipped {report.skipped}) · "
        f"Brier <b>{report.brier}</b> · ECE <b>{report.ece}</b> (lower is better)</p>"
        f"{warn}"
        "<table border='1' cellpadding='8' cellspacing='0' "
        "style='border-collapse:collapse'>"
        "<tr><th>Confidence bin</th><th>N</th><th>Mean confidence</th>"
        "<th>Observed correct rate</th></tr>" + "".join(rows) + "</table>"
        "<p style='color:#888;font-size:13px'>Perfect calibration: mean confidence "
        "≈ observed rate in every bin.</p>"
        "</body></html>"
    )
    path.write_text(html, encoding="utf-8")
