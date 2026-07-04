import type { ProjectedAssessment } from "../types";

// Verdict mode: a procedural status instead of a lone number — the courtroom
// register. No percentage in the headline, so there is no "why exactly 80?" to
// argue; the AI presents facts and their status.
export default function VerdictView({ a }: { a: ProjectedAssessment }) {
  return (
    <div className={`conf-verdict ${a.contested ? "contested" : "clear"}`}>
      <div className="verdict-label">Verdict: {a.verdictLabel}</div>
      <div className="verdict-note">{a.verdictNote}</div>
      <div className="verdict-counts">
        <span className="support">{a.supporting} supporting</span>
        <span className="sep"> · </span>
        <span className="contradict">{a.contradicting} contradicting</span>
      </div>
    </div>
  );
}
