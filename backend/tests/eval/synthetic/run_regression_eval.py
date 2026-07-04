r"""Level 3 — controlled regression runner (real LLM, MANUAL, not CI) — ADR-019.

Runs the full production chain (embedding retrieval + real LLM engine) against
the synthetic corpus and scores every gold case DETERMINISTICALLY: verdict
regexes, confidence bands, accepted-evidence counts, and fact-anchored
citation checks (required/forbidden facts resolved to chunk ids via the
manifest — the truth layer, not the LLM's own text).

Run from backend/ (needs ANTHROPIC_API_KEY / .env):

    .\.venv\Scripts\python.exe tests/eval/synthetic/run_regression_eval.py            # LIVE dev (~21 calls, $)
    ... --case ver-001                 # one case
    ... --replay                       # rescore saved evidence, $0 (confidence/scoring changes)
    ... --baseline v3-opus             # save scored results as a named baseline
    ... --replay --diff v3-opus        # compare current scoring vs baseline (exit = regressions)
    ... --holdout                      # HOLDOUT: aggregate-only report
    ... --holdout --details            # reveals holdout cases — BURNS them (rotate + bump version)

LIVE auto-saves evidence to runs/regression-<split>-<retriever>.json, so any
confidence-model or scoring change is re-checked via --replay for $0. New LIVE
spend is needed only when evidence-producing components change (embeddings,
chunking, prompt, LLM). Reports stamp gold/holdout version + content hash;
--diff refuses to compare across different versions.

Statuses: PASS / FAIL / XFAIL (known gap, expected) / XPASS (xfail passed —
remove the flag and re-pin). Exit code = FAIL count (+ XPASS counts as 1, it
demands action).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.application.use_cases import CreateInvestigation  # noqa: E402
from app.config import settings  # noqa: E402
from app.domain.confidence_model import assess_confidence_by_version  # noqa: E402
from app.domain.investigation import EvidenceVerdict, InvestigationQuestion  # noqa: E402
from app.infrastructure.db import models  # noqa: F401, E402
from app.infrastructure.db.base import Base  # noqa: E402
from app.infrastructure.db.document_store import SqlAlchemyDocumentStore  # noqa: E402
from app.infrastructure.ingestion.service import ingest_text  # noqa: E402
from app.infrastructure.memory_repository import InMemoryInvestigationRepository  # noqa: E402
from app.infrastructure.reasoning.llm import LlmReasoningEngine  # noqa: E402
from app.infrastructure.retrieval.embedding_retriever import EmbeddingRetriever  # noqa: E402

from tests.eval import _harness as H  # noqa: E402
from tests.eval.run_semantic_eval import _ev_from_dict, _ev_to_dict  # noqa: E402

SYNTH_DIR = Path(__file__).parent
RUNS_DIR = SYNTH_DIR / "runs"
TOP_K = 8
# ADR-021 follow-up round, pinned like TOP_K so runs stay comparable.
FOLLOWUP_QUERIES_MAX = 3
FOLLOWUP_TOP_K = 4
_BAND_ORDER = ("low", "medium", "high")


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def _load_spec(holdout: bool) -> tuple[dict, Path]:
    path = SYNTH_DIR / ("gold_holdout.json" if holdout else "gold.json")
    return json.loads(path.read_text(encoding="utf-8")), path


def _band_of(conf: float, bands: dict) -> str:
    for name in _BAND_ORDER:
        lo, hi = bands[name]
        if lo <= conf < hi or (name == "high" and conf >= hi):
            return name
    return "low"


def _build_store(embed: bool) -> SqlAlchemyDocumentStore:
    manifest = json.loads((SYNTH_DIR / "manifest.json").read_text(encoding="utf-8"))
    engine = create_engine("sqlite://", future=True)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    store = SqlAlchemyDocumentStore(session)
    for doc in manifest["documents"]:
        ingest_text(
            SYNTH_DIR / "corpus" / doc["file"], doc["id"], doc["title"],
            store, embedder=H.embedder() if embed else None,
        )
    return store


def _fact_index(store: SqlAlchemyDocumentStore) -> tuple[dict, dict]:
    """fact_id -> chunk_id (truth-layer anchor resolution) + fact_id -> fact.
    Chunk ids are deterministic (document_id:page:position), so replay rebuilds
    the same mapping without an embedder."""
    manifest = json.loads((SYNTH_DIR / "manifest.json").read_text(encoding="utf-8"))
    chunks_by_doc: dict[str, list] = {}
    for chunk in store.list_all_chunks():
        chunks_by_doc.setdefault(chunk.document_id, []).append(chunk)
    chunk_of, facts = {}, {}
    for doc in manifest["documents"]:
        for fact in doc["facts"]:
            facts[fact["id"]] = fact
            hits = [
                c.chunk_id for c in chunks_by_doc.get(doc["id"], [])
                if _normalize(fact["text"]) in _normalize(c.text)
            ]
            assert len(hits) == 1, f"{fact['id']}: anchor maps to {len(hits)} chunks (level 0 should catch this)"
            chunk_of[fact["id"]] = hits[0]
    return chunk_of, facts


def _resolve_forbidden(case: dict, facts: dict) -> list[str]:
    forbidden = case.get("evidence", {}).get("forbidden_facts", [])
    if forbidden != "derive_from_scope":
        return list(forbidden)
    derived = []
    required_scopes = {
        facts[fid].get("scope")
        for fid in case["evidence"].get("required_facts", [])
        if facts[fid].get("scope")
    }
    for fact in facts.values():
        if fact.get("scope") in required_scopes and fact.get("superseded_by"):
            derived.append(fact["id"])
    return derived


def _score_case(case: dict, verdict: str, evidence: list, bands: dict,
                chunk_of: dict, facts: dict) -> dict:
    """Deterministic scoring of one run against the truth layer.
    Required facts must be cited IN-PLAY (accepted or contradicts — engaged
    with, not rejected); forbidden facts must not be ACCEPTED as support
    (retrieving and rejecting them is the desired behaviour)."""
    exp, ev_exp = case["expected"], case.get("evidence", {})

    # A refusal to conclude (ConclusionWithoutEvidence / the API's 422 path) IS
    # the correct outcome for insufficient_evidence cases: no verdict text and
    # no confidence were asserted to a user, so regex/band checks don't apply.
    refused = verdict.startswith("(no conclusion:")
    if refused and exp["verdict_class"] == "insufficient_evidence":
        n_accepted = sum(1 for e in evidence if e.verdict is EvidenceVerdict.ACCEPTED)
        ok = n_accepted <= ev_exp.get("accepted_max", 0)
        status = ("XPASS" if ok else "XFAIL") if case.get("xfail") else ("PASS" if ok else "FAIL")
        return {"status": status, "confidence": 0.0, "band": "low",
                "accepted": n_accepted,
                "checks": [("refused_to_conclude", ok, "correct for insufficient_evidence")],
                "verdict": verdict}

    accepted_ids = {e.chunk_id for e in evidence if e.verdict is EvidenceVerdict.ACCEPTED}
    in_play_ids = {e.chunk_id for e in evidence if e.verdict is not EvidenceVerdict.REJECTED}
    assessment = assess_confidence_by_version(settings.confidence_model_version, evidence)
    conf = assessment.score.value
    band = _band_of(conf, bands)
    checks: list[tuple[str, bool, str]] = []

    # Structural breakdown checks (gold v8): assert the confidence MECHANISM
    # fired, not a number that happens to fall inside a band. Known rules:
    #   single_voice_cap — the cap row is present (one independent voice);
    #   dedup_cluster    — a derivative-copy decay row is present (ADR-022).
    for rule in exp.get("breakdown_requires", []):
        if rule == "single_voice_cap":
            hit = any(f.kind == "cap" for f in assessment.breakdown)
        elif rule == "dedup_cluster":
            hit = any("near-identical excerpt" in f.detail for f in assessment.breakdown)
        else:
            raise SystemExit(f"unknown breakdown_requires rule {rule!r} in gold")
        checks.append((f"breakdown:{rule}", hit, ""))

    if exp.get("verdict_regex_any"):
        hit = next((p for p in exp["verdict_regex_any"] if re.search(p, verdict, re.IGNORECASE)), None)
        checks.append(("verdict_regex_any", hit is not None, f"-> {hit!r}"))
    for p in exp.get("verdict_regex_none", []):
        checks.append((f"verdict_regex_none:{p}", not re.search(p, verdict, re.IGNORECASE), ""))

    if "confidence_band_min" in exp:
        want = _BAND_ORDER.index(exp["confidence_band_min"])
        checks.append(("confidence_band_min", _BAND_ORDER.index(band) >= want,
                       f"{conf:.2f} ({band}) >= {exp['confidence_band_min']}"))
    if "confidence_band_max" in exp:
        want = _BAND_ORDER.index(exp["confidence_band_max"])
        checks.append(("confidence_band_max", _BAND_ORDER.index(band) <= want,
                       f"{conf:.2f} ({band}) <= {exp['confidence_band_max']}"))

    for fid in ev_exp.get("required_facts", []):
        checks.append((f"required:{fid}", chunk_of[fid] in in_play_ids, chunk_of[fid]))
    for fid in _resolve_forbidden(case, facts):
        checks.append((f"forbidden:{fid}", chunk_of[fid] not in accepted_ids, chunk_of[fid]))

    # Supersession contract (rotation 2026-07-04, ADR-023): explicit per-case
    # replacement for derive_from_scope on version_conflict chains, role-aware.
    # The superseded fact must never be ACCEPTED as direct_support of the
    # current policy verdict; it MAY be accepted as the comparison_baseline of
    # the same comparison_group as the (mandatorily accepted) current fact.
    # Any other accepted labeling (context, empty role, missing/mismatched
    # group) FAILS — silently allowing the old rule through as "context" is
    # exactly what this guards against.
    contract = ev_exp.get("supersession_contract")
    if contract is not None:
        by_chunk = {e.chunk_id: e for e in evidence}
        cur = by_chunk.get(chunk_of[contract["current_fact"]])
        old = by_chunk.get(chunk_of[contract["superseded_fact"]])
        cur_accepted = cur is not None and cur.verdict is EvidenceVerdict.ACCEPTED
        checks.append(("supersession:current_accepted", cur_accepted,
                       contract["current_fact"]))
        old_accepted = old is not None and old.verdict is EvidenceVerdict.ACCEPTED
        checks.append(("supersession:superseded_not_direct_support",
                       not (old_accepted and old.role == "direct_support"),
                       contract["superseded_fact"]))
        if old_accepted:
            ok = (old.role == "comparison_baseline"
                  and old.comparison_group != ""
                  and cur_accepted
                  and cur.comparison_group == old.comparison_group)
            checks.append(("supersession:baseline_grouped", ok,
                           f"role={old.role!r} group={old.comparison_group!r}"))

    n_accepted = len(accepted_ids)
    if "accepted_min" in ev_exp:
        checks.append(("accepted_min", n_accepted >= ev_exp["accepted_min"], f"{n_accepted}"))
    if "accepted_max" in ev_exp:
        checks.append(("accepted_max", n_accepted <= ev_exp["accepted_max"], f"{n_accepted}"))

    ok = all(c[1] for c in checks)
    status = ("XPASS" if ok else "XFAIL") if case.get("xfail") else ("PASS" if ok else "FAIL")
    return {"status": status, "confidence": round(conf, 4), "band": band,
            "accepted": n_accepted, "checks": checks, "verdict": verdict}


# --- record / replay -----------------------------------------------------------


def _record_path(split: str) -> Path:
    return RUNS_DIR / f"regression-{split}-{settings.retriever}.json"


def _stamp(spec: dict, spec_path: Path) -> dict:
    key = "holdout_version" if "holdout_version" in spec else "gold_version"
    return {key: spec[key], "spec_sha256": _sha(spec_path)}


def _run_live(spec: dict, spec_path: Path, split: str, case_filter: str | None,
              limit: int | None) -> list[dict]:
    cases = spec["cases"]
    if case_filter:
        cases = [c for c in cases if c["id"] == case_filter]
        if not cases:
            raise SystemExit(f"no case {case_filter!r}")
    if limit:
        cases = cases[:limit]
    print(f"MODE: LIVE — real LLM calls (costs money). model={settings.llm_model} "
          f"effort={settings.llm_effort} retriever={settings.retriever} "
          f"confidence={settings.confidence_model_version} top_k={TOP_K} "
          f"followups(max={FOLLOWUP_QUERIES_MAX},k={FOLLOWUP_TOP_K}) cases={len(cases)}")

    store = _build_store(embed=True)
    engine = LlmReasoningEngine(
        model=settings.llm_model, effort=settings.llm_effort,
        max_tokens=settings.llm_max_tokens, timeout_seconds=settings.llm_timeout_seconds,
        api_key=settings.anthropic_api_key,
    )
    use_case = CreateInvestigation(
        InMemoryInvestigationRepository(), engine, document_store=store,
        retriever=EmbeddingRetriever(H.embedder()), retrieval_trace_store=None,
        retrieval_top_k=TOP_K, confidence_model_version=settings.confidence_model_version,
        followup_queries_max=FOLLOWUP_QUERIES_MAX, followup_top_k=FOLLOWUP_TOP_K,
    )

    records = []
    for i, case in enumerate(cases, 1):
        print(f"  [{i}/{len(cases)}] {case['id']} ...", flush=True)
        try:
            inv = use_case.execute(InvestigationQuestion(text=case["question"]))
            verdict = inv.conclusion.text if inv.conclusion else "(none)"
            evidence = [_ev_to_dict(e) for e in inv.evidence]
        except Exception as exc:  # noqa: BLE001 — a refusal to conclude is data, not a crash
            verdict, evidence = f"(no conclusion: {type(exc).__name__}: {exc})", []
        records.append({"case_id": case["id"], "question": case["question"],
                        "verdict": verdict, "evidence": evidence})

    if not case_filter and not limit:  # never overwrite a full record with a partial one
        RUNS_DIR.mkdir(parents=True, exist_ok=True)
        path = _record_path(split)
        path.write_text(json.dumps({
            "mode": "live",
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "split": split, **_stamp(spec, spec_path),
            "model": settings.llm_model, "effort": settings.llm_effort,
            "retriever": settings.retriever, "top_k": TOP_K,
            "records": records,
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Recorded evidence to {path} — rescore for $0 with --replay")
    return records


def _load_replay(spec: dict, spec_path: Path, split: str) -> list[dict]:
    path = _record_path(split)
    if not path.exists():
        raise SystemExit(f"no saved record at {path}; run LIVE first")
    data = json.loads(path.read_text(encoding="utf-8"))
    # Records hold EVIDENCE, which does not depend on gold expectations — so
    # rescoring old evidence under a newer gold_version is legitimate (that is
    # the whole point of replay when expectations are refined). Warn only;
    # _diff stays strict about versions because RESULTS are gold-dependent.
    stamp = _stamp(spec, spec_path)
    for key, val in stamp.items():
        if data.get(key) != val:
            print(f"NOTE: record {path.name} was made on {key}={data.get(key)}, "
                  f"spec is now {val} — rescoring old evidence under the current spec")
    missing = [c["id"] for c in spec["cases"] if c["id"] not in {r["case_id"] for r in data["records"]}]
    if missing:
        print(f"WARNING: record has no evidence for {missing} — run LIVE to cover new cases")
    print(f"MODE: REPLAY — from {path.name}, NO API calls ($0). recorded_at={data['recorded_at']} "
          f"model={data['model']} retriever={data['retriever']} | scoring with "
          f"confidence={settings.confidence_model_version}")
    return data["records"]


# --- reporting / baseline / diff -------------------------------------------------


def _report(spec: dict, records: list[dict], holdout: bool, details: bool) -> dict:
    bands = spec["confidence_bands"]
    store = _build_store(embed=False)
    chunk_of, facts = _fact_index(store)
    by_id = {c["id"]: c for c in spec["cases"]}
    results = {}
    for rec in records:
        case = by_id.get(rec["case_id"])
        if case is None:
            # Recorded before a rotation removed the case from this spec —
            # normal after burn-and-rotate; nothing to score it against.
            print(f"NOTE: skipping recorded {rec['case_id']} — not in the current spec (rotated out)")
            continue
        evidence = [_ev_from_dict(e) for e in rec["evidence"]]
        results[case["id"]] = _score_case(case, rec["verdict"], evidence, bands, chunk_of, facts)

    if holdout and not details:
        counts: dict[str, int] = {}
        failing_categories = set()
        for cid, r in results.items():
            counts[r["status"]] = counts.get(r["status"], 0) + 1
            if r["status"] in ("FAIL", "XPASS"):
                failing_categories.add(by_id[cid]["category"])
        total = len(results)
        print(f"\n=== HOLDOUT (aggregate only — --details burns cases) ===")
        print(f"passed: {counts.get('PASS', 0)}/{total}  fail: {counts.get('FAIL', 0)}  "
              f"xfail: {counts.get('XFAIL', 0)}  xpass: {counts.get('XPASS', 0)}")
        print(f"categories needing attention: {sorted(failing_categories) or 'none'}")
        return results

    if holdout and details:
        print("\n!!! HOLDOUT DETAILS — the cases below are now BURNED: rotate them into "
              "gold.json, write replacements, bump holdout_version, log in README !!!")

    for cid, r in results.items():
        print(f"\n=== {cid} [{r['status']}] conf {r['confidence']:.2f} ({r['band']}), "
              f"accepted {r['accepted']}")
        print(f"  verdict: {r['verdict'][:200]}")
        for name, ok, detail in r["checks"]:
            if not ok or r["status"] in ("FAIL", "XFAIL", "XPASS"):
                print(f"    [{'ok' if ok else 'FAIL'}] {name} {detail}")
    return results


def _baseline_path(tag: str) -> Path:
    return RUNS_DIR / f"regression-baseline-{tag}.json"


def _save_baseline(tag: str, spec: dict, spec_path: Path, split: str, results: dict) -> None:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    path = _baseline_path(tag)
    path.write_text(json.dumps({
        "tag": tag, "split": split, **_stamp(spec, spec_path),
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": settings.llm_model, "retriever": settings.retriever,
        "confidence_model": settings.confidence_model_version,
        "results": {cid: {"status": r["status"], "confidence": r["confidence"], "band": r["band"]}
                    for cid, r in results.items()},
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nBaseline saved: {path}")


def _diff(tag: str, spec: dict, spec_path: Path, results: dict) -> int:
    path = _baseline_path(tag)
    if not path.exists():
        raise SystemExit(f"no baseline {path}")
    base = json.loads(path.read_text(encoding="utf-8"))
    stamp = _stamp(spec, spec_path)
    for key, val in stamp.items():
        if key.endswith("_version") and base.get(key) != val:
            raise SystemExit(f"baseline {tag} is on {key}={base.get(key)}, current spec is {val} — "
                             "not comparable; make a new baseline")
    print(f"\n=== diff vs baseline '{tag}' (recorded {base['recorded_at']}, "
          f"confidence={base['confidence_model']}) ===")
    regressions, improvements = [], []
    for cid, cur in results.items():
        old = base["results"].get(cid)
        if old is None:
            print(f"  NEW      {cid} [{cur['status']}]")
            continue
        if old["status"] != cur["status"]:
            line = (f"  {old['status']:>5} -> {cur['status']:<5} {cid}  "
                    f"(conf {old['confidence']:.2f} -> {cur['confidence']:.2f})")
            bad = cur["status"] in ("FAIL", "XPASS") or (old["status"] == "PASS")
            (regressions if bad else improvements).append(line)
        elif old["band"] != cur["band"]:
            print(f"  band     {cid}: {old['band']} -> {cur['band']} "
                  f"({old['confidence']:.2f} -> {cur['confidence']:.2f})")
    for line in improvements:
        print(f"{line}   [improvement]")
    for line in regressions:
        print(f"{line}   [REGRESSION]")
    if not regressions and not improvements:
        print("  no status changes")
    return len(regressions)


def main() -> int:
    parser = argparse.ArgumentParser(description="ADR-019 regression runner (level 3).")
    parser.add_argument("--holdout", action="store_true")
    parser.add_argument("--details", action="store_true",
                        help="with --holdout: per-case output (BURNS the revealed cases)")
    parser.add_argument("--replay", action="store_true", help="rescore saved evidence, $0")
    parser.add_argument("--case", default=None, help="run one case (LIVE, not saved)")
    parser.add_argument("--limit", type=int, default=None, help="cap cases (LIVE, not saved)")
    parser.add_argument("--baseline", metavar="TAG", default=None)
    parser.add_argument("--diff", metavar="TAG", default=None)
    parser.add_argument("--retriever", choices=["lexical", "embedding"], default=None)
    parser.add_argument("--model", default=None, help="override DECISIONAI_LLM_MODEL for this run")
    parser.add_argument("--effort", default=None, help="override DECISIONAI_LLM_EFFORT for this run")
    args = parser.parse_args()

    if args.retriever:
        settings.retriever = args.retriever
    if args.model:
        settings.llm_model = args.model
    if args.effort:
        settings.llm_effort = args.effort
    split = "holdout" if args.holdout else "dev"
    spec, spec_path = _load_spec(args.holdout)
    stamp = _stamp(spec, spec_path)
    print(f"split={split} {stamp}")

    if args.replay:
        records = _load_replay(spec, spec_path, split)
    else:
        records = _run_live(spec, spec_path, split, args.case, args.limit)

    results = _report(spec, records, args.holdout, args.details)

    failed = sum(1 for r in results.values() if r["status"] in ("FAIL", "XPASS"))
    xfails = sum(1 for r in results.values() if r["status"] == "XFAIL")
    print(f"\nSummary [{split}]: {sum(1 for r in results.values() if r['status'] == 'PASS')}"
          f"/{len(results)} PASS, {failed} FAIL/XPASS, {xfails} XFAIL (known gaps)")

    if args.baseline:
        _save_baseline(args.baseline, spec, spec_path, split, results)
    if args.diff:
        return _diff(args.diff, spec, spec_path, results)
    return failed


if __name__ == "__main__":
    raise SystemExit(main())
