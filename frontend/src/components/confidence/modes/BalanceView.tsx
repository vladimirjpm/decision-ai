import type { ProjectedAssessment } from "../types";

// Balance-of-evidence mode: how lawyers/arbiters think — supporting vs
// contradicting facts, as a balance bar and a ratio.
export default function BalanceView({ a }: { a: ProjectedAssessment }) {
  const total = a.supporting + a.contradicting;
  const filled = total > 0 ? Math.round((a.supporting / total) * 10) : 5;
  const bar = "■".repeat(filled) + "□".repeat(10 - filled);
  return (
    <div className="conf-balance">
      <div className="balance-title">Balance of evidence</div>
      <div className="balance-bar">
        <span className="balance-track">{bar}</span>
        <span className="balance-ratio">
          {a.supporting} / {a.contradicting}
        </span>
      </div>
      <div className="balance-legend">
        <span className="support">{a.supporting} supporting</span>
        <span className="sep"> · </span>
        <span className="contradict">{a.contradicting} contradicting</span>
      </div>
      {a.contested && (
        <p className="balance-note">
          ⚠ {a.verdictNote} — a critical source disputes the conclusion. Open a
          Challenge to examine it.
        </p>
      )}
    </div>
  );
}
