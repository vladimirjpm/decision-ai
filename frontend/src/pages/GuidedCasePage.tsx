// Guided (first-time) walkthrough of an investigation: Evidence → Verdict → Challenge.
// One screen per step with plain-language help. The classic WorkspacePage remains
// available as the "expert workspace" — this page never replaces it, only guides.
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { challenge, getDocuments, getInvestigation } from "../api";
import type { Evidence, Investigation } from "../types";
import ConfidenceView from "../components/confidence/ConfidenceView";
import { projectAssessment } from "../components/confidence/projectAssessment";
import Stepper from "../components/Stepper";

function pct(n: number) {
  return `${Math.round(n * 100)}%`;
}

function GuideCard({
  ev,
  docTitle,
  action,
}: {
  ev: Evidence;
  docTitle?: string;
  action?: React.ReactNode;
}) {
  const [showWhy, setShowWhy] = useState(false);
  return (
    <li className={`evidence ${ev.verdict}`}>
      <div className="evidence-head">
        <span className={`verdict ${ev.verdict}`}>{ev.verdict}</span>
        <strong>{docTitle ?? ev.title}</strong>
        <button className="relevance" onClick={() => setShowWhy((v) => !v)}>
          rel {pct(ev.relevance)} <span className="why">why?</span>
        </button>
      </div>
      {showWhy && ev.relevance_rationale && (
        <div className="rationale">
          <strong>Why {pct(ev.relevance)}:</strong> {ev.relevance_rationale}
        </div>
      )}
      <p className="excerpt">{ev.excerpt}</p>
      <p className="reason">{ev.reason}</p>
      {action}
    </li>
  );
}

export default function GuidedCasePage() {
  const { caseId } = useParams();
  const navigate = useNavigate();
  const [inv, setInv] = useState<Investigation | null>(null);
  const [docTitles, setDocTitles] = useState<Record<string, string>>({});
  const [step, setStep] = useState<2 | 3 | 4>(2);
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (caseId)
      getInvestigation(caseId).then(setInv).catch((e) => setError(String(e)));
  }, [caseId]);

  useEffect(() => {
    getDocuments()
      .then((docs) =>
        setDocTitles(Object.fromEntries(docs.map((d) => [d.document_id, d.title])))
      )
      .catch(() => {});
  }, []);

  async function onChallenge(
    evidenceId: string,
    type: "include_rejected" | "exclude"
  ) {
    if (!caseId) return;
    setPending(evidenceId);
    setError(null);
    try {
      const branch = await challenge(caseId, evidenceId, type);
      navigate(`/case/${caseId}/diff/${branch.id}`);
    } catch (e) {
      setError(String(e));
      setPending(null);
    }
  }

  if (error) return <div className="app"><div className="error">{error}</div></div>;
  if (!inv) return <div className="app"><p>Loading investigation…</p></div>;

  const accepted = inv.evidence.filter((e) => e.verdict === "accepted");
  const contradicts = inv.evidence.filter((e) => e.verdict === "contradicts");
  const rejected = inv.evidence.filter((e) => e.verdict === "rejected");
  // Older (scripted-era) investigations have no document_id on evidence —
  // fall back to counting distinct sources so the copy never says "0 documents".
  const distinctDocs = new Set(
    inv.evidence.map((e) => e.document_id).filter(Boolean)
  ).size;
  const docCount =
    distinctDocs || new Set(inv.evidence.map((e) => e.source_id)).size;
  const docWord = distinctDocs ? "document" : "source";
  const confidence = inv.conclusion ? pct(inv.conclusion.confidence) : "—";

  return (
    <div className="app">
      <div className="brand">DecisionAI</div>
      <Stepper current={step} />

      <div className="case-header">
        <span className="kicker">Your question</span>
        <h1 className="case-title">{inv.question.text}</h1>
      </div>

      {step === 2 && (
        <section className="guide-step">
          <div className="guide-help">
            <strong>Step 2 · Evidence.</strong> The AI searched {docCount}{" "}
            {docWord}
            {docCount === 1 ? "" : "s"} and judged every excerpt it found. Each card
            below shows the verdict — <em>accepted</em> (supports the conclusion),{" "}
            <em>contradicts</em> (works against it), or <em>rejected</em> (set aside,
            with the reason). Nothing is hidden: click <em>why?</em> on any card to
            see how relevance was judged.
          </div>

          {accepted.length + contradicts.length > 0 && (
            <>
              <h4 className="evidence-section-title">
                Used in the decision ({accepted.length + contradicts.length})
              </h4>
              <ul className="evidence-list">
                {[...accepted, ...contradicts].map((ev) => (
                  <GuideCard
                    key={ev.source_id}
                    ev={ev}
                    docTitle={docTitles[ev.document_id]}
                  />
                ))}
              </ul>
            </>
          )}

          {rejected.length > 0 && (
            <>
              <h4 className="evidence-section-title">
                Set aside ({rejected.length}) — you'll be able to contest these in
                step 4
              </h4>
              <ul className="evidence-list">
                {rejected.map((ev) => (
                  <GuideCard
                    key={ev.source_id}
                    ev={ev}
                    docTitle={docTitles[ev.document_id]}
                  />
                ))}
              </ul>
            </>
          )}

          <div className="guide-actions">
            <button className="primary" onClick={() => setStep(3)}>
              Next: see the verdict →
            </button>
          </div>
        </section>
      )}

      {step === 3 && (
        <section className="guide-step">
          <div className="guide-help">
            <strong>Step 3 · Verdict.</strong> From that evidence the AI formed a
            working position. The confidence number is <em>not</em> the model's
            feeling — it is computed by a deterministic, versioned formula from the
            evidence you just saw: {accepted.length} supporting,{" "}
            {contradicts.length} contradicting, across {docCount} {docWord}
            {docCount === 1 ? "" : "s"}. Same evidence in, same number out — always.
          </div>

          <div className="verdict-card">
            <span className="kicker">Working position</span>
            <p className="verdict-text">{inv.conclusion?.text}</p>
            {inv.conclusion && (
              <ConfidenceView assessment={projectAssessment(inv)} />
            )}
          </div>

          <div className="guide-summary">
            In one line: <strong>{docCount}</strong> {docWord}
            {docCount === 1 ? "" : "s"} read · <strong>{accepted.length}</strong>{" "}
            excerpts support · <strong>{contradicts.length}</strong> contradict ·{" "}
            <strong>{rejected.length}</strong> set aside → confidence{" "}
            <strong>{confidence}</strong>.
          </div>

          <div className="guide-actions">
            <button onClick={() => setStep(2)}>← Back to evidence</button>
            <button className="primary" onClick={() => setStep(4)}>
              Next: challenge it →
            </button>
          </div>
        </section>
      )}

      {step === 4 && (
        <section className="guide-step">
          <div className="guide-help">
            <strong>Step 4 · Challenge.</strong> Disagree with a call the AI made?
            Pick an excerpt and the AI will re-run the whole investigation with your
            objection applied — in a <em>new branch</em>. The original is never
            overwritten, and you'll see a side-by-side diff of exactly what changed
            and why.
          </div>

          {rejected.length > 0 && (
            <>
              <h4 className="evidence-section-title">
                Set aside — think one of these matters? Put it back in play:
              </h4>
              <ul className="evidence-list">
                {rejected.map((ev) => (
                  <GuideCard
                    key={ev.source_id}
                    ev={ev}
                    docTitle={docTitles[ev.document_id]}
                    action={
                      <button
                        className="challenge-btn"
                        disabled={pending !== null}
                        onClick={() => onChallenge(ev.source_id, "include_rejected")}
                      >
                        {pending === ev.source_id
                          ? "Re-running investigation…"
                          : "⚖ Include it and re-run"}
                      </button>
                    }
                  />
                ))}
              </ul>
            </>
          )}

          {accepted.length + contradicts.length > 0 && (
            <>
              <h4 className="evidence-section-title">
                In play — think the AI shouldn't rely on one of these? Remove it:
              </h4>
              <ul className="evidence-list">
                {[...accepted, ...contradicts].map((ev) => (
                  <GuideCard
                    key={ev.source_id}
                    ev={ev}
                    docTitle={docTitles[ev.document_id]}
                    action={
                      <>
                        <button
                          className="challenge-btn exclude"
                          disabled={pending !== null}
                          onClick={() => onChallenge(ev.source_id, "exclude")}
                        >
                          {pending === ev.source_id
                            ? "Re-running investigation…"
                            : "⊘ Test conclusion without this evidence"}
                        </button>
                        <p className="challenge-note">
                          Temporarily removes this source to measure sensitivity.
                          It does not mark the source as unreliable.
                        </p>
                      </>
                    }
                  />
                ))}
              </ul>
            </>
          )}

          <div className="guide-actions">
            <button onClick={() => setStep(3)}>← Back to verdict</button>
          </div>
        </section>
      )}

      <p className="note guide-footer">
        Prefer everything on one screen?{" "}
        <Link to={`/case/${caseId}`}>Open the expert workspace →</Link>
        {" · "}
        <Link to="/">Start a new case</Link>
      </p>
    </div>
  );
}
