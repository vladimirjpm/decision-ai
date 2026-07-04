r"""Gate wrapper around tests/eval/synthetic/run_regression_eval.py (ADR-019/ADR-023).

Exists because a masked failure reached the ADR-023 Phase 1 ledger once: a
relative python.exe path plus a `| tail` pipeline turned a bash exit-127 into
an apparent "completed (exit code 0)". This script removes every place that
class of mistake can hide:

  1. Runs the runner as a subprocess with its OWN exit code checked directly
     (no pipe to tail/grep/tee that would substitute a different command's
     exit code). Output is echoed live AND saved to a log file.
  2. Confirms the run artifact (runs/regression-<split>-<retriever>.json) was
     actually rewritten (mtime advanced past the moment this script started) —
     catches "runner never ran, stale file from a previous run" silently.
  3. Parses the artifact and asserts case count and gold_version/holdout_version
     match what you expected BEFORE spending money — catches "ran against the
     wrong gold file" (stale rotation, wrong branch, etc).

Only wraps the two gate-relevant invocations: full LIVE dev, and LIVE holdout
aggregate (no --details — that still must be a deliberate, separate,
by-hand decision because it burns cases).

Usage (from backend/):

    .\.venv\Scripts\python.exe scripts\run_regression_gate.py --split dev --expect-cases 25 --expect-version 10
    .\.venv\Scripts\python.exe scripts\run_regression_gate.py --split holdout --expect-cases 8 --expect-version 7

Exit code: non-zero on ANY of — subprocess failure, missing/stale artifact,
case-count mismatch, version mismatch, or the runner's own FAIL/XPASS count.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
RUNNER = BACKEND_DIR / "tests" / "eval" / "synthetic" / "run_regression_eval.py"
RUNS_DIR = BACKEND_DIR / "tests" / "eval" / "synthetic" / "runs"
PYTHON = BACKEND_DIR / ".venv" / "Scripts" / "python.exe"


def _record_path(split: str, retriever: str) -> Path:
    return RUNS_DIR / f"regression-{split}-{retriever}.json"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--split", choices=["dev", "holdout"], required=True)
    p.add_argument("--expect-cases", type=int, required=True)
    p.add_argument("--expect-version", type=int, required=True,
                    help="expected gold_version (dev) or holdout_version (holdout)")
    p.add_argument("--retriever", default="embedding")
    p.add_argument("--log", default=None, help="path to save full stdout/stderr (default: scripts/.gate-logs/<split>-<ts>.log)")
    args = p.parse_args()

    if not PYTHON.exists():
        print(f"FATAL: {PYTHON} not found — this script must be run with cwd={BACKEND_DIR}", file=sys.stderr)
        return 2

    record_path = _record_path(args.split, args.retriever)
    before_mtime = record_path.stat().st_mtime if record_path.exists() else None

    cmd = [str(PYTHON), str(RUNNER)]
    if args.split == "holdout":
        cmd.append("--holdout")

    log_path = Path(args.log) if args.log else (
        Path(__file__).parent / ".gate-logs" / f"{args.split}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.log"
    )
    log_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"RUNNING: {' '.join(cmd)}  (cwd={BACKEND_DIR})")
    print(f"LOGGING to {log_path}")
    with open(log_path, "w", encoding="utf-8") as logf:
        proc = subprocess.run(cmd, cwd=BACKEND_DIR, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        logf.write(proc.stdout)
        print(proc.stdout)
    returncode = proc.returncode

    if returncode != 0:
        print(f"GATE FAIL: runner exited {returncode} (FAIL/XPASS count, or a crash — see {log_path})",
              file=sys.stderr)
        return returncode

    if not record_path.exists():
        print(f"GATE FAIL: expected artifact {record_path} does not exist after a reported-clean run",
              file=sys.stderr)
        return 3
    after_mtime = record_path.stat().st_mtime
    if before_mtime is not None and after_mtime <= before_mtime:
        print(f"GATE FAIL: {record_path} was NOT rewritten (mtime unchanged) — "
              f"the runner did not actually execute; this is the exact failure mode "
              f"that produced the earlier masked-success incident", file=sys.stderr)
        return 4

    data = json.loads(record_path.read_text(encoding="utf-8"))
    n_records = len(data.get("records", []))
    version_key = "holdout_version" if args.split == "holdout" else "gold_version"
    actual_version = data.get(version_key)

    problems = []
    if n_records != args.expect_cases:
        problems.append(f"case count {n_records} != expected {args.expect_cases}")
    if actual_version != args.expect_version:
        problems.append(f"{version_key} {actual_version} != expected {args.expect_version}")

    if problems:
        print("GATE FAIL: " + "; ".join(problems), file=sys.stderr)
        return 5

    print(f"GATE PASS: {record_path.name} — {n_records} records, {version_key}={actual_version}, "
          f"runner exit 0 (no FAIL/XPASS)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
