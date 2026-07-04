"""HTTP routes for the Phase 1 walking skeleton."""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.application.comparison import CompareInvestigations
from app.application.errors import (
    CannotCompareRootInvestigation,
    InvestigationNotFound,
)
from app.application.telemetry import ExecutionRecorder
from app.application.tree import GetInvestigationTree
from app.application.use_cases import ChallengeInvestigation, CreateInvestigation
from app.config import settings
from app.domain.confidence_model import assess_confidence, assess_confidence_v3
from app.domain.errors import ConclusionWithoutEvidence, DomainError
from app.domain.investigation import (
    EvidenceRef,
    EvidenceVerdict,
    ExcludeEvidence,
    IncludeRejectedEvidence,
    InvestigationQuestion,
)
from app.infrastructure.ingestion.service import ingest_pdf
from app.infrastructure.reasoning.catalog import DEMO_QUESTION

from .deps import (
    get_cost_calculator,
    get_document_store,
    get_embedder,
    get_normalizer,
    get_reasoning_engine,
    get_repository,
    get_retrieval_trace_store,
    get_retriever,
    get_session,
    get_telemetry_store,
)
from .schemas import (
    ChallengeIn,
    ComparisonOut,
    ConfigOut,
    CreateInvestigationIn,
    DecisionSpecOut,
    DocumentOut,
    EvalCaseReport,
    EvalRunDetail,
    EvalRunSummary,
    InvestigationOut,
    NormalizeIn,
    RegressionCaseDetailOut,
    RegressionCaseSummaryOut,
    RegressionEvidenceOut,
    RegressionLabSummaryOut,
    RegressionSplitStatsOut,
    TreeNodeOut,
)

# Recorded paraphrase-variance eval runs (tests/eval/runs/*.json). Resolved from
# this file's location so it works regardless of the process CWD.
_EVAL_RUNS_DIR = Path(__file__).resolve().parents[2] / "tests" / "eval" / "runs"

# Regression Lab (ADR-019-022): recorded synthetic-corpus runs only, never the
# runner or gold files. Resolved the same way as _EVAL_RUNS_DIR above.
_REGRESSION_RUNS_DIR = (
    Path(__file__).resolve().parents[2] / "tests" / "eval" / "synthetic" / "runs"
)
_REGRESSION_BASELINE_FILE = "regression-baseline-adr022-gold9.json"
_REGRESSION_DEV_RUN_FILE = "regression-dev-embedding.json"

# Trap-category prefixes (ADR-019 README) — documented naming convention, not
# read from gold.json.
_REGRESSION_CATEGORY_BY_PREFIX = {
    "ctl": "positive_control",
    "ver": "version_conflict",
    "neg": "negation",
    "ent": "similar_entities",
    "auth": "authority_conflict",
    "hop": "multi_hop",
    "noe": "no_evidence",
    "dup": "duplicates",
    "fp": "false_premise",
}

# Holdout is reported as an AGGREGATE MILESTONE ONLY, per the ADR-019 holdout
# discipline (tests/eval/synthetic/README.md): gold_holdout.json must never be
# opened, even by a read-only reporting task, so no per-case holdout data can
# ever be computed here. This is the accepted, documented result of the
# 2026-07-04 holdout v6 LIVE run (8/8 PASS, see the README's paid-run ledger).
_REGRESSION_HOLDOUT_MILESTONE = {
    "total": 8,
    "passed": 8,
    "failed": 0,
    "version": 6,
    "recorded_at": "2026-07-04T07:59:46+00:00",
}

router = APIRouter(prefix="/api", tags=["investigations"])


@router.get("/config", response_model=ConfigOut)
def get_config():
    """Current runtime mode, so the UI can show whether reasoning is live/paid."""
    engine = settings.reasoning_engine
    return ConfigOut(
        reasoning_engine=engine,
        live=engine == "llm",
        llm_model=settings.llm_model,
        confidence_model_version=settings.confidence_model_version,
        retriever=settings.retriever,
    )


def _retriever_of(path: Path, data: dict) -> str:
    """The retriever tag for a saved run. Older files predate the field and
    predate the lexical/embedding split — filename suffix is the fallback."""
    return data.get("retriever") or ("embedding" if path.stem.endswith("-embedding") else "lexical")


@router.get("/eval-runs", response_model=list[EvalRunSummary])
def get_eval_runs():
    """Summaries of recorded paraphrase-variance runs, so the UI can show how
    many times each eval case was run and whether those runs were paid (live).

    A case can have both a lexical and an embedding run on disk (retriever
    A/B, see tests/eval/README.md ledger) — one file each, tagged by filename
    suffix (ADR-017). The UI shows one summary per case: prefer the embedding
    run (the production retriever, DECISIONAI_RETRIEVER default) so the badge
    reflects what a real investigation actually sees today, not a stale
    lexical baseline."""
    by_case: dict[str, tuple[EvalRunSummary, str]] = {}
    if not _EVAL_RUNS_DIR.is_dir():
        return []
    for path in sorted(_EVAL_RUNS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        mode = str(data.get("mode", "")).lower()
        case_id = data.get("case_id", path.stem)
        retriever = _retriever_of(path, data)
        summary = EvalRunSummary(
            case_id=case_id,
            mode=mode,
            paid=mode == "live",
            run_count=len(data.get("runs", [])),
            model=data.get("model", ""),
            recorded_at=data.get("recorded_at", ""),
            retriever=retriever,
        )
        existing = by_case.get(case_id)
        if existing is None or (existing[1] != "embedding" and retriever == "embedding"):
            by_case[case_id] = (summary, retriever)
    return [s for s, _ in by_case.values()]


def _evidence_from_json(items: list[dict]) -> list[EvidenceRef]:
    """Rebuild domain EvidenceRef objects from a stored run's evidence list."""
    refs: list[EvidenceRef] = []
    for d in items:
        refs.append(
            EvidenceRef(
                source_id=d["source_id"],
                title=d.get("title", ""),
                excerpt=d.get("excerpt", ""),
                verdict=EvidenceVerdict(d["verdict"]),
                reason=d.get("reason", ""),
                relevance=d.get("relevance", 0.0),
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
        )
    return refs


@router.get("/eval-runs/{case_id}", response_model=EvalCaseReport)
def get_eval_case(case_id: str):
    """Full reproducibility breakdown for one recorded case. Confidence is
    recomputed under v2 and v3 from the saved evidence — pure, no LLM calls ($0).

    Prefers the embedding-tagged file (production retriever) over the plain
    lexical one when both exist, matching get_eval_runs' summary choice."""
    embedding_path = _EVAL_RUNS_DIR / f"variance-{case_id}-embedding.json"
    lexical_path = _EVAL_RUNS_DIR / f"variance-{case_id}.json"
    path = embedding_path if embedding_path.is_file() else lexical_path
    if not path.is_file():
        raise HTTPException(status_code=404, detail="no recorded runs for this case")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        raise HTTPException(status_code=500, detail="recorded runs are unreadable")

    details: list[EvalRunDetail] = []
    doc_sets: list[set[str]] = []
    ev_sets: list[set[str]] = []
    verdict_texts: set[str] = set()
    for run in data.get("runs", []):
        evidence = _evidence_from_json(run.get("evidence", []))
        in_play = [e for e in evidence if e.verdict is not EvidenceVerdict.REJECTED]
        docs = sorted({e.document_id for e in in_play if e.document_id})
        details.append(
            EvalRunDetail(
                label=run.get("label", ""),
                question=run.get("question", ""),
                verdict=run.get("verdict", ""),
                conf_v2=assess_confidence(evidence).score.value,
                conf_v3=assess_confidence_v3(evidence).score.value,
                in_play=len(in_play),
                distinct_docs=docs,
            )
        )
        doc_sets.append(set(docs))
        ev_sets.append({e.source_id for e in in_play})
        verdict_texts.add(run.get("verdict", ""))

    v2 = [d.conf_v2 for d in details]
    v3 = [d.conf_v3 for d in details]
    ev_core = set.intersection(*ev_sets) if ev_sets else set()
    ev_union = set().union(*ev_sets) if ev_sets else set()
    doc_union = set().union(*doc_sets) if doc_sets else set()
    doc_core = set.intersection(*doc_sets) if doc_sets else set()
    mode = str(data.get("mode", "")).lower()

    return EvalCaseReport(
        case_id=data.get("case_id", case_id),
        mode=mode,
        paid=mode == "live",
        model=data.get("model", ""),
        recorded_at=data.get("recorded_at", ""),
        retriever=_retriever_of(path, data),
        note=data.get("note", ""),
        runs=details,
        v2_high_band=sum(1 for x in v2 if x >= 0.70),
        v3_high_band=sum(1 for x in v3 if x >= 0.70),
        v2_spread=round(max(v2) - min(v2), 2) if v2 else 0.0,
        v3_spread=round(max(v3) - min(v3), 2) if v3 else 0.0,
        distinct_verdicts=len(verdict_texts),
        doc_set_stable=len(doc_core) == len(doc_union) and bool(doc_union),
        evidence_core=len(ev_core),
        evidence_churned=len(ev_union) - len(ev_core),
    )


def _regression_category(case_id: str) -> str:
    prefix = case_id.split("-")[0]
    return _REGRESSION_CATEGORY_BY_PREFIX.get(prefix, "unknown")


def _load_regression_json(filename: str) -> dict:
    path = _REGRESSION_RUNS_DIR / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"{filename} not recorded yet")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        raise HTTPException(status_code=500, detail=f"{filename} is unreadable")


def _regression_record(case_id: str, dev_run: dict) -> dict | None:
    for record in dev_run.get("records", []):
        if record.get("case_id") == case_id:
            return record
    return None


def _regression_accepted_count(record: dict) -> int:
    return sum(1 for e in record.get("evidence", []) if e.get("verdict") == "accepted")


@router.get("/regression-lab/summary", response_model=RegressionLabSummaryOut)
def get_regression_lab_summary():
    """Milestone dashboard for the ADR-019-022 controlled regression corpus:
    dev baseline (recomputed nothing, just read) + a documented holdout
    aggregate. Never touches gold.json/gold_holdout.json or the runner."""
    baseline = _load_regression_json(_REGRESSION_BASELINE_FILE)
    dev_run = _load_regression_json(_REGRESSION_DEV_RUN_FILE)
    results: dict = baseline.get("results", {})

    cases = []
    for case_id, result in sorted(results.items()):
        record = _regression_record(case_id, dev_run) or {}
        cases.append(
            RegressionCaseSummaryOut(
                case_id=case_id,
                category=_regression_category(case_id),
                status=result.get("status", "?"),
                confidence=result.get("confidence", 0.0),
                band=result.get("band", ""),
                accepted_count=_regression_accepted_count(record),
                verdict=record.get("verdict", ""),
            )
        )

    dev_total = len(results)
    dev_passed = sum(1 for r in results.values() if r.get("status") == "PASS")

    return RegressionLabSummaryOut(
        tag=baseline.get("tag", ""),
        model=baseline.get("model", ""),
        retriever=baseline.get("retriever", ""),
        confidence_model=baseline.get("confidence_model", ""),
        recorded_at=baseline.get("recorded_at", ""),
        dev=RegressionSplitStatsOut(
            split="dev",
            total=dev_total,
            passed=dev_passed,
            failed=dev_total - dev_passed,
            version=baseline.get("gold_version"),
            recorded_at=baseline.get("recorded_at", ""),
        ),
        holdout=RegressionSplitStatsOut(
            split="holdout", **_REGRESSION_HOLDOUT_MILESTONE
        ),
        cases=cases,
    )


@router.get(
    "/regression-lab/cases/{case_id}", response_model=RegressionCaseDetailOut
)
def get_regression_lab_case(case_id: str):
    """Drill-down for one recorded DEV case: full question, verdict and
    evidence trail from the saved run. Holdout cases are never served here —
    only case ids present in the dev baseline resolve."""
    baseline = _load_regression_json(_REGRESSION_BASELINE_FILE)
    result = baseline.get("results", {}).get(case_id)
    if result is None:
        raise HTTPException(status_code=404, detail="unknown regression case_id")

    dev_run = _load_regression_json(_REGRESSION_DEV_RUN_FILE)
    record = _regression_record(case_id, dev_run)
    if record is None:
        raise HTTPException(
            status_code=404, detail="no recorded evidence for this case"
        )

    return RegressionCaseDetailOut(
        case_id=case_id,
        category=_regression_category(case_id),
        status=result.get("status", "?"),
        confidence=result.get("confidence", 0.0),
        band=result.get("band", ""),
        accepted_count=_regression_accepted_count(record),
        question=record.get("question", ""),
        verdict=record.get("verdict", ""),
        evidence=[
            RegressionEvidenceOut(
                source_id=e.get("source_id", ""),
                title=e.get("title", ""),
                excerpt=e.get("excerpt", ""),
                verdict=e.get("verdict", ""),
                reason=e.get("reason", ""),
                relevance=e.get("relevance", 0.0),
                source_authority=e.get("source_authority", ""),
                document_id=e.get("document_id", ""),
                page=e.get("page"),
            )
            for e in record.get("evidence", [])
        ],
        checks_available=False,
    )


@router.post("/normalize", response_model=DecisionSpecOut)
def normalize_question(
    body: NormalizeIn,
    normalizer=Depends(get_normalizer),
):
    """Propose a structured DecisionSpec from free-text user input (ADR-014)."""
    spec = normalizer.normalize(body.question)
    return DecisionSpecOut.from_domain(spec, normalizer.version)


_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(filename: str) -> str:
    stem = Path(filename).stem.lower()
    slug = _SLUG_RE.sub("-", stem).strip("-") or "document"
    return f"{slug}-{uuid4().hex[:8]}"


@router.post("/documents", response_model=DocumentOut, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    session: Session = Depends(get_session),
):
    """Ingest one PDF into the evidence corpus (ADR-017 step 1).

    document_id is derived from the filename + a random suffix — never trust
    a client-supplied id as a stable key. Writes to a temp file because
    pdf_reader.extract_pages() reads by path.
    """
    if file.content_type != "application/pdf" and not file.filename.lower().endswith(
        ".pdf"
    ):
        raise HTTPException(status_code=400, detail="only PDF files are accepted")

    document_id = _slugify(file.filename)
    store = get_document_store(session)
    # Embed at ingest when the semantic retriever is active, so uploaded docs are
    # immediately searchable by meaning (no backfill step). Lexical mode skips it.
    embedder = get_embedder() if settings.retriever == "embedding" else None

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name
    try:
        chunks = ingest_pdf(
            tmp_path, document_id, title or file.filename, store, embedder=embedder
        )
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    if not chunks:
        raise HTTPException(
            status_code=422, detail="no extractable text found in this PDF"
        )
    return DocumentOut(
        document_id=document_id,
        title=title or file.filename,
        chunk_count=len(chunks),
    )


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(session: Session = Depends(get_session)):
    """List the ingested evidence corpus — confirms what an investigation can draw on."""
    store = get_document_store(session)
    return [DocumentOut.from_domain(d) for d in store.list_documents()]


@router.post("/investigations", response_model=InvestigationOut, status_code=201)
def create_investigation(
    body: CreateInvestigationIn = CreateInvestigationIn(),
    session: Session = Depends(get_session),
    engine=Depends(get_reasoning_engine),
):
    """Run the investigation. Uses the demo question if no question text supplied."""
    repo = get_repository(session)
    store = get_telemetry_store(session)
    use_case = CreateInvestigation(
        repo,
        engine,
        ExecutionRecorder(),
        get_cost_calculator(),
        store,
        document_store=get_document_store(session),
        retriever=get_retriever(),
        retrieval_trace_store=get_retrieval_trace_store(session),
        retrieval_top_k=settings.retrieval_top_k,
        confidence_model_version=settings.confidence_model_version,
        followup_queries_max=settings.retrieval_followup_queries_max,
        followup_top_k=settings.retrieval_followup_top_k,
    )
    question = (
        # A real user question stands on its own — do NOT inherit the demo
        # scenario's assumptions/constraints (those are AI-regulation-specific
        # and actively mislead the reasoner on any other topic).
        InvestigationQuestion(text=body.question)
        if body.question
        else DEMO_QUESTION
    )
    try:
        investigation = use_case.execute(question)
    except ConclusionWithoutEvidence:
        raise HTTPException(
            status_code=422,
            detail=(
                "no supporting evidence found for this question in the ingested "
                "document corpus — try an English question that the uploaded "
                "documents can actually answer"
            ),
        )
    return InvestigationOut.from_domain(investigation, store.get(investigation))


@router.get("/investigations/{root_id}/tree", response_model=list[TreeNodeOut])
def get_investigation_tree(
    root_id: str,
    session: Session = Depends(get_session),
):
    """Case = root investigation: returns root + all branch descendants."""
    repo = get_repository(session)
    try:
        nodes = GetInvestigationTree(repo).execute(root_id)
    except InvestigationNotFound:
        raise HTTPException(status_code=404, detail="investigation not found")
    return [TreeNodeOut.from_node(n) for n in nodes]


@router.get("/investigations/{investigation_id}", response_model=InvestigationOut)
def get_investigation(
    investigation_id: str,
    session: Session = Depends(get_session),
):
    repo = get_repository(session)
    try:
        investigation = repo.get(investigation_id)
    except InvestigationNotFound:
        raise HTTPException(status_code=404, detail="investigation not found")
    # Telemetry now survives reload (MVP-1): it is read back from the store.
    telemetry = get_telemetry_store(session).get(investigation)
    return InvestigationOut.from_domain(investigation, telemetry)


@router.post(
    "/investigations/{investigation_id}/challenge",
    response_model=InvestigationOut,
    status_code=201,
)
def challenge_investigation(
    investigation_id: str,
    body: ChallengeIn,
    session: Session = Depends(get_session),
    engine=Depends(get_reasoning_engine),
):
    """Challenge -> create a branch with the rejected evidence included (ADR-005)."""
    repo = get_repository(session)
    store = get_telemetry_store(session)
    use_case = ChallengeInvestigation(
        repo,
        engine,
        ExecutionRecorder(),
        get_cost_calculator(),
        store,
        document_store=get_document_store(session),
        retriever=get_retriever(),
        retrieval_trace_store=get_retrieval_trace_store(session),
        retrieval_top_k=settings.retrieval_top_k,
        confidence_model_version=settings.confidence_model_version,
        followup_queries_max=settings.retrieval_followup_queries_max,
        followup_top_k=settings.retrieval_followup_top_k,
    )
    if body.type == "exclude":
        challenge = ExcludeEvidence(body.evidence_source_id)
    else:
        challenge = IncludeRejectedEvidence(body.evidence_source_id)
    try:
        branch = use_case.execute(investigation_id, challenge)
    except InvestigationNotFound:
        raise HTTPException(status_code=404, detail="investigation not found")
    except DomainError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return InvestigationOut.from_domain(branch, store.get(branch))


@router.get(
    "/investigations/{branch_id}/comparison", response_model=ComparisonOut
)
def compare_investigation(
    branch_id: str,
    session: Session = Depends(get_session),
):
    """Side-by-side: a branch vs its parent (the wow-moment payload)."""
    repo = get_repository(session)
    use_case = CompareInvestigations(repo, get_telemetry_store(session))
    try:
        return ComparisonOut.from_domain(use_case.execute(branch_id))
    except InvestigationNotFound:
        raise HTTPException(status_code=404, detail="investigation not found")
    except CannotCompareRootInvestigation:
        raise HTTPException(
            status_code=400, detail="this investigation has no parent to compare against"
        )
