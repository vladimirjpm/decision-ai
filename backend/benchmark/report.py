"""Reporting: console summary, JSON + HTML artifacts, and regression diff
against a saved baseline ("what changed after Decision Engine changes")."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .scoring import ScenarioResult


def _to_dicts(results: list[ScenarioResult]) -> list[dict]:
    return [asdict(r) for r in results]


def write_json(results: list[ScenarioResult], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_to_dicts(results), indent=2), encoding="utf-8")


def write_html(results: list[ScenarioResult], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        color = "#2e7d32" if r.passed else "#c62828"
        checks = "<br>".join(
            f"{'OK' if c.ok else 'X'} {c.name}: {c.detail}" for c in r.checks
        )
        rows.append(
            f"<tr><td><b>{r.id}</b><br><small>{r.description}</small></td>"
            f"<td style='color:{color};font-weight:700'>{status}</td>"
            f"<td>{r.confidence}</td>"
            f"<td style='font-size:12px'>{checks}</td>"
            f"<td style='font-size:12px'>{r.conclusion}</td></tr>"
        )
    passed = sum(1 for r in results if r.passed)
    html = (
        "<html><head><meta charset='utf-8'><title>Decision Benchmark</title></head>"
        "<body style='font-family:system-ui;max-width:1000px;margin:24px auto'>"
        f"<h1>Decision Benchmark</h1><p>{passed}/{len(results)} scenarios passed</p>"
        "<table border='1' cellpadding='8' cellspacing='0' "
        "style='border-collapse:collapse;width:100%'>"
        "<tr><th>Scenario</th><th>Status</th><th>Confidence</th>"
        "<th>Checks</th><th>Conclusion</th></tr>"
        + "".join(rows)
        + "</table></body></html>"
    )
    path.write_text(html, encoding="utf-8")


def print_summary(results: list[ScenarioResult]) -> bool:
    all_passed = True
    for r in results:
        mark = "PASS" if r.passed else "FAIL"
        print(f"[{mark}] {r.id:<12} confidence={r.confidence}")
        for c in r.checks:
            if not c.ok:
                print(f"        - {c.name}: {c.detail}")
        all_passed = all_passed and r.passed
    passed = sum(1 for r in results if r.passed)
    print(f"\n{passed}/{len(results)} scenarios passed")
    return all_passed


# --- regression baseline ---------------------------------------------------


def _snapshot(results: list[ScenarioResult]) -> dict:
    return {
        r.id: {
            "confidence": r.confidence,
            "accepted": r.accepted,
            "contradicts": r.contradicts,
            "rejected": r.rejected,
            "supporting": r.supporting,
            "conclusion": r.conclusion,
        }
        for r in results
    }


def save_baseline(results: list[ScenarioResult], path: Path) -> None:
    path.write_text(json.dumps(_snapshot(results), indent=2), encoding="utf-8")


def diff_baseline(results: list[ScenarioResult], path: Path) -> list[str]:
    """Return human-readable changes vs the saved baseline. Empty = no change."""
    if not path.exists():
        return ["(no baseline yet — run with --update-baseline to set one)"]
    baseline = json.loads(path.read_text(encoding="utf-8"))
    current = _snapshot(results)
    changes: list[str] = []

    for sid, cur in current.items():
        old = baseline.get(sid)
        if old is None:
            changes.append(f"{sid}: NEW scenario")
            continue
        if old["confidence"] != cur["confidence"]:
            changes.append(
                f"{sid}: confidence {old['confidence']} -> {cur['confidence']}"
            )
        for field in ("accepted", "contradicts", "rejected", "supporting"):
            if old[field] != cur[field]:
                changes.append(f"{sid}: {field} {old[field]} -> {cur[field]}")
        if old["conclusion"] != cur["conclusion"]:
            changes.append(f"{sid}: conclusion text changed")

    for sid in baseline:
        if sid not in current:
            changes.append(f"{sid}: REMOVED scenario")

    return changes
