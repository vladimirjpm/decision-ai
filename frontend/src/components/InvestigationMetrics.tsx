import type { Telemetry } from "../types";

// "Investigation Metrics" panel — the fourth explainability pillar (ADR-010):
// what it took to produce the decision, alongside decision / evidence /
// confidence. MVP-0 numbers come from the scripted engine (no tokens, $0); the
// panel is wired so a real LLM/RAG engine lights it up with no UI change.

function fmtDuration(ms: number): string {
  if (ms < 1000) return `${ms} ms`;
  const s = ms / 1000;
  if (s < 60) return `${s.toFixed(s < 10 ? 1 : 0)} s`;
  const m = Math.floor(s / 60);
  return `${m}m ${Math.round(s % 60)}s`;
}

function fmtCost(amount: number, currency: string): string {
  const sym = currency === "USD" ? "$" : "";
  return `${sym}${amount.toFixed(2)}${sym ? "" : ` ${currency}`}`;
}

function Metric({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <div className="metric" title={hint}>
      <span className="metric-value">{value}</span>
      <span className="metric-label">{label}</span>
    </div>
  );
}

export default function InvestigationMetrics({ t }: { t: Telemetry }) {
  return (
    <div className="metrics-card">
      <div className="metrics-head">
        <h4>Investigation Metrics</h4>
        <span className="metrics-sub">What it took to produce this decision</span>
      </div>

      <div className="metrics-grid">
        <Metric label="Duration" value={fmtDuration(t.duration_ms)} />
        <Metric
          label="Est. cost"
          value={fmtCost(t.cost.amount, t.cost.currency)}
          hint={`Estimated · pricing ${t.cost.pricing_table_version}`}
        />
        <Metric
          label="LLM calls"
          value={String(t.llm_calls)}
          hint="Model invocations during this run"
        />
        <Metric
          label="Total tokens"
          value={t.total_tokens.toLocaleString()}
          hint={`${t.input_tokens.toLocaleString()} in / ${t.output_tokens.toLocaleString()} out`}
        />
        <Metric
          label="Evidence used"
          value={`${t.evidence_final} / ${t.evidence_candidates}`}
          hint="Final evidence vs candidates considered"
        />
        <Metric
          label="Retrieval"
          value={`${t.retrieval_calls} · ${t.chunks_retrieved} chunks`}
          hint={`${t.embedding_calls} embedding calls · cache ${t.cache_hits}/${
            t.cache_hits + t.cache_misses
          }`}
        />
      </div>

      <div className="metrics-foot">
        <span>engine {t.engine_version}</span>
        <span>confidence {t.confidence_model_version}</span>
        <span className="metrics-estimate">cost is an estimate</span>
      </div>
    </div>
  );
}
