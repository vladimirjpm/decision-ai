"""Scoring: compare an Investigation against a scenario's expected ground truth.

Each check is independent and only runs if the scenario declares an expectation
for it. These checks are conceptually the same shape the future Analyzer
pipeline (ADR-008) will formalize — a benchmark check is an assessment over
(investigation, expected).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.investigation import EvidenceVerdict, Investigation


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str


@dataclass
class ScenarioResult:
    id: str
    description: str
    passed: bool
    confidence: float | None
    conclusion: str
    checks: list[CheckResult] = field(default_factory=list)
    # raw output for the report / baseline
    accepted: list[str] = field(default_factory=list)
    contradicts: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    supporting: list[str] = field(default_factory=list)


def _ids(investigation: Investigation, verdict: EvidenceVerdict) -> list[str]:
    return sorted(e.source_id for e in investigation.evidence if e.verdict is verdict)


def _check_set(name: str, expected: list[str], actual: list[str]) -> CheckResult:
    exp, act = sorted(expected), sorted(actual)
    ok = exp == act
    detail = "match" if ok else f"expected {exp}, got {act}"
    return CheckResult(name, ok, detail)


def score(scenario: dict, investigation: Investigation) -> ScenarioResult:
    expect = scenario.get("expect", {})
    conclusion = investigation.conclusion
    confidence = conclusion.confidence.value if conclusion else None

    accepted = _ids(investigation, EvidenceVerdict.ACCEPTED)
    contradicts = _ids(investigation, EvidenceVerdict.CONTRADICTS)
    rejected = _ids(investigation, EvidenceVerdict.REJECTED)
    supporting = sorted(conclusion.supporting_evidence_ids) if conclusion else []

    checks: list[CheckResult] = []
    if "accepted" in expect:
        checks.append(_check_set("accepted evidence", expect["accepted"], accepted))
    if "contradicts" in expect:
        checks.append(_check_set("contradicting evidence", expect["contradicts"], contradicts))
    if "rejected" in expect:
        checks.append(_check_set("rejected evidence", expect["rejected"], rejected))
    if "supporting" in expect:
        checks.append(_check_set("supporting evidence", expect["supporting"], supporting))

    cmin = expect.get("confidence_min")
    cmax = expect.get("confidence_max")
    if cmin is not None and cmax is not None:
        ok = confidence is not None and cmin <= confidence <= cmax
        detail = (
            f"{confidence} in [{cmin}, {cmax}]"
            if ok
            else f"{confidence} NOT in [{cmin}, {cmax}]"
        )
        checks.append(CheckResult("confidence range", ok, detail))

    return ScenarioResult(
        id=scenario["id"],
        description=scenario.get("description", ""),
        passed=all(c.ok for c in checks),
        confidence=confidence,
        conclusion=conclusion.text if conclusion else "",
        checks=checks,
        accepted=accepted,
        contradicts=contradicts,
        rejected=rejected,
        supporting=supporting,
    )
