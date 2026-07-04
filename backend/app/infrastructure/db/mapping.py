"""Translation between the pure domain aggregate and the ORM models.

Keeping this in one place means the domain never imports SQLAlchemy and the
ORM never leaks into the domain.
"""

from __future__ import annotations

from app.domain.investigation import (
    Conclusion,
    Confidence,
    ConfidenceContribution,
    EvidenceRef,
    EvidenceVerdict,
    Hypothesis,
    Investigation,
    InvestigationQuestion,
    InvestigationStatus,
)

from .models import (
    ConclusionModel,
    ConclusionSupportModel,
    EvidenceModel,
    HypothesisModel,
    InvestigationModel,
)


def investigation_to_model(inv: Investigation) -> InvestigationModel:
    model = InvestigationModel(
        id=inv.id,
        parent_id=inv.parent_id,
        status=inv.status.value,
        question_text=inv.question.text,
        assumptions=list(inv.question.assumptions),
        constraints=list(inv.question.constraints),
        challenge_description=inv.challenge_description,
        created_at=inv.created_at,
    )
    model.hypotheses = [
        HypothesisModel(hyp_id=h.id, statement=h.statement, position=i)
        for i, h in enumerate(inv.hypotheses)
    ]
    model.evidence = [
        EvidenceModel(
            source_id=e.source_id,
            title=e.title,
            excerpt=e.excerpt,
            verdict=e.verdict.value,
            reason=e.reason,
            relevance=e.relevance,
            relevance_rationale=e.relevance_rationale,
            document_id=e.document_id,
            page=e.page,
            chunk_id=e.chunk_id,
            hypothesis_id=e.hypothesis_id,
            source_authority=e.source_authority,
            role=e.role,
            comparison_group=e.comparison_group,
            comparison_direction=e.comparison_direction,
        )
        for e in inv.evidence
    ]
    if inv.conclusion is not None:
        model.conclusion = ConclusionModel(
            text=inv.conclusion.text,
            confidence=inv.conclusion.confidence.value,
            confidence_model_version=inv.conclusion.confidence_model_version,
            breakdown=[
                {
                    "label": f.label,
                    "source_id": f.source_id,
                    "delta": f.delta,
                    "kind": f.kind,
                    "detail": f.detail,
                }
                for f in inv.conclusion.breakdown
            ],
            support=[
                ConclusionSupportModel(evidence_source_id=sid)
                for sid in inv.conclusion.supporting_evidence_ids
            ],
        )
    return model


def model_to_investigation(model: InvestigationModel) -> Investigation:
    question = InvestigationQuestion(
        text=model.question_text,
        assumptions=tuple(model.assumptions or ()),
        constraints=tuple(model.constraints or ()),
    )
    hypotheses = [
        Hypothesis(id=h.hyp_id, statement=h.statement)
        for h in sorted(model.hypotheses, key=lambda h: h.position)
    ]
    evidence = [
        EvidenceRef(
            source_id=e.source_id,
            title=e.title,
            excerpt=e.excerpt,
            verdict=EvidenceVerdict(e.verdict),
            reason=e.reason,
            relevance=e.relevance,
            relevance_rationale=e.relevance_rationale or "",
            document_id=e.document_id or "",
            page=e.page,
            chunk_id=e.chunk_id or "",
            hypothesis_id=e.hypothesis_id,
            source_authority=e.source_authority or "",
            role=e.role or "",
            comparison_group=e.comparison_group or "",
            comparison_direction=e.comparison_direction or "",
        )
        for e in model.evidence
    ]
    conclusion = None
    if model.conclusion is not None:
        conclusion = Conclusion(
            text=model.conclusion.text,
            supporting_evidence_ids=tuple(
                s.evidence_source_id for s in model.conclusion.support
            ),
            confidence=Confidence(model.conclusion.confidence),
            confidence_model_version=model.conclusion.confidence_model_version or "",
            breakdown=tuple(
                ConfidenceContribution(
                    label=b["label"],
                    source_id=b.get("source_id"),
                    delta=b["delta"],
                    kind=b["kind"],
                    detail=b.get("detail", ""),
                )
                for b in (model.conclusion.breakdown or [])
            ),
        )
    return Investigation.rehydrate(
        id=model.id,
        question=question,
        status=InvestigationStatus(model.status),
        hypotheses=hypotheses,
        evidence=evidence,
        conclusion=conclusion,
        parent_id=model.parent_id,
        challenge_description=model.challenge_description,
        created_at=model.created_at,
    )
