// Reproducibility Report (ADR-016, lightweight read-only slice of the deferred
// Regression Lab). Renders the recorded paraphrase-variance runs for one eval
// case: per-paraphrase v2->v3 confidence and the divergence summary. All data
// comes from GET /api/eval-runs/{case_id}, which recomputes confidence from
// saved evidence — no LLM calls, no cost.
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getEvalCase } from "../api";
import type { EvalCaseReport, EvalRunDetail } from "../types";

const CONF_MIN = 0.5;
const CONF_MAX = 1.0;
const THRESHOLD = 0.7;
const pct = (v: number) => ((v - CONF_MIN) / (CONF_MAX - CONF_MIN)) * 100;

function band(v: number): "high" | "capped" {
  return v >= THRESHOLD ? "high" : "capped";
}

function RunRow({ run }: { run: EvalRunDetail }) {
  const kept = band(run.conf_v3) === "high";
  const v3col = kept ? "var(--green)" : "var(--amber)";
  const lo = Math.min(run.conf_v2, run.conf_v3);
  const hi = Math.max(run.conf_v2, run.conf_v3);
  return (
    <div className="repro-run">
      <div className="repro-run-head">
        <span className="repro-run-label">{run.label}</span>
        <span className="repro-run-q">{run.question}</span>
        <span className="repro-run-nums">
          {run.conf_v2.toFixed(2)} → <span style={{ color: v3col }}>{run.conf_v3.toFixed(2)}</span>
        </span>
      </div>
      <div className="repro-track">
        <div className="repro-baseline" />
        <div className="repro-threshold" style={{ left: `${pct(THRESHOLD)}%` }} title="0.70 threshold" />
        <div
          className="repro-connector"
          style={{ left: `${pct(lo)}%`, width: `${pct(hi) - pct(lo)}%`, background: v3col }}
        />
        <div className="repro-dot repro-dot-v2" style={{ left: `${pct(run.conf_v2)}%` }} title={`v2 ${run.conf_v2.toFixed(2)}`} />
        <div className="repro-dot" style={{ left: `${pct(run.conf_v3)}%`, background: v3col }} title={`v3 ${run.conf_v3.toFixed(2)}`} />
      </div>
      <div className="repro-run-meta">
        <span>
          {run.in_play} evidence · {run.distinct_docs.length}{" "}
          {run.distinct_docs.length === 1 ? "document" : "documents"}
          {run.distinct_docs.length > 0 && `: ${run.distinct_docs.join(", ")}`}
        </span>
      </div>
      <div className="repro-verdict">{run.verdict}</div>
    </div>
  );
}

export default function ReproducibilityPage() {
  const { caseId } = useParams();
  const navigate = useNavigate();
  const [report, setReport] = useState<EvalCaseReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (caseId) getEvalCase(caseId).then(setReport).catch((e) => setError(String(e)));
  }, [caseId]);

  if (error) return <div className="app"><div className="error">{error}</div></div>;
  if (!report) return <div className="app"><p>Loading reproducibility report…</p></div>;

  const n = report.runs.length;
  const date = report.recorded_at ? report.recorded_at.slice(0, 10) : "";
  // The real divergence signal is confidence collapse + evidence churn, not text
  // distinctness: an LLM rewords every answer, so distinct-verdict-text is ~always
  // n/n and says nothing about whether the *stance* flipped. Flag genuine trouble
  // only when v3 also loses most of its high-confidence runs.
  const confidenceCollapsed =
    report.v2_high_band > 0 && report.v3_high_band <= report.v2_high_band / 2;

  return (
    <div className="app">
      <button className="link-button" onClick={() => navigate("/")}>← Back</button>

      <header className="repro-header">
        <span className="kicker">Reproducibility report</span>
        <h1>{report.case_id}</h1>
        <p className="repro-sub">
          {n} recorded runs of the same decision, reworded.{" "}
          <span className={report.paid ? "repro-tag repro-paid" : "repro-tag repro-free"}>
            {report.paid ? "paid baseline" : "free replay"}
          </span>{" "}
          · {report.model || "model n/a"}{date && ` · ${date}`}
        </p>
        <p className="repro-note">
          Confidence is recomputed under both models from the same saved evidence,
          so v2 → v3 isolates the model change. This measures consistency across
          rewordings, not correctness.
        </p>
      </header>

      <div className="repro-metrics">
        <div className="repro-metric">
          <span className="repro-metric-label">High-confidence runs</span>
          <span className="repro-metric-val">
            {report.v2_high_band}/{n} → <span className={report.v3_high_band < report.v2_high_band ? "repro-down" : ""}>{report.v3_high_band}/{n}</span>
          </span>
          <span className="repro-metric-sub">v2 → v3 (≥ 0.70)</span>
        </div>
        <div className="repro-metric">
          <span className="repro-metric-label">Confidence spread</span>
          <span className="repro-metric-val">{report.v2_spread.toFixed(2)} → {report.v3_spread.toFixed(2)}</span>
          <span className="repro-metric-sub">max − min across runs</span>
        </div>
        <div className="repro-metric">
          <span className="repro-metric-label">Verdict phrasings</span>
          <span className="repro-metric-val">{report.distinct_verdicts}/{n}</span>
          <span className="repro-metric-sub">distinct wordings — text, not stance</span>
        </div>
        <div className="repro-metric">
          <span className="repro-metric-label">Evidence stability</span>
          <span className="repro-metric-val">{report.evidence_core} / {report.evidence_core + report.evidence_churned}</span>
          <span className="repro-metric-sub">chunks in every run / total</span>
        </div>
      </div>

      {confidenceCollapsed && (
        <div className="repro-flag">
          <span className="repro-flag-mark" aria-hidden="true">!</span>
          <span>
            Confidence collapses under v3: {report.v2_high_band}/{n} high-confidence runs
            drop to {report.v3_high_band}/{n}. The corpus can't independently support this
            decision — most runs lean on a single document, so v3 caps them. This is the
            over-confidence the report exists to surface.
          </span>
        </div>
      )}

      <div className="repro-legend">
        <span><span className="repro-swatch" style={{ background: "var(--muted)" }} /> v2 (before)</span>
        <span><span className="repro-swatch" style={{ background: "var(--green)" }} /> v3 ≥ 0.70 (kept high)</span>
        <span><span className="repro-swatch" style={{ background: "var(--amber)" }} /> v3 &lt; 0.70 (capped)</span>
        <span><span className="repro-swatch-line" /> 0.70 threshold</span>
      </div>

      <div className="repro-runs">
        {report.runs.map((run) => (
          <RunRow key={run.label} run={run} />
        ))}
      </div>
    </div>
  );
}
