export interface AppConfig {
  reasoning_engine: string;
  live: boolean;
  llm_model: string;
  confidence_model_version: string;
  retriever: string;
}

export interface EvalRunSummary {
  case_id: string;
  mode: string;
  paid: boolean;
  run_count: number;
  model: string;
  recorded_at: string;
  retriever: string;
}

export interface EvalRunDetail {
  label: string;
  question: string;
  verdict: string;
  conf_v2: number;
  conf_v3: number;
  in_play: number;
  distinct_docs: string[];
}

export interface EvalCaseReport {
  case_id: string;
  mode: string;
  paid: boolean;
  model: string;
  recorded_at: string;
  retriever: string;
  note: string;
  runs: EvalRunDetail[];
  v2_high_band: number;
  v3_high_band: number;
  v2_spread: number;
  v3_spread: number;
  distinct_verdicts: number;
  doc_set_stable: boolean;
  evidence_core: number;
  evidence_churned: number;
}

// ---- Regression Lab (ADR-019-022 milestone showcase, read-only) ----

export interface RegressionSplitStats {
  split: string;
  total: number;
  passed: number;
  failed: number;
  version: number | null; // gold_version (dev) / holdout_version (holdout)
  recorded_at: string;
}

export interface RegressionCaseSummary {
  case_id: string;
  category: string;
  status: string;
  confidence: number;
  band: string;
  accepted_count: number;
  verdict: string;
}

export interface RegressionLabSummary {
  tag: string;
  model: string;
  retriever: string;
  confidence_model: string;
  recorded_at: string;
  dev: RegressionSplitStats;
  holdout: RegressionSplitStats;
  cases: RegressionCaseSummary[];
}

export interface RegressionEvidence {
  source_id: string;
  title: string;
  excerpt: string;
  verdict: string;
  reason: string;
  relevance: number;
  source_authority: string;
  document_id: string;
  page: number | null;
}

export interface RegressionCaseDetail {
  case_id: string;
  category: string;
  status: string;
  confidence: number;
  band: string;
  accepted_count: number;
  question: string;
  verdict: string;
  evidence: RegressionEvidence[];
  checks_available: boolean;
}

export interface Evidence {
  source_id: string;
  title: string;
  excerpt: string;
  verdict: "accepted" | "rejected" | "contradicts";
  reason: string;
  relevance: number;
  relevance_rationale: string;
  is_accepted: boolean;
  // PDF-backed provenance (ADR-017). Empty/null for scripted evidence and for
  // investigations created before migration 0006.
  document_id: string;
  page: number | null;
  chunk_id: string;
  hypothesis_id: string | null;
  // Epistemic-role taxonomy (ADR-023 Phase 1), engine-labeled, descriptive
  // only. "" = not recorded (pre-ADR-023 investigation) — show that honestly.
  role: "" | "direct_support" | "comparison_baseline" | "counter_evidence" | "context";
  comparison_group: string;
  comparison_direction: "" | "increased" | "decreased" | "unchanged";
}

export interface DocumentSummary {
  document_id: string;
  title: string;
  chunk_count: number;
}

export interface ConfidenceContribution {
  label: string;
  source_id: string | null;
  delta: number;
  kind: "base" | "support" | "contradict" | "weak" | "cap";
  // Derivation shown under "Show calculation details" (v2; "" on older records).
  detail?: string;
}

export interface Conclusion {
  text: string;
  supporting_evidence_ids: string[];
  confidence: number;
  confidence_model_version: string;
  breakdown: ConfidenceContribution[];
}

export interface Cost {
  amount: number;
  currency: string;
  pricing_table_version: string;
  is_estimated: boolean;
}

// Operational explainability (ADR-010). Present only on the response that
// produced the run; not persisted in MVP-0.
export interface Telemetry {
  duration_ms: number;
  engine_version: string;
  confidence_model_version: string;
  evidence_candidates: number;
  evidence_final: number;
  llm_calls: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  embedding_calls: number;
  retrieval_calls: number;
  chunks_retrieved: number;
  cache_hits: number;
  cache_misses: number;
  cost: Cost;
  execution_fingerprint: Record<string, string>;
}

export interface Investigation {
  id: string;
  parent_id: string | null;
  status: string;
  challenge_description: string | null;
  created_at: string;
  question: { text: string; assumptions: string[]; constraints: string[] };
  hypotheses: { id: string; statement: string }[];
  evidence: Evidence[];
  conclusion: Conclusion | null;
  telemetry?: Telemetry | null;
}

export interface VerdictChange {
  source_id: string;
  title: string;
  old_verdict: string;
  new_verdict: string;
}

// ---- Decision Normalization (ADR-014) ----

export interface NormConstraint {
  kind: string;
  text: string;
  provenance: "user_stated" | "ai_suggested" | "template" | "user_added";
}

export interface NormAlternative {
  id: string;
  label: string;
  provenance: "user_stated" | "ai_suggested" | "template" | "user_added";
}

export interface NormCriterion {
  id: string;
  label: string;
  provenance: "user_stated" | "ai_suggested" | "template" | "user_added";
}

export interface DecisionSpec {
  decision: string;
  decision_type: string;
  business_goal: string;
  time_horizon: string;
  constraints: NormConstraint[];
  alternatives: NormAlternative[];
  criteria: NormCriterion[];
  canonical_key: string;
  additional_context: string;
  normalizer_version: string;
}

export interface TreeNode {
  id: string;
  parentId: string | null;
  conclusionLabel: string;
  confidence: number | null;
  confidenceDelta: number | null;
  challengeDescription: string | null;
  createdAt: string;
}

export interface Comparison {
  original_id: string;
  branch_id: string;
  challenge_description: string | null;
  original_conclusion: string;
  branch_conclusion: string;
  confidence_before: number;
  confidence_after: number;
  confidence_delta: number;
  newly_supporting: string[];
  verdict_changes: VerdictChange[];
  // Operational footprint deltas (ADR-010 #10); null until telemetry exists.
  duration_before_ms: number | null;
  duration_after_ms: number | null;
  cost_before: number | null;
  cost_after: number | null;
  cost_delta: number | null;
  cost_currency: string | null;
  pricing_table_version: string | null;
}
