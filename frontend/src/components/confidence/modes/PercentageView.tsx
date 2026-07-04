import { useState } from "react";
import type { ProjectedAssessment } from "../types";

const sign = (n: number) => `${n >= 0 ? "+" : ""}${n}`;

// Percentage mode: the numeric score, its qualitative band, the evidence-impact
// breakdown, and the formulas behind "Show calculation details".
export default function PercentageView({ a }: { a: ProjectedAssessment }) {
  const [showCalc, setShowCalc] = useState(false);
  return (
    <div className="conf-percentage">
      <div className="conf-headline">
        {a.pct}%<span className="conf-band"> · {a.band}</span>
      </div>

      {a.anchorPct !== null && (
        <p className="anchor">
          Started from uncertainty ({a.anchorPct}%), then adjusted by evidence.
        </p>
      )}

      <div className="impact-title">Evidence impact</div>
      <ul className="breakdown">
        {a.impacts.map((f, i) => (
          <li key={i} className={f.kind}>
            <span className="b-label">
              {f.label}
              <span className="b-impact"> · {f.impactLabel}</span>
            </span>
            <span className="b-delta">{sign(f.deltaPct)}</span>
          </li>
        ))}
      </ul>

      <div className="final">
        <span className="b-label">Final confidence</span>
        <span className="b-delta">
          {a.pct}% · {a.band}
        </span>
      </div>

      <button className="calc-toggle" onClick={() => setShowCalc((v) => !v)}>
        {showCalc ? "Hide calculation details" : "Show calculation details"}
      </button>
      {showCalc && (
        <ul className="calc-details">
          {a.anchorPct !== null && (
            <li>
              <span className="c-label">Started from uncertainty</span>
              <span className="c-detail">{a.anchorDetail || "—"}</span>
              <span className="c-delta">{sign(a.anchorPct)}</span>
            </li>
          )}
          {a.impacts.map((f, i) => (
            <li key={i}>
              <span className="c-label">{f.label}</span>
              <span className="c-detail">{f.detail || "—"}</span>
              <span className="c-delta">{sign(f.deltaPct)}</span>
            </li>
          ))}
          <li className="c-model">
            confidence model {a.modelVersion} · capped below 100%
          </li>
        </ul>
      )}
    </div>
  );
}
