/**
 * Confidence presentation is a PROJECTION, never a recomputation.
 *
 * Architectural rule (ADR-013):
 *
 *   "Frontend may derive presentation summaries from the investigation
 *    response, but it must not independently recompute the decision or
 *    confidence model."
 *
 * This module only READS what the backend already produced
 * (conclusion.confidence, conclusion.breakdown, evidence verdicts) and FORMATS
 * it for display — bands, plain-language labels, counts, a verdict status. It
 * never re-runs the weighting math or invents a different number. One decision
 * logic, many ways to see it. Every presentation mode consumes the result of
 * this function and nothing else.
 */

import type { Investigation } from "../../types";
import type { ImpactRow, ProjectedAssessment } from "./types";

// Qualitative band for a given confidence — presentation only, never a re-score.
function band(c: number): string {
  if (c >= 0.9) return "Very high";
  if (c >= 0.75) return "High";
  if (c >= 0.55) return "Moderate";
  if (c >= 0.4) return "Low";
  return "Very low";
}

// Plain-language label for one evidence row, from its kind and magnitude.
function impactLabel(kind: string, delta: number): string {
  if (kind === "weak") return "Weak source · dilution";
  if (kind === "cap") return "Single independent source · capped";
  const mag = Math.abs(delta);
  const strength = mag >= 0.2 ? "Strong" : mag >= 0.1 ? "Medium" : "Slight";
  return `${strength} ${kind === "contradict" ? "contradiction" : "support"}`;
}

// Verdict status text — a labelling of the given confidence + contest state,
// not a separate judgement.
function verdict(
  c: number,
  contested: boolean,
  contradicting: number
): { label: string; note: string } {
  const note = contested
    ? `contested by ${contradicting} source${contradicting === 1 ? "" : "s"}`
    : "no contradicting sources in play";
  let label: string;
  if (contested) {
    label = c >= 0.55 ? "Conditional Support" : "High Material Conflict";
  } else if (c >= 0.9) label = "Strong Support";
  else if (c >= 0.75) label = "Support";
  else if (c >= 0.55) label = "Qualified Support";
  else if (c >= 0.4) label = "Weak / Inconclusive";
  else label = "Not Supported";
  return { label, note };
}

export function projectAssessment(inv: Investigation): ProjectedAssessment {
  const c = inv.conclusion!; // caller guards on inv.conclusion
  const anchor = c.breakdown.find((f) => f.kind === "base");

  const impacts: ImpactRow[] = c.breakdown
    .filter((f) => f.kind !== "base")
    .map((f) => ({
      sourceId: f.source_id,
      label: f.label,
      kind: f.kind as ImpactRow["kind"],
      delta: f.delta,
      deltaPct: Math.round(f.delta * 100),
      impactLabel: impactLabel(f.kind, f.delta),
      detail: f.detail ?? "",
    }));

  const supporting = inv.evidence.filter((e) => e.verdict === "accepted").length;
  const contradicting = inv.evidence.filter((e) => e.verdict === "contradicts").length;
  const contested = contradicting > 0;
  const v = verdict(c.confidence, contested, contradicting);

  return {
    confidence: c.confidence,
    pct: Math.round(c.confidence * 100),
    band: band(c.confidence),
    anchorPct: anchor ? Math.round(anchor.delta * 100) : null,
    anchorDetail: anchor?.detail ?? "",
    impacts,
    supporting,
    contradicting,
    contested,
    verdictLabel: v.label,
    verdictNote: v.note,
    modelVersion: c.confidence_model_version,
  };
}
