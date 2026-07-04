import { useEffect, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { challenge, getDocuments, getInvestigation, getTree } from "../api";
import type { ConfidenceContribution, Evidence, Investigation, TreeNode } from "../types";
import InvestigationTree from "../components/InvestigationTree";
import InvestigationMetrics from "../components/InvestigationMetrics";
import ConfidenceView from "../components/confidence/ConfidenceView";
import { projectAssessment } from "../components/confidence/projectAssessment";

function pct(n: number) {
  return `${Math.round(n * 100)}%`;
}

const ROLE_LABEL: Record<Evidence["role"], string> = {
  "": "Role not recorded for this run",
  direct_support: "direct_support",
  comparison_baseline: "comparison_baseline",
  counter_evidence: "counter_evidence",
  context: "context",
};

const KIND_LABEL: Record<string, string> = {
  base: "base",
  support: "supporting",
  contradict: "counter-evidence",
  weak: "weak signal",
  cap: "capped",
};

// Board section is a pure projection of role + verdict — no recomputation,
// no inference beyond what the engine and confidence model already recorded
// (ADR-023 Phase 1).
type Section = "supports" | "comparison" | "challenges" | "excluded";

function sectionFor(ev: Evidence): Section {
  if (ev.verdict === "rejected") return "excluded";
  if (ev.role === "comparison_baseline") return "comparison";
  if (ev.verdict === "contradicts") return "challenges";
  return "supports";
}

// Deterministic join against conclusion.breakdown by source_id — the same
// versioned function that produced the confidence, never LLM-generated text.
function scoringTreatment(
  ev: Evidence,
  breakdown: ConfidenceContribution[]
): string {
  const c = breakdown.find((b) => b.source_id === ev.source_id);
  if (!c) return "—";
  const label = KIND_LABEL[c.kind] ?? c.kind;
  const sign = c.delta >= 0 ? "+" : "−";
  return `${label}, ${sign}${Math.abs(c.delta).toFixed(2)}`;
}

function EvidenceCard({
  ev,
  docTitle,
  onChallenge,
  pending,
  breakdown,
}: {
  ev: Evidence;
  docTitle?: string;
  onChallenge: (id: string, type: "include_rejected" | "exclude") => void;
  pending: string | null;
  breakdown: ConfidenceContribution[];
}) {
  const isRejected = ev.verdict === "rejected";
  const isInPlay = ev.verdict === "accepted" || ev.verdict === "contradicts";
  const [showWhy, setShowWhy] = useState(false);
  const isPending = pending === ev.source_id;
  // Human title if we can resolve document_id → title; fall back to the raw
  // title the engine produced (slug + page).
  const heading = docTitle ?? ev.title;
  const provenance = ev.document_id
    ? `${ev.document_id}${ev.page != null ? ` · p.${ev.page}` : ""}`
    : null;
  return (
    <li className={`evidence ${ev.verdict} ${isRejected ? "disputed" : ""}`}>
      <div className="evidence-head">
        <span className={`verdict ${ev.verdict}`}>{ev.verdict}</span>
        {ev.hypothesis_id && (
          <span className="hyp-badge" title="Hypothesis this evidence addresses">
            {ev.hypothesis_id}
          </span>
        )}
        <strong>{heading}</strong>
        <button className="relevance" onClick={() => setShowWhy((v) => !v)}>
          rel {pct(ev.relevance)} <span className="why">why?</span>
        </button>
      </div>
      {provenance && <div className="evidence-provenance">{provenance}</div>}
      {showWhy && ev.relevance_rationale && (
        <div className="rationale">
          <strong>Why {pct(ev.relevance)}:</strong> {ev.relevance_rationale}
        </div>
      )}
      <p className="excerpt">{ev.excerpt}</p>
      <p className="reason">
        {isRejected ? "Why the AI set it aside: " : ""}
        {ev.reason}
      </p>
      <p className="epistemic-role">
        <strong>Epistemic role:</strong> {ROLE_LABEL[ev.role]}
      </p>
      <p className="scoring-treatment">
        <strong>Current scoring treatment:</strong> {scoringTreatment(ev, breakdown)}
      </p>
      {isRejected && (
        <button
          className="challenge-btn"
          disabled={pending !== null}
          onClick={() => onChallenge(ev.source_id, "include_rejected")}
        >
          {isPending ? "Creating branch…" : "⚖ Challenge — include it and re-run"}
        </button>
      )}
      {isInPlay && (
        <>
          <button
            className="challenge-btn exclude"
            disabled={pending !== null}
            onClick={() => onChallenge(ev.source_id, "exclude")}
          >
            {isPending ? "Creating branch…" : "⊘ Test conclusion without this evidence"}
          </button>
          <p className="challenge-note">
            Temporarily removes this source to measure sensitivity. It does not
            mark the source as unreliable.
          </p>
        </>
      )}
    </li>
  );
}

export default function WorkspacePage() {
  const { caseId, branchId } = useParams();
  const navigate = useNavigate();
  const [inv, setInv] = useState<Investigation | null>(null);
  const [treeNodes, setTreeNodes] = useState<TreeNode[]>([]);
  const [docTitles, setDocTitles] = useState<Record<string, string>>({});
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // The investigation to display: branch if navigating to a branch, else root.
  const invId = branchId ?? caseId;

  useEffect(() => {
    if (invId) getInvestigation(invId).then(setInv).catch((e) => setError(String(e)));
  }, [invId]);

  useEffect(() => {
    if (caseId) getTree(caseId).then(setTreeNodes).catch(() => {});
  }, [caseId]);

  // Map document_id → human title so evidence shows the paper name, not the
  // engine's slug. Best-effort: falls back to the raw title if this fails.
  useEffect(() => {
    getDocuments()
      .then((docs) =>
        setDocTitles(Object.fromEntries(docs.map((d) => [d.document_id, d.title])))
      )
      .catch(() => {});
  }, []);

  async function onChallenge(evidenceId: string, type: "include_rejected" | "exclude") {
    if (!invId || !caseId) return;
    setPending(evidenceId);
    setError(null);
    try {
      const branch = await challenge(invId, evidenceId, type);
      if (caseId) getTree(caseId).then(setTreeNodes).catch(() => {});
      navigate(`/case/${caseId}/diff/${branch.id}`);
    } catch (e) {
      setError(String(e));
      setPending(null);
    }
  }

  if (error) return <div className="app"><div className="error">{error}</div></div>;
  if (!inv) return <div className="app"><p>Loading investigation…</p></div>;

  const inPlay = inv.evidence.filter((e) => e.verdict !== "rejected");
  const setAside = inv.evidence.filter((e) => e.verdict === "rejected");
  const breakdown = inv.conclusion?.breakdown ?? [];
  const supports = inv.evidence.filter((e) => sectionFor(e) === "supports");
  const comparisonContext = inv.evidence.filter((e) => sectionFor(e) === "comparison");
  const challenges = inv.evidence.filter((e) => sectionFor(e) === "challenges");
  const excluded = inv.evidence.filter((e) => sectionFor(e) === "excluded");

  return (
    <div className="app wide">
      <div className="brand">DecisionAI</div>

      <div className="case-header">
        <span className="kicker">Case</span>
        <h1 className="case-title">{inv.question.text}</h1>
      </div>

      <div className="workspace">
        <InvestigationTree
          nodes={treeNodes}
          caseId={caseId!}
          currentId={inv.id}
        />

        <div className="workspace-main">
          {inv.parent_id && inv.challenge_description && (
            <div className="branch-banner">
              <span className="branch-banner-label">Branch</span>
              {inv.challenge_description}
            </div>
          )}

          <div className="verdict-card">
            <span className="kicker">Working position</span>
            <p className="verdict-text">{inv.conclusion?.text}</p>
            {inv.conclusion && (
              <ConfidenceView assessment={projectAssessment(inv)} />
            )}
          </div>

          {inv.telemetry && <InvestigationMetrics t={inv.telemetry} />}

          {inv.hypotheses.length > 0 && (
            <div className="hypotheses-card">
              <h3>Hypotheses under test</h3>
              <ul className="hypotheses-list">
                {inv.hypotheses.map((h) => (
                  <li key={h.id}>
                    <span className="hyp-badge">{h.id}</span>
                    <span className="hyp-statement">{h.statement}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="evidence-board">
            <div className="evidence-board-header">
              <h3>Evidence Board</h3>
              <span className="evidence-counts">
                {inPlay.length} in play · {setAside.length} set aside
              </span>
            </div>

            {supports.length > 0 && (
              <section className="evidence-section">
                <h4 className="evidence-section-title">
                  Supports
                  <span className="evidence-section-hint"> — accepted evidence directly asserting the conclusion</span>
                </h4>
                <ul className="evidence-list">
                  {supports.map((ev) => (
                    <EvidenceCard key={ev.source_id} ev={ev} docTitle={docTitles[ev.document_id]} onChallenge={onChallenge} pending={pending} breakdown={breakdown} />
                  ))}
                </ul>
              </section>
            )}

            {comparisonContext.length > 0 && (
              <section className="evidence-section">
                <h4 className="evidence-section-title">
                  Comparison context
                  <span className="evidence-section-hint"> — the baseline half of a comparison; its verdict and scoring treatment may still show a negative delta (see below)</span>
                </h4>
                <ul className="evidence-list">
                  {comparisonContext.map((ev) => (
                    <EvidenceCard key={ev.source_id} ev={ev} docTitle={docTitles[ev.document_id]} onChallenge={onChallenge} pending={pending} breakdown={breakdown} />
                  ))}
                </ul>
              </section>
            )}

            {challenges.length > 0 && (
              <section className="evidence-section">
                <h4 className="evidence-section-title">
                  Challenges
                  <span className="evidence-section-hint"> — evidence that disagrees with the conclusion; still counted, pulls confidence down</span>
                </h4>
                <ul className="evidence-list">
                  {challenges.map((ev) => (
                    <EvidenceCard key={ev.source_id} ev={ev} docTitle={docTitles[ev.document_id]} onChallenge={onChallenge} pending={pending} breakdown={breakdown} />
                  ))}
                </ul>
              </section>
            )}

            {excluded.length > 0 && (
              <section className="evidence-section">
                <h4 className="evidence-section-title">
                  Excluded
                  <span className="evidence-section-hint"> — set aside as unreliable or off-topic; not counted. Disagree? Include it and re-run.</span>
                </h4>
                <ul className="evidence-list">
                  {excluded.map((ev) => (
                    <EvidenceCard key={ev.source_id} ev={ev} docTitle={docTitles[ev.document_id]} onChallenge={onChallenge} pending={pending} breakdown={breakdown} />
                  ))}
                </ul>
              </section>
            )}
          </div>

          <p className="note">
            <Link to="/">← Start a new case</Link>
          </p>
        </div>
      </div>
    </div>
  );
}
