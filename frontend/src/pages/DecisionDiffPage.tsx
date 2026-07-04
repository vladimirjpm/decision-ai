import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getComparison } from "../api";
import type { Comparison } from "../types";
import { branchLabel } from "../branch";
import ConfidenceDiff from "../components/diff/ConfidenceDiff";
import ConclusionDiff from "../components/diff/ConclusionDiff";
import EvidenceChangelist from "../components/diff/EvidenceChangelist";
import WhyChanged from "../components/diff/WhyChanged";
import OperationalDiff from "../components/diff/OperationalDiff";

export default function DecisionDiffPage() {
  const { caseId, branchId } = useParams();
  const navigate = useNavigate();
  const [cmp, setCmp] = useState<Comparison | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (branchId) getComparison(branchId).then(setCmp).catch((e) => setError(String(e)));
  }, [branchId]);

  if (error) return <div className="app"><div className="error">{error}</div></div>;
  if (!cmp) return <div className="app"><p>Loading decision diff…</p></div>;

  return (
    <div className="app diff-page">
      <div className="branch-created">✓ Investigation branch created</div>
      <header>
        <span className="kicker">Decision re-evaluation</span>
        <h1>Results of your challenge</h1>
        <p className="branch-sub">
          New branch <strong>{branchLabel(cmp.branch_id, cmp.challenge_description)}</strong>{" "}
          · compared with its parent
        </p>
      </header>

      <WhyChanged cmp={cmp} />

      <h3>Confidence</h3>
      <ConfidenceDiff
        before={cmp.confidence_before}
        after={cmp.confidence_after}
        delta={cmp.confidence_delta}
      />

      <h3>Conclusion</h3>
      <ConclusionDiff original={cmp.original_conclusion} branch={cmp.branch_conclusion} />

      <h3>Evidence changes</h3>
      <EvidenceChangelist
        changes={cmp.verdict_changes}
        newlySupporting={cmp.newly_supporting}
      />

      {cmp.cost_after !== null && (
        <>
          <h3>Operational footprint</h3>
          <OperationalDiff cmp={cmp} />
        </>
      )}

      <div className="diff-actions">
        <span className="preserved">
          ✓ Original investigation untouched — this is a new branch
        </span>
        <div>
          <button onClick={() => navigate(`/case/${caseId}`)}>
            ← Back to original
          </button>
          <button onClick={() => navigate(`/case/${caseId}/branch/${branchId}`)}>
            Open branch workspace →
          </button>
          <button className="primary" onClick={() => navigate(`/case/${caseId}`)}>
            Keep challenging
          </button>
        </div>
      </div>
    </div>
  );
}
