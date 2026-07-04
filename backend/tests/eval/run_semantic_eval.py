r"""Level 3 — semantic eval (real LLM, MANUAL, not CI).

Runs the FULL production chain against the fixture corpus with the real Opus
engine (same wiring as the API, driven by Settings) and checks the `semantic:`
expectations in eval_spec.yaml. Unlike levels 1-2 this is non-deterministic and
costs money, so assertions are tolerant: keyword-in-verdict and confidence BANDS,
never exact text or numbers.

Run from backend/ (needs ANTHROPIC_API_KEY / .env, ~1 real call per case):

    .\.venv\Scripts\python.exe tests/eval/run_semantic_eval.py
    .\.venv\Scripts\python.exe tests/eval/run_semantic_eval.py --case multidoc_respiratory

Paraphrase-variance measures consistency across rewordings — verdict flip,
confidence swing (v2 vs v3), cited-document stability, critical-evidence churn.
A LIVE run auto-saves each run's evidence to eval-runs/, so you can REPLAY the
same before/after for free (confidence is a pure function of evidence — model
iteration needs no new API calls):

    # LIVE — real LLM calls, saves evidence to tests/eval/runs/variance-<case>.json
    .\.venv\Scripts\python.exe tests/eval/run_semantic_eval.py --paraphrase-variance calibration_variants
    # REPLAY — recompute v2/v3 from the saved run, no API calls ($0)
    .\.venv\Scripts\python.exe tests/eval/run_semantic_eval.py --replay calibration_variants

Every run logs its MODE (LIVE vs REPLAY) on the first line. Exit code = number of
cases with a failed check (0 = all good); variance/replay report, they don't gate.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Allow running as a plain script (python tests/eval/run_semantic_eval.py) as well
# as a module — resolve the backend root onto sys.path either way.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

# Verdicts contain non-ASCII (≈, —); the Windows console defaults to cp1252 and
# would crash on print. Force UTF-8, replacing anything unencodable.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

from app.application.use_cases import CreateInvestigation  # noqa: E402
from app.config import settings  # noqa: E402
from app.domain.confidence_model import (  # noqa: E402
    assess_confidence,
    assess_confidence_v3,
)
from app.domain.investigation import (  # noqa: E402
    EvidenceRef,
    EvidenceVerdict,
    InvestigationQuestion,
)
from app.infrastructure.memory_repository import InMemoryInvestigationRepository  # noqa: E402
from app.infrastructure.reasoning.llm import LlmReasoningEngine  # noqa: E402
from app.infrastructure.retrieval.embedding_retriever import EmbeddingRetriever  # noqa: E402
from app.infrastructure.retrieval.lexical_retriever import LexicalRetriever  # noqa: E402

from tests.eval import _harness as H  # noqa: E402

# Confidence bands (ADR-013 verdict altitude). `any` always passes.
_BANDS = {"high": (0.70, 1.01), "medium": (0.40, 0.70), "low": (0.0, 0.40)}


def _band_of(value: float) -> str:
    for name, (lo, hi) in _BANDS.items():
        if lo <= value < hi:
            return name
    return "high" if value >= 1.0 else "low"


def _build_engine() -> LlmReasoningEngine:
    return LlmReasoningEngine(
        model=settings.llm_model,
        effort=settings.llm_effort,
        max_tokens=settings.llm_max_tokens,
        timeout_seconds=settings.llm_timeout_seconds,
        api_key=settings.anthropic_api_key,
    )


def _check(label: str, ok: bool, detail: str) -> bool:
    print(f"    [{'PASS' if ok else 'FAIL'}] {label}: {detail}")
    return ok


def _embedding_mode() -> bool:
    return settings.retriever == "embedding"


def _build_retriever():
    """Mirror api/deps.get_retriever so the semantic eval measures the SAME
    retriever the app runs. Selected by DECISIONAI_RETRIEVER."""
    if _embedding_mode():
        return EmbeddingRetriever(H.embedder())
    return LexicalRetriever()


def _variance_store(top_k: int):
    """Ingest the fixture corpus once, embedding at ingest when the semantic
    retriever needs stored vectors."""
    _session, store = H.ingested_store(embed=_embedding_mode())
    return store


def _new_use_case(store, top_k: int) -> CreateInvestigation:
    # In-memory repo — we only need the produced aggregate, not persistence.
    return CreateInvestigation(
        InMemoryInvestigationRepository(),
        _build_engine(),
        document_store=store,
        retriever=_build_retriever(),
        retrieval_trace_store=None,
        retrieval_top_k=top_k,
    )


def _metrics(evidence, verdict: str) -> dict:
    """Objective, comparable metrics for one run. Confidence is computed under BOTH
    v2 and v3 from the *same* evidence, so before/after isolates the model change
    from LLM noise (confidence is a pure function of evidence — which is exactly
    why replay from saved evidence needs no API call)."""
    in_play = [e for e in evidence if e.verdict is not EvidenceVerdict.REJECTED]
    return {
        "verdict": verdict,
        "conf_v2": assess_confidence(evidence).score.value,
        "conf_v3": assess_confidence_v3(evidence).score.value,
        "in_play": len(in_play),
        "distinct_docs": {e.document_id for e in in_play if e.document_id},
        "critical_evidence": {e.source_id for e in in_play},
    }


# --- record / replay ---------------------------------------------------------
# One live call produces the evidence; the confidence model is a pure function of
# it. So we save evidence once and recompute v2/v3/future versions offline, for
# free. Live runs auto-save here; --replay reads them back with no API calls.
RUNS_DIR = H.EVAL_DIR / "runs"


def _variance_path(case_id: str, retriever: str | None = None) -> Path:
    """One file per (case, retriever). Lexical keeps the historic
    ``variance-<case>.json`` name; embedding runs land in
    ``variance-<case>-embedding.json`` so a before/after keeps both. The
    old lexical baselines predate the 6-PDF corpus, so a corpus-controlled
    comparison re-runs lexical too — it overwrites only its own tagged file."""
    retriever = retriever if retriever is not None else settings.retriever
    suffix = "" if retriever == "lexical" else f"-{retriever}"
    return RUNS_DIR / f"variance-{case_id}{suffix}.json"


def _ev_to_dict(e: EvidenceRef) -> dict:
    return {
        "source_id": e.source_id,
        "title": e.title,
        "excerpt": e.excerpt,
        "verdict": e.verdict.value,
        "reason": e.reason,
        "relevance": e.relevance,
        "relevance_rationale": e.relevance_rationale,
        "document_id": e.document_id,
        "page": e.page,
        "chunk_id": e.chunk_id,
        "hypothesis_id": e.hypothesis_id,
        "source_authority": e.source_authority,
        "role": e.role,
        "comparison_group": e.comparison_group,
        "comparison_direction": e.comparison_direction,
    }


def _ev_from_dict(d: dict) -> EvidenceRef:
    return EvidenceRef(
        source_id=d["source_id"],
        title=d["title"],
        excerpt=d["excerpt"],
        verdict=EvidenceVerdict(d["verdict"]),
        reason=d["reason"],
        relevance=d["relevance"],
        relevance_rationale=d.get("relevance_rationale", ""),
        document_id=d.get("document_id", ""),
        page=d.get("page"),
        chunk_id=d.get("chunk_id", ""),
        hypothesis_id=d.get("hypothesis_id"),
        source_authority=d.get("source_authority", ""),
        role=d.get("role", ""),
        comparison_group=d.get("comparison_group", ""),
        comparison_direction=d.get("comparison_direction", ""),
    )


def _save_variance(case_id: str, note: str, runs: list[dict]) -> Path:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    path = _variance_path(case_id)
    payload = {
        "mode": "live",
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "case_id": case_id,
        "note": note,
        "model": settings.llm_model,
        "effort": settings.llm_effort,
        "retriever": settings.retriever,
        "runs": [
            {
                "label": r["label"],
                "question": r["question"],
                "verdict": r["verdict"],
                "evidence": [_ev_to_dict(e) for e in r["evidence"]],
            }
            for r in runs
        ],
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def _variance_report(case_id: str, note: str, runs: list[dict]) -> int:
    """Print per-run lines + before/after summary. `runs` items carry label,
    question, verdict, and an evidence list (real objects). Pure — no API calls."""
    print(f"\n=== paraphrase variance: {case_id} ({len(runs)} runs) ===")
    if note:
        print(f"Note: {note}")

    metriced = []
    for r in runs:
        m = _metrics(r["evidence"], r["verdict"])
        metriced.append(m)
        docs = ", ".join(sorted(m["distinct_docs"])) or "(none)"
        print(
            f"\n[{r['label']}] {r['question']}\n"
            f"    confidence v2 {m['conf_v2']:.2f} ({_band_of(m['conf_v2'])})  ->  "
            f"v3 {m['conf_v3']:.2f} ({_band_of(m['conf_v3'])})  |  "
            f"in-play {m['in_play']} across {len(m['distinct_docs'])} docs: {docs}\n"
            f"    verdict: {m['verdict']}"
        )

    if len(metriced) < 2:
        print("\nNot enough runs to compute variance.")
        return 0

    v2 = [m["conf_v2"] for m in metriced]
    v3 = [m["conf_v3"] for m in metriced]
    doc_sets = [m["distinct_docs"] for m in metriced]
    ev_sets = [m["critical_evidence"] for m in metriced]
    verdicts = {m["verdict"] for m in metriced}

    doc_union = set().union(*doc_sets)
    doc_core = set.intersection(*doc_sets)
    ev_union = set().union(*ev_sets)
    ev_core = set.intersection(*ev_sets)
    doc_counts = [len(s) for s in doc_sets]

    print("\n--- variance summary (before v2 / after v3) ---")
    print(f"confidence v2 (before): min {min(v2):.2f}  max {max(v2):.2f}  spread {max(v2) - min(v2):.2f}")
    print(f"confidence v3 (after):  min {min(v3):.2f}  max {max(v3):.2f}  spread {max(v3) - min(v3):.2f}")
    print(
        f"high-band (>=0.70) runs: v2 {sum(1 for x in v2 if x >= 0.70)}/{len(metriced)}"
        f"  ->  v3 {sum(1 for x in v3 if x >= 0.70)}/{len(metriced)}"
    )
    print(
        f"distinct-doc count: {min(doc_counts)}..{max(doc_counts)}  |  "
        f"doc set stable across all runs: {'YES' if len(doc_core) == len(doc_union) else 'NO'}  "
        f"(core={sorted(doc_core) or '{}'}, union={sorted(doc_union)})"
    )
    print(
        f"critical evidence (in-play chunk ids): {len(ev_core)} present in ALL runs, "
        f"{len(ev_union) - len(ev_core)} churned (in some, not all); union size {len(ev_union)}"
    )
    print(f"verdict texts: {len(verdicts)} distinct across {len(metriced)} runs")
    return 0


def _run_variance_live(case, top_k: int, limit: int | None = None) -> int:
    """MODE: LIVE — real LLM calls, one per question. Auto-saves evidence so the
    same comparison can be replayed for free. ``limit`` caps the number of
    phrasings (base + paraphrases) to bound live-call cost."""
    questions = [case.question, *case.paraphrases]
    if limit is not None:
        questions = questions[:limit]
    print(
        f"MODE: LIVE — real LLM calls (costs money, non-deterministic). "
        f"model={settings.llm_model} effort={settings.llm_effort} "
        f"retriever={settings.retriever} top_k={top_k} "
        f"questions={len(questions)}"
    )

    store = _variance_store(top_k)
    use_case = _new_use_case(store, top_k)

    runs = []
    for i, q in enumerate(questions):
        label = "base" if i == 0 else f"p{i}"
        try:
            inv = use_case.execute(InvestigationQuestion(text=q))
        except Exception as exc:  # noqa: BLE001 - report, keep going
            print(f"\n[{label}] {q}\n    [ERROR] {type(exc).__name__}: {exc}")
            continue
        runs.append(
            {
                "label": label,
                "question": q,
                "verdict": inv.conclusion.text if inv.conclusion else "(none)",
                "evidence": list(inv.evidence),
            }
        )

    if not runs:
        print("\nNo successful runs.")
        return 0

    path = _save_variance(case.id, case.semantic.get("note", ""), runs)
    rc = _variance_report(case.id, case.semantic.get("note", ""), runs)
    print(f"\nRecorded {len(runs)} runs to {path} — replay for free with --replay {case.id}")
    return rc


def _run_variance_replay(case_id: str) -> int:
    """MODE: REPLAY — recompute v2/v3 from saved evidence. No API calls, $0."""
    path = _variance_path(case_id)
    if not path.exists():
        print(f"No saved run at {path}. Run live first: --paraphrase-variance {case_id}")
        return 2
    data = json.loads(path.read_text(encoding="utf-8"))
    print(
        f"MODE: REPLAY — recomputed from {path.name}, NO API calls ($0). "
        f"recorded_at={data.get('recorded_at')} model={data.get('model')} "
        f"effort={data.get('effort')} retriever={data.get('retriever', 'lexical')}"
    )
    runs = [
        {
            "label": r["label"],
            "question": r["question"],
            "verdict": r["verdict"],
            "evidence": [_ev_from_dict(e) for e in r["evidence"]],
        }
        for r in data["runs"]
    ]
    return _variance_report(case_id, data.get("note", ""), runs)


def _run_case(case, top_k: int, save: bool = False) -> bool:
    """Return True if every semantic check passed for this case.

    save=True persists the single run the same way --paraphrase-variance does
    (a one-entry runs[] list), so a deliberate --case call is visible in the
    Reproducibility Report UI instead of leaving evidence only in this
    console's stdout — money spent must leave a trace the UI can read. Only
    pass save=True for an explicit single-case run (--case): the full-suite
    loop calls this for every case and must NOT overwrite existing multi-run
    paraphrase-variance files (e.g. factual_reliable_symptoms has 6 saved
    runs) with a 1-run save."""
    store = _variance_store(top_k)
    use_case = _new_use_case(store, top_k)

    print(f"\n=== {case.id} ===\n  Q: {case.question}")
    inv = use_case.execute(InvestigationQuestion(text=case.question))

    conclusion = inv.conclusion
    conf = conclusion.confidence.value if conclusion else 0.0
    in_play = [e for e in inv.evidence if e.verdict is not EvidenceVerdict.REJECTED]
    distinct_docs = {e.document_id for e in in_play if e.document_id}

    if save:
        saved_path = _save_variance(
            case.id,
            case.semantic.get("note", ""),
            [
                {
                    "label": "base",
                    "question": case.question,
                    "verdict": conclusion.text if conclusion else "(none)",
                    "evidence": list(inv.evidence),
                }
            ],
        )
        print(f"  Saved to {saved_path} — visible in the Reproducibility Report UI")

    print(f"  Verdict: {conclusion.text if conclusion else '(none)'}")
    print(
        f"  Confidence: {conf:.2f} ({_band_of(conf)})  |  "
        f"in-play evidence: {len(in_play)} across {len(distinct_docs)} docs"
    )
    if case.semantic.get("note"):
        print(f"  Note: {case.semantic['note']}")

    exp = case.semantic
    checks = []

    kws = exp.get("verdict_contains_any")
    if kws:
        text = (conclusion.text if conclusion else "").lower()
        hit = next((k for k in kws if k.lower() in text), None)
        checks.append(_check("verdict_contains_any", hit is not None, f"{kws} -> {hit!r}"))

    band = exp.get("confidence_band")
    if band and band != "any":
        checks.append(
            _check("confidence_band", _band_of(conf) == band, f"want {band}, got {_band_of(conf)} ({conf:.2f})")
        )

    min_d = exp.get("min_distinct_documents")
    if min_d is not None:
        checks.append(
            _check("min_distinct_documents", len(distinct_docs) >= min_d, f"{len(distinct_docs)} >= {min_d}")
        )

    if not checks:
        print("    (no hard checks — observational only)")
        return True
    return all(checks)


def main() -> int:
    data, cases = H.load_spec()
    top_k = data.get("top_k", 8)
    cases = [c for c in cases if c.semantic]

    parser = argparse.ArgumentParser(description="Level 3 semantic eval (real LLM).")
    parser.add_argument("--case", help="Run only this case id", default=None)
    parser.add_argument(
        "--paraphrase-variance",
        metavar="CASE_ID",
        default=None,
        help="LIVE: run base question + paraphrases (real LLM), report spread, save evidence",
    )
    parser.add_argument(
        "--replay",
        metavar="CASE_ID",
        default=None,
        help="REPLAY: recompute the saved paraphrase run from disk (no API calls, $0)",
    )
    parser.add_argument(
        "--retriever",
        choices=["lexical", "embedding"],
        default=None,
        help="Override DECISIONAI_RETRIEVER for this run (before/after on one .env)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Cap phrasings per variance run (base + paraphrases) to bound cost",
    )
    args = parser.parse_args()

    if args.retriever:
        settings.retriever = args.retriever

    if args.replay:
        return _run_variance_replay(args.replay)

    if args.paraphrase_variance:
        match = next((c for c in cases if c.id == args.paraphrase_variance), None)
        if match is None:
            print(f"No case with id {args.paraphrase_variance!r}")
            return 2
        if not match.paraphrases:
            print(f"Case {match.id!r} has no `paraphrases` in eval_spec.yaml")
            return 2
        return _run_variance_live(match, top_k, limit=args.limit)

    if args.case:
        cases = [c for c in cases if c.id == args.case]
        if not cases:
            print(f"No case with id {args.case!r}")
            return 2

    print(
        f"MODE: LIVE — real LLM calls (costs money, non-deterministic). "
        f"model={settings.llm_model} effort={settings.llm_effort} "
        f"top_k={top_k} cases={len(cases)}\n"
    )

    failed = 0
    for case in cases:
        try:
            if not _run_case(case, top_k, save=bool(args.case)):
                failed += 1
        except Exception as exc:  # noqa: BLE001 - report, don't crash the batch
            failed += 1
            print(f"    [ERROR] {case.id}: {type(exc).__name__}: {exc}")

    print(f"\nSummary: {len(cases) - failed}/{len(cases)} cases passed all checks.")
    return failed


if __name__ == "__main__":
    raise SystemExit(main())
