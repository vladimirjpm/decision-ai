"""Deterministic, explainable confidence model (v2).

No LLM, no randomness: confidence is a pure function of the evaluated evidence.
The point is explainability — every input produces the same score AND a
breakdown of exactly which evidence moved it and by how much, so the UI can
answer "why X%?" with real numbers.

v2 (vs v1): the base is the **neutral, no-information prior of 0.50** — the only
defensible starting point ("before any evidence we know nothing → 50/50"). v1
used a hand-tuned 0.45, which was not defensible to ask "why not 0.40?". The
score is also capped below 1.0 (MAX_CONFIDENCE): the platform never claims 100%
certainty. Future v3 will tie weights to source tier instead of a flat weight.

Rules:
- start from the neutral 0.50 prior ("uncertainty / no evidence yet");
- a strong accepted source (relevance >= STRONG_THRESHOLD) raises confidence,
  weighted by its relevance;
- a contradicting source lowers confidence, weighted by its relevance;
- a rejected (excluded) source has no effect;
- a weak accepted source (relevance < STRONG_THRESHOLD) — e.g. a previously
  rejected source the user insisted on including — lowers confidence by a fixed
  dilution penalty;
- the result is clamped to [0, MAX_CONFIDENCE] (never a claim of certainty).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .investigation import (
    Confidence,
    ConfidenceContribution,
    EvidenceRef,
    EvidenceVerdict,
)

# Version of this model. Persisted on every conclusion so a score can always be
# attributed to the model that produced it (calibration, v1-vs-v2 comparison).
MODEL_VERSION = "v2"

# Tunable, but fixed and documented so the score is reproducible.
BASE = 0.50  # neutral, no-information prior ("uncertainty / no evidence yet")
SUPPORT_WEIGHT = 0.28
CONTRADICT_WEIGHT = 0.28
WEAK_PENALTY = 0.20
STRONG_THRESHOLD = 0.6
# The platform never claims certainty: confidence is capped below 100%.
MAX_CONFIDENCE = 0.99


@dataclass(frozen=True)
class ConfidenceAssessment:
    score: Confidence
    breakdown: tuple[ConfidenceContribution, ...]
    version: str


def _clamp(x: float) -> float:
    return min(MAX_CONFIDENCE, max(0.0, x))


def _pct(x: float) -> int:
    return round(x * 100)


def assess_confidence(evidence: Iterable[EvidenceRef]) -> ConfidenceAssessment:
    # The base is the neutral prior. It is kept in the breakdown so the math is
    # complete and reproducible, but the UI renders it as an anchor ("started
    # from uncertainty: 50%"), not as a normal +50 contribution row.
    factors: list[ConfidenceContribution] = [
        ConfidenceContribution(
            "Started from uncertainty",
            None,
            round(BASE, 4),
            "base",
            detail=f"Neutral {_pct(BASE)}% prior — no evidence weighed yet",
        )
    ]

    for e in evidence:
        if e.verdict is EvidenceVerdict.REJECTED:
            continue  # excluded — no effect while rejected

        if e.verdict is EvidenceVerdict.ACCEPTED:
            if e.relevance >= STRONG_THRESHOLD:
                delta = round(SUPPORT_WEIGHT * e.relevance, 4)
                factors.append(
                    ConfidenceContribution(
                        e.title,
                        e.source_id,
                        delta,
                        "support",
                        detail=f"{_pct(e.relevance)}% relevance × {SUPPORT_WEIGHT} support weight",
                    )
                )
            else:
                # Weak / user-included evidence dilutes a precise conclusion.
                factors.append(
                    ConfidenceContribution(
                        e.title,
                        e.source_id,
                        round(-WEAK_PENALTY, 4),
                        "weak",
                        detail=f"Fixed {WEAK_PENALTY} dilution penalty (weak included source)",
                    )
                )
        elif e.verdict is EvidenceVerdict.CONTRADICTS:
            delta = round(-CONTRADICT_WEIGHT * e.relevance, 4)
            factors.append(
                ConfidenceContribution(
                    e.title,
                    e.source_id,
                    delta,
                    "contradict",
                    detail=f"{_pct(e.relevance)}% relevance × {CONTRADICT_WEIGHT} contradiction weight",
                )
            )

    raw = round(sum(f.delta for f in factors), 4)
    return ConfidenceAssessment(Confidence(_clamp(raw)), tuple(factors), MODEL_VERSION)


# --- v3: grouped support + diminishing returns + single-source cap ----------
#
# v2 counts each accepted chunk as an independent confirmation. On a real corpus
# that over-counts: N chunks from ONE document push confidence to the 0.99 cap,
# and — measured on paraphrases of the same question — the single-document runs
# were the MOST confident (0.90–0.99) while the one run that pulled a second
# document dropped to 0.46 (project-eval-suite, ADR-018). v3 fixes exactly that:
#
#   - support is grouped by document_id; within a document each further chunk
#     contributes less (geometric decay), so N chunks ≈ ~2× one chunk, not N×;
#   - when only ONE independent document backs the verdict, confidence is capped
#     at SINGLE_SOURCE_CAP — one source cannot read as high certainty;
#   - contradiction is grouped the same way (N contradicting chunks of one paper
#     over-count symmetrically to support); weak dilution stays a per-chunk penalty.
#
# Contributions are one row per chunk (UI keys on source_id); the cap, when it
# bites, is its own explicit "cap" row so the breakdown still sums to the score.
MODEL_VERSION_V3 = "v3"
WITHIN_DOC_DECAY = 0.5  # each further chunk in the same document counts half
SINGLE_SOURCE_CAP = 0.65  # one independent document → confidence limited here


def assess_confidence_v3(evidence: Iterable[EvidenceRef]) -> ConfidenceAssessment:
    factors: list[ConfidenceContribution] = [
        ConfidenceContribution(
            "Started from uncertainty",
            None,
            round(BASE, 4),
            "base",
            detail=f"Neutral {_pct(BASE)}% prior — no evidence weighed yet",
        )
    ]

    # Group strong support AND contradiction by document (same over-counting risk
    # runs both ways: N chunks of one paper are not N independent facts). Weak
    # dilution stays per-chunk — it is a fixed penalty, not an evidence count.
    support_by_doc: dict[str, list[EvidenceRef]] = {}
    contradict_by_doc: dict[str, list[EvidenceRef]] = {}
    for e in evidence:
        if e.verdict is EvidenceVerdict.REJECTED:
            continue
        if e.verdict is EvidenceVerdict.ACCEPTED:
            if e.relevance >= STRONG_THRESHOLD:
                support_by_doc.setdefault(e.document_id, []).append(e)
            else:
                factors.append(
                    ConfidenceContribution(
                        e.title,
                        e.source_id,
                        round(-WEAK_PENALTY, 4),
                        "weak",
                        detail=f"Fixed {WEAK_PENALTY} dilution penalty (weak included source)",
                    )
                )
        elif e.verdict is EvidenceVerdict.CONTRADICTS:
            contradict_by_doc.setdefault(e.document_id, []).append(e)

    def _grouped(
        by_doc: dict[str, list[EvidenceRef]], weight: float, kind: str, verb: str
    ) -> None:
        # weight is signed: +support raises, -contradict lowers. Within a document
        # the highest-relevance chunk counts full; each further chunk decays, so N
        # chunks of one document ≈ ~2× one, never N×.
        for doc_id, refs in by_doc.items():
            doc_label = doc_id or "unknown document"
            for rank, e in enumerate(sorted(refs, key=lambda r: r.relevance, reverse=True)):
                decay = WITHIN_DOC_DECAY**rank
                delta = round(weight * e.relevance * decay, 4)
                if rank == 0:
                    detail = f"{_pct(e.relevance)}% relevance × {abs(weight)} {verb} weight (1st in {doc_label})"
                else:
                    detail = (
                        f"{_pct(e.relevance)}% relevance × {abs(weight)} × decay {decay:g} "
                        f"(#{rank + 1} in {doc_label} — diminishing returns)"
                    )
                factors.append(
                    ConfidenceContribution(e.title, e.source_id, delta, kind, detail=detail)
                )

    _grouped(support_by_doc, SUPPORT_WEIGHT, "support", "support")
    _grouped(contradict_by_doc, -CONTRADICT_WEIGHT, "contradict", "contradiction")

    raw = round(sum(f.delta for f in factors), 4)

    # One independent document can't justify high certainty — cap it, and record
    # the cap as an explicit row so the breakdown reconciles to the final score.
    independent_docs = len(support_by_doc)
    if independent_docs <= 1 and raw > SINGLE_SOURCE_CAP:
        cap_delta = round(SINGLE_SOURCE_CAP - raw, 4)
        factors.append(
            ConfidenceContribution(
                "Single independent source",
                None,
                cap_delta,
                "cap",
                detail=f"Only one independent document — confidence limited to {_pct(SINGLE_SOURCE_CAP)}%",
            )
        )
        raw = round(raw + cap_delta, 4)

    return ConfidenceAssessment(Confidence(_clamp(raw)), tuple(factors), MODEL_VERSION_V3)


# --- v4: derivative dedup + authority weighting + monotonic support (ADR-022) --
#
# v3's three measured gaps, fixed together:
#   1. INDEPENDENCE BY CLUSTER — a press release and its syndicated copies pass
#      v3's document_id grouping as N independent voices (dup-* hit 0.99).
#      v4 union-finds accepted/contradicting evidence into clusters: same
#      document OR near-identical stored excerpts (token containment >= 0.9,
#      measured: copies sit at 0.93-1.00, genuine reworded corroboration at
#      ~0.5). A cluster is ONE voice — within-cluster decay, and the
#      single-source cap counts support CLUSTERS.
#   2. AUTHORITY WEIGHTING — each contribution (support AND contradiction,
#      symmetric) is scaled by the engine-proposed source_authority label via
#      the versioned table below; unknown/empty weighs 1.0, so v4 degrades
#      gracefully on pre-v4 evidence.
#   3. MONOTONIC SUPPORT — completes ADR-018 §1: the WEAK_PENALTY cliff is
#      gone; accepted evidence contributes >= 0, scaled by relevance.
MODEL_VERSION_V4 = "v4"
DERIVATIVE_CONTAINMENT = 0.9  # excerpt token-containment that marks a derivative copy
AUTHORITY_WEIGHTS = {
    "official_policy": 1.00,
    "specification": 1.00,
    "internal_memo": 0.90,
    "press_release": 0.70,
    "news_report": 0.70,
    "forum_post": 0.40,
}
NEUTRAL_AUTHORITY = 1.00  # unknown / empty label


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> frozenset[str]:
    return frozenset(_TOKEN_RE.findall(text.lower()))


def _containment(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def _cluster_evidence(items: list[EvidenceRef]) -> list[list[EvidenceRef]]:
    """Union-find into independence clusters: same document_id OR excerpts at
    containment >= DERIVATIVE_CONTAINMENT. Deterministic (input order kept)."""
    parent = list(range(len(items)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        parent[find(i)] = find(j)

    toks = [_tokens(e.excerpt) for e in items]
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            same_doc = items[i].document_id and items[i].document_id == items[j].document_id
            if same_doc or _containment(toks[i], toks[j]) >= DERIVATIVE_CONTAINMENT:
                union(i, j)

    groups: dict[int, list[EvidenceRef]] = {}
    for i, e in enumerate(items):
        groups.setdefault(find(i), []).append(e)
    return list(groups.values())


def _authority(e: EvidenceRef) -> float:
    return AUTHORITY_WEIGHTS.get(e.source_authority, NEUTRAL_AUTHORITY)


def assess_confidence_v4(evidence: Iterable[EvidenceRef]) -> ConfidenceAssessment:
    factors: list[ConfidenceContribution] = [
        ConfidenceContribution(
            "Started from uncertainty",
            None,
            round(BASE, 4),
            "base",
            detail=f"Neutral {_pct(BASE)}% prior — no evidence weighed yet",
        )
    ]

    support: list[EvidenceRef] = []
    contradict: list[EvidenceRef] = []
    for e in evidence:
        if e.verdict is EvidenceVerdict.ACCEPTED:
            support.append(e)
        elif e.verdict is EvidenceVerdict.CONTRADICTS:
            contradict.append(e)
        # REJECTED: no effect

    def _grouped(items: list[EvidenceRef], weight: float, kind: str, verb: str) -> int:
        clusters = _cluster_evidence(items)
        for cluster in clusters:
            ranked = sorted(cluster, key=lambda r: r.relevance, reverse=True)
            lead = ranked[0]
            docs = {e.document_id or "unknown document" for e in cluster}
            for rank, e in enumerate(ranked):
                decay = WITHIN_DOC_DECAY**rank
                auth = _authority(e)
                delta = round(weight * e.relevance * auth * decay, 4)
                parts = [f"{_pct(e.relevance)}% relevance × {abs(weight)} {verb} weight"]
                if auth != NEUTRAL_AUTHORITY:
                    parts.append(f"× {auth:g} authority ({e.source_authority})")
                if rank > 0:
                    where = (
                        f"counted with {lead.document_id or 'lead source'}"
                        if e.document_id != lead.document_id
                        else f"#{rank + 1} in {e.document_id or 'unknown document'}"
                    )
                    parts.append(
                        f"× decay {decay:g} ({where} — "
                        + (
                            "near-identical excerpt, not an independent voice"
                            if e.document_id != lead.document_id
                            else "diminishing returns"
                        )
                        + ")"
                    )
                elif len(docs) > 1:
                    parts.append(f"(leads a cluster of {len(cluster)} near-identical excerpts)")
                factors.append(
                    ConfidenceContribution(e.title, e.source_id, delta, kind, detail=" ".join(parts))
                )
        return len(clusters)

    support_clusters = _grouped(support, SUPPORT_WEIGHT, "support", "support")
    _grouped(contradict, -CONTRADICT_WEIGHT, "contradict", "contradiction")

    raw = round(sum(f.delta for f in factors), 4)

    if support_clusters <= 1 and raw > SINGLE_SOURCE_CAP:
        cap_delta = round(SINGLE_SOURCE_CAP - raw, 4)
        factors.append(
            ConfidenceContribution(
                "Single independent voice",
                None,
                cap_delta,
                "cap",
                detail=(
                    f"Only one independent evidence cluster supports the conclusion — "
                    f"confidence limited to {_pct(SINGLE_SOURCE_CAP)}%"
                ),
            )
        )
        raw = round(raw + cap_delta, 4)

    return ConfidenceAssessment(Confidence(_clamp(raw)), tuple(factors), MODEL_VERSION_V4)


# Registry so the application layer can pick a model by version string without
# importing config into the domain. Old runs keep their stored version; new runs
# use whatever the caller selects.
_MODELS = {
    MODEL_VERSION: assess_confidence,
    MODEL_VERSION_V3: assess_confidence_v3,
    MODEL_VERSION_V4: assess_confidence_v4,
}


def assess_confidence_by_version(
    version: str, evidence: Iterable[EvidenceRef]
) -> ConfidenceAssessment:
    """Dispatch to the requested confidence model. Unknown version → v2 (safe
    default), so a bad config never crashes a run."""
    return _MODELS.get(version, assess_confidence)(evidence)
