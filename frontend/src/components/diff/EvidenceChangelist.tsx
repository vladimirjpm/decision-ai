import type { VerdictChange } from "../../types";

export default function EvidenceChangelist({
  changes,
  newlySupporting,
}: {
  changes: VerdictChange[];
  newlySupporting: string[];
}) {
  if (changes.length === 0 && newlySupporting.length === 0) {
    return <p className="note">No evidence changed.</p>;
  }
  return (
    <ul className="changelist">
      {changes.map((c) => (
        <li key={c.source_id} className="changeline">
          <span className="op">~</span>
          <strong>{c.title}</strong>
          <span className="from">{c.old_verdict}</span>
          <span className="to-arrow">→</span>
          <span className="to">{c.new_verdict}</span>
        </li>
      ))}
      {newlySupporting.length > 0 && (
        <li className="changeline">
          <span className="op add">+</span>
          now supporting the conclusion: {newlySupporting.join(", ")}
        </li>
      )}
    </ul>
  );
}
