"""Level 0 — integrity of the controlled regression corpus (ADR-019).

Deterministic, offline, CI-safe: no embedder, no network, SQLite in-memory.
The truth layer is declared twice (manifest facts vs document text; gold cases
vs manifest) and this module reconciles the declarations:

  - every fact `text` appears exactly once in its document (raw file AND in
    exactly one ingested chunk — so chunking cannot split an anchor);
  - supersession chains link same-scope facts, move strictly forward in time,
    and are acyclic;
  - at most one *current* fact per scope (current = scoped, not superseded,
    not a corroboration);
  - `corroborates` targets exist and share the scope;
  - gold/holdout cross-references (facts, documents, scopes, bands) resolve;
  - `expected_scope_absent` scopes are genuinely absent from the manifest.

Matching is whitespace-normalized (markdown line wrapping is not meaningful)
but case-sensitive.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.infrastructure.db import models  # noqa: F401 (register models on Base)
from app.infrastructure.db.base import Base
from app.infrastructure.db.document_store import SqlAlchemyDocumentStore
from app.infrastructure.ingestion.service import ingest_text

SYNTH_DIR = Path(__file__).parent
CORPUS_DIR = SYNTH_DIR / "corpus"

VALID_AUTHORITIES = {"official_policy", "product_spec", "exec_memo", "press_release", "forum_post", "news"}
VALID_ROLES = {"anchor", "trap", "distractor", "duplicate"}
VALID_VERDICT_CLASSES = {"answerable", "negative", "insufficient_evidence", "false_premise"}
VALID_CATEGORIES = {
    "positive_control", "version_conflict", "negation", "similar_entities",
    "authority_conflict", "multi_hop", "no_evidence", "duplicates", "false_premise",
}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _load(name: str) -> dict:
    return json.loads((SYNTH_DIR / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def manifest() -> dict:
    return _load("manifest.json")


@pytest.fixture(scope="module")
def gold() -> dict:
    return _load("gold.json")


@pytest.fixture(scope="module")
def holdout() -> dict:
    return _load("gold_holdout.json")


@pytest.fixture(scope="module")
def facts_by_id(manifest) -> dict:
    out = {}
    for doc in manifest["documents"]:
        for fact in doc["facts"]:
            assert fact["id"] not in out, f"duplicate fact id {fact['id']}"
            out[fact["id"]] = {**fact, "document_id": doc["id"], "doc_date": doc["doc_date"]}
    return out


def _effective_date(fact: dict) -> date:
    return date.fromisoformat(fact.get("effective_date") or fact["doc_date"])


@pytest.fixture(scope="module")
def ingested_chunks(manifest) -> dict:
    """document_id -> list of normalized chunk texts, via the REAL ingestion
    path (reader -> chunker -> store), so a fact split across chunks fails here
    and not silently at evidence-mapping time."""
    engine = create_engine("sqlite://", future=True)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    store = SqlAlchemyDocumentStore(session)
    for doc in manifest["documents"]:
        ingest_text(CORPUS_DIR / doc["file"], doc["id"], doc["title"], store)
    by_doc: dict[str, list[str]] = {}
    for chunk in store.list_all_chunks():
        by_doc.setdefault(chunk.document_id, []).append(_normalize(chunk.text))
    return by_doc


# --- documents & facts --------------------------------------------------------


def test_document_metadata_valid(manifest):
    ids = [d["id"] for d in manifest["documents"]]
    assert len(ids) == len(set(ids)), "duplicate document ids"
    for doc in manifest["documents"]:
        assert (CORPUS_DIR / doc["file"]).is_file(), f"missing corpus file {doc['file']}"
        assert doc["authority"] in VALID_AUTHORITIES, f"{doc['id']}: bad authority"
        assert doc["role"] in VALID_ROLES, f"{doc['id']}: bad role"
        date.fromisoformat(doc["doc_date"])
        if doc["role"] == "duplicate":
            assert doc.get("duplicate_of") in ids, f"{doc['id']}: duplicate_of must name a document"


def test_fact_text_appears_exactly_once_in_raw_file(manifest):
    for doc in manifest["documents"]:
        raw = _normalize((CORPUS_DIR / doc["file"]).read_text(encoding="utf-8"))
        for fact in doc["facts"]:
            n = raw.count(_normalize(fact["text"]))
            assert n == 1, f"{fact['id']}: found {n} times in {doc['file']} (need exactly 1)"


def test_fact_lands_in_exactly_one_chunk(manifest, ingested_chunks):
    for doc in manifest["documents"]:
        chunks = ingested_chunks.get(doc["id"], [])
        assert chunks, f"{doc['id']}: no chunks ingested"
        for fact in doc["facts"]:
            hits = sum(1 for c in chunks if _normalize(fact["text"]) in c)
            assert hits == 1, (
                f"{fact['id']}: matched {hits} chunks of {doc['id']} — "
                "an anchor must map to exactly one chunk (split or duplicated by chunking?)"
            )


# --- supersession chains & scopes ---------------------------------------------


def test_supersession_chains_valid(facts_by_id):
    for fact in facts_by_id.values():
        target_id = fact.get("superseded_by")
        if target_id is None:
            continue
        assert target_id in facts_by_id, f"{fact['id']}: superseded_by {target_id} does not exist"
        target = facts_by_id[target_id]
        assert fact.get("scope"), f"{fact['id']}: chained facts must declare a scope"
        assert fact.get("scope") == target.get("scope"), (
            f"{fact['id']} -> {target_id}: supersession across scopes "
            f"({fact.get('scope')} vs {target.get('scope')})"
        )
        assert _effective_date(target) > _effective_date(fact), (
            f"{fact['id']} -> {target_id}: superseding fact must be strictly later"
        )


def test_supersession_chains_acyclic(facts_by_id):
    for start in facts_by_id:
        seen, cur = set(), start
        while facts_by_id[cur].get("superseded_by"):
            assert cur not in seen, f"supersession cycle through {start}"
            seen.add(cur)
            cur = facts_by_id[cur]["superseded_by"]


def test_at_most_one_current_fact_per_scope(facts_by_id):
    current_by_scope: dict[str, list[str]] = {}
    for fact in facts_by_id.values():
        scope = fact.get("scope")
        if scope and not fact.get("superseded_by") and not fact.get("corroborates"):
            current_by_scope.setdefault(scope, []).append(fact["id"])
    conflicts = {s: ids for s, ids in current_by_scope.items() if len(ids) > 1}
    assert not conflicts, f"undeclared conflicts — >1 current fact per scope: {conflicts}"


def test_corroborates_valid(facts_by_id):
    for fact in facts_by_id.values():
        target_id = fact.get("corroborates")
        if target_id is None:
            continue
        assert target_id != fact["id"], f"{fact['id']}: corroborates itself"
        assert target_id in facts_by_id, f"{fact['id']}: corroborates {target_id} does not exist"
        target = facts_by_id[target_id]
        if fact.get("scope") and target.get("scope"):
            assert fact["scope"] == target["scope"], (
                f"{fact['id']} corroborates {target_id} but scopes differ"
            )


# --- gold / holdout cross-references ------------------------------------------


def _all_cases(gold, holdout):
    return [("gold.json", c) for c in gold["cases"]] + [
        ("gold_holdout.json", c) for c in holdout["cases"]
    ]


def test_versions_present(gold, holdout):
    assert isinstance(gold.get("gold_version"), int)
    assert isinstance(holdout.get("holdout_version"), int)


def test_case_ids_unique_and_categories_valid(gold, holdout):
    cases = _all_cases(gold, holdout)
    ids = [c["id"] for _, c in cases]
    assert len(ids) == len(set(ids)), "case ids must be unique across dev + holdout"
    for src, case in cases:
        assert case["category"] in VALID_CATEGORIES, f"{src}/{case['id']}: bad category"
        assert case["expected"]["verdict_class"] in VALID_VERDICT_CLASSES, (
            f"{src}/{case['id']}: bad verdict_class"
        )
        assert isinstance(case.get("xfail"), bool), f"{src}/{case['id']}: xfail must be bool"


def test_case_references_resolve(gold, holdout, facts_by_id, manifest):
    doc_ids = {d["id"] for d in manifest["documents"]}
    scopes_in_use = {f.get("scope") for f in facts_by_id.values() if f.get("scope")}
    for src, case in _all_cases(gold, holdout):
        ev = case.get("evidence", {})
        for fid in ev.get("required_facts", []):
            assert fid in facts_by_id, f"{src}/{case['id']}: unknown required fact {fid}"
        forbidden = ev.get("forbidden_facts", [])
        if forbidden != "derive_from_scope":
            for fid in forbidden:
                assert fid in facts_by_id, f"{src}/{case['id']}: unknown forbidden fact {fid}"
        else:
            assert ev.get("required_facts"), (
                f"{src}/{case['id']}: derive_from_scope needs required_facts to derive from"
            )
            for fid in ev["required_facts"]:
                assert facts_by_id[fid].get("scope"), (
                    f"{src}/{case['id']}: derive_from_scope requires scoped required_facts ({fid})"
                )
        absent = ev.get("expected_scope_absent")
        if absent is not None:
            assert absent not in scopes_in_use, (
                f"{src}/{case['id']}: scope '{absent}' EXISTS in the manifest — "
                "this is no longer a no-evidence case; rewrite or retire it"
            )
        for doc_id in case.get("retrieval", {}).get("must_include_documents", []):
            assert doc_id in doc_ids, f"{src}/{case['id']}: unknown document {doc_id}"
        probe = case.get("retrieval", {}).get("followup_probe")
        if probe is not None:
            assert probe.get("query"), f"{src}/{case['id']}: followup_probe needs a query"
            assert isinstance(probe.get("top_k"), int) and probe["top_k"] > 0, (
                f"{src}/{case['id']}: followup_probe needs a positive top_k"
            )
            for doc_id in probe.get("must_include_documents", []):
                assert doc_id in doc_ids, (
                    f"{src}/{case['id']}: followup_probe unknown document {doc_id}"
                )
        if "accepted_min" in ev and "accepted_max" in ev:
            assert ev["accepted_min"] <= ev["accepted_max"], f"{src}/{case['id']}: min > max"


_KNOWN_BREAKDOWN_RULES = {"single_voice_cap", "dedup_cluster"}


def test_false_premise_requires_grounded_acceptance(gold, holdout):
    """Review invariant (2026-07-04): a false_premise case MUST demand accepted
    evidence (accepted_min >= 1). Rejecting a premise without any accepted
    evidence is an insufficient_evidence outcome, not false_premise — if the
    corpus holds no refuting fact, the case is misclassified."""
    for src, case in _all_cases(gold, holdout):
        is_fp = (case["category"] == "false_premise"
                 or case["expected"]["verdict_class"] == "false_premise")
        if is_fp:
            got = case.get("evidence", {}).get("accepted_min", 0)
            assert got >= 1, (
                f"{src}/{case['id']}: false_premise requires accepted_min >= 1 "
                f"(got {got}) — either add the refuting fact anchor or "
                "reclassify as insufficient_evidence"
            )


def test_no_vacuous_confidence_band_max(gold, holdout):
    """Review lint (2026-07-04): band_max 'high' is the top band — it
    constrains nothing. Pin a real band or delete the line."""
    for src, case in _all_cases(gold, holdout):
        assert case["expected"].get("confidence_band_max") != "high", (
            f"{src}/{case['id']}: confidence_band_max 'high' is a vacuous assert"
        )


def test_breakdown_requires_rules_known(gold, holdout):
    for src, case in _all_cases(gold, holdout):
        for rule in case["expected"].get("breakdown_requires", []):
            assert rule in _KNOWN_BREAKDOWN_RULES, (
                f"{src}/{case['id']}: unknown breakdown_requires rule {rule!r}"
            )


def test_forbidden_facts_not_colocated_with_required(gold, holdout, facts_by_id, ingested_chunks):
    """Chunk-granularity invariant (found 2026-07-04 via ctl-003): forbidden
    facts resolve to CHUNK ids, so a forbidden fact sharing a chunk with a
    required fact makes the case unsatisfiable — required demands the chunk be
    in-play/accepted, forbidden demands it not be accepted."""
    def anchor(fact_id: str) -> tuple[str, int]:
        fact = facts_by_id[fact_id]
        doc_chunks = ingested_chunks[fact["document_id"]]
        hits = [i for i, text in enumerate(doc_chunks)
                if _normalize(fact["text"]) in text]
        assert len(hits) == 1  # guaranteed by test_fact_lands_in_exactly_one_chunk
        return fact["document_id"], hits[0]

    for src, case in _all_cases(gold, holdout):
        ev = case.get("evidence", {})
        forbidden = ev.get("forbidden_facts", [])
        if forbidden == "derive_from_scope" or not forbidden:
            continue  # derived facts live in superseded docs, not shared chunks
        required_anchors = {anchor(fid) for fid in ev.get("required_facts", [])}
        for fid in forbidden:
            assert anchor(fid) not in required_anchors, (
                f"{src}/{case['id']}: forbidden fact {fid} shares a chunk with "
                "a required fact — the case can never pass (chunk-granularity limit)"
            )


def test_confidence_bands_consistent(gold, holdout):
    for spec in (gold, holdout):
        bands = spec["confidence_bands"]
        assert set(bands) == {"low", "medium", "high"}
        for src_case in spec["cases"]:
            exp = src_case["expected"]
            for key in ("confidence_band_min", "confidence_band_max"):
                if key in exp:
                    assert exp[key] in bands, f"{src_case['id']}: unknown band {exp[key]}"


def test_supersession_contract_valid(gold, holdout, facts_by_id):
    """Rotation invariant (2026-07-04, ADR-023 / ver-h02): a supersession_contract
    must reference an actual supersession pair — superseded_fact.superseded_by ==
    current_fact, same scope (guaranteed transitively by chain checks), current
    fact not itself superseded and listed in required_facts (the contract demands
    it accepted; requiring it keeps retrieval accountable too). Cases using the
    contract must not ALSO derive forbidden facts from scope — the contract IS
    the per-case replacement for that proxy."""
    for src, case in _all_cases(gold, holdout):
        ev = case.get("evidence", {})
        contract = ev.get("supersession_contract")
        if contract is None:
            continue
        cur, old = contract["current_fact"], contract["superseded_fact"]
        assert cur in facts_by_id, f"{src}/{case['id']}: unknown current_fact {cur}"
        assert old in facts_by_id, f"{src}/{case['id']}: unknown superseded_fact {old}"
        assert facts_by_id[old].get("superseded_by") == cur, (
            f"{src}/{case['id']}: {old} is not superseded by {cur}"
        )
        assert not facts_by_id[cur].get("superseded_by"), (
            f"{src}/{case['id']}: current_fact {cur} is itself superseded"
        )
        assert cur in ev.get("required_facts", []), (
            f"{src}/{case['id']}: current_fact {cur} must be in required_facts"
        )
        assert ev.get("forbidden_facts") != "derive_from_scope", (
            f"{src}/{case['id']}: supersession_contract replaces derive_from_scope — "
            "using both double-counts the superseded fact"
        )


def test_required_facts_not_superseded(gold, holdout, facts_by_id):
    """A case must never REQUIRE a stale fact as supporting evidence."""
    for src, case in _all_cases(gold, holdout):
        for fid in case.get("evidence", {}).get("required_facts", []):
            assert not facts_by_id[fid].get("superseded_by"), (
                f"{src}/{case['id']}: required fact {fid} is superseded"
            )
