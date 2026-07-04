import type { ComponentType } from "react";

// The selectable presentation modes for a decision's confidence. Adding a mode
// is one new file in modes/ plus one line in config.ts — nothing else changes.
export type ConfidenceMode = "percentage" | "balance" | "verdict";

// One evidence line, already formatted for display. delta/deltaPct/detail are
// passed through from the backend response; impactLabel is a presentation label.
export interface ImpactRow {
  sourceId: string | null;
  label: string;
  kind: "support" | "contradict" | "weak" | "cap";
  delta: number;
  deltaPct: number;
  impactLabel: string;
  detail: string;
}

// The single display contract every mode consumes. It is a PROJECTION of the
// investigation response — never a recomputation (see projectAssessment.ts).
export interface ProjectedAssessment {
  confidence: number; // raw value from the response
  pct: number;
  band: string;
  anchorPct: number | null;
  anchorDetail: string;
  impacts: ImpactRow[];
  supporting: number;
  contradicting: number;
  contested: boolean;
  verdictLabel: string;
  verdictNote: string;
  modelVersion: string;
}

export interface ConfidenceModeDef {
  label: string;
  component: ComponentType<{ a: ProjectedAssessment }>;
}
