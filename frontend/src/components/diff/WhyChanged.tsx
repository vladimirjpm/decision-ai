import type { Comparison } from "../../types";

/**
 * Outcome-aware summary. Three equally valid outcomes of a re-evaluation:
 *  - the decision changed;
 *  - the decision held but confidence shifted;
 *  - nothing moved → the decision is robust to this challenge.
 * This makes the screen engine-agnostic: a real LLM/RAG engine can produce any
 * of the three, and the wording still fits.
 */
export default function WhyChanged({ cmp }: { cmp: Comparison }) {
  const points = Math.round(cmp.confidence_delta * 100);
  const conclusionChanged = cmp.original_conclusion !== cmp.branch_conclusion;
  const confidenceChanged = points !== 0;
  const nChanged = cmp.verdict_changes.length;

  let outcome: "changed" | "confidence" | "robust";
  let headline: string;
  if (conclusionChanged) {
    outcome = "changed";
    headline = "The decision changed";
  } else if (confidenceChanged) {
    outcome = "confidence";
    headline = "Same decision — confidence shifted";
  } else {
    outcome = "robust";
    headline = "The decision held — robust to this challenge";
  }

  const confPhrase =
    points < 0
      ? `confidence fell ${points} points`
      : points > 0
      ? `confidence rose +${points} points`
      : "confidence did not move";
  const evidencePhrase =
    nChanged > 0
      ? `${nChanged} piece${nChanged > 1 ? "s" : ""} of evidence changed verdict`
      : "no evidence changed verdict";

  return (
    <div className="why-changed">
      <h4>Outcome of your challenge</h4>
      <p className={`outcome-headline ${outcome}`}>{headline}</p>
      <p>
        You challenged the investigation — <em>{cmp.challenge_description}</em>.{" "}
        {evidencePhrase}, and {confPhrase} (
        {Math.round(cmp.confidence_before * 100)}% →{" "}
        {Math.round(cmp.confidence_after * 100)}%).
      </p>
    </div>
  );
}
