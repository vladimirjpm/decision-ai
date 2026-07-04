// Regression Lab (ADR-019-022 milestone showcase). Read-only: every number on
// this page comes from recorded JSON in tests/eval/synthetic/runs/ via
// GET /api/regression-lab/*  — no LLM calls, no recomputation, $0.
//
// Holdout is shown as an aggregate only (8/8) by design: the ADR-019 holdout
// discipline forbids opening gold_holdout.json, so no holdout case can ever
// have a drill-down here — only dev cases (including ones rotated in from a
// burned holdout round) are clickable.
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { getRegressionLabCase, getRegressionLabSummary } from "../api";
import type { RegressionCaseDetail, RegressionCaseSummary, RegressionLabSummary } from "../types";

const VERDICT_TRUNCATE = 90;

function truncate(text: string, n: number) {
  if (text.length <= n) return text;
  return text.slice(0, n).trimEnd() + "…";
}

function categoryLabel(c: string) {
  return c.replace(/_/g, " ");
}

function StatusBadge({ status }: { status: string }) {
  const cls = status === "PASS" ? "lab-status-pass" : "lab-status-fail";
  return <span className={`lab-status ${cls}`}>{status}</span>;
}

function BandBadge({ confidence, band }: { confidence: number; band: string }) {
  return (
    <span className={`lab-band lab-band-${band || "unknown"}`}>
      {confidence.toFixed(2)} <span className="lab-band-name">{band}</span>
    </span>
  );
}

function CaseRow({
  c,
  expanded,
  onToggleExpand,
  onOpenDetail,
  active,
}: {
  c: RegressionCaseSummary;
  expanded: boolean;
  onToggleExpand: () => void;
  onOpenDetail: () => void;
  active: boolean;
}) {
  const long = c.verdict.length > VERDICT_TRUNCATE;
  return (
    <tr className={active ? "lab-row lab-row-active" : "lab-row"}>
      <td className="lab-case-id">
        <button type="button" className="link-button lab-case-link" onClick={onOpenDetail}>
          {c.case_id}
        </button>
      </td>
      <td>
        <span className="lab-category">{categoryLabel(c.category)}</span>
      </td>
      <td>
        <StatusBadge status={c.status} />
      </td>
      <td>
        <BandBadge confidence={c.confidence} band={c.band} />
      </td>
      <td className="lab-accepted">{c.accepted_count}</td>
      <td className="lab-verdict-cell">
        {expanded || !long ? c.verdict : truncate(c.verdict, VERDICT_TRUNCATE)}
        {long && (
          <button type="button" className="lab-expand-btn" onClick={onToggleExpand}>
            {expanded ? "less" : "more"}
          </button>
        )}
      </td>
    </tr>
  );
}

function CheckRow({ label }: { label: string }) {
  return (
    <div className="lab-check lab-check-na">
      <span className="lab-check-mark" aria-hidden="true">—</span>
      <span className="lab-check-label">{label}</span>
    </div>
  );
}

function EvidenceRow({ ev }: { ev: RegressionCaseDetail["evidence"][number] }) {
  const provenance = ev.document_id
    ? `${ev.document_id}${ev.page != null ? ` · p.${ev.page}` : ""}`
    : null;
  return (
    <li className={`evidence ${ev.verdict}`}>
      <div className="evidence-head">
        <span className={`verdict ${ev.verdict}`}>{ev.verdict}</span>
        {ev.source_authority && (
          <span className="hyp-badge" title="Engine-labeled source authority (ADR-022)">
            {ev.source_authority.replace(/_/g, " ")}
          </span>
        )}
        <strong>{ev.title}</strong>
        <span className="relevance">rel {Math.round(ev.relevance * 100)}%</span>
      </div>
      {provenance && <div className="evidence-provenance">{provenance}</div>}
      <p className="excerpt">{ev.excerpt}</p>
      <p className="reason">{ev.reason}</p>
    </li>
  );
}

function CaseDrillDown({ caseId, onClose }: { caseId: string; onClose: () => void }) {
  const [detail, setDetail] = useState<RegressionCaseDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setDetail(null);
    setError(null);
    getRegressionLabCase(caseId)
      .then(setDetail)
      .catch((e) => setError(String(e)));
  }, [caseId]);

  return (
    <div className="lab-drill">
      <div className="lab-drill-head">
        <div>
          <span className="kicker">Drill-down</span>
          <h2 className="lab-drill-title">{caseId}</h2>
        </div>
        <button className="link-button" onClick={onClose}>✕ close</button>
      </div>

      {error && <div className="error">{error}</div>}
      {!error && !detail && <p>Loading recorded run…</p>}

      {detail && (
        <>
          <div className="lab-drill-meta">
            <span className="lab-category">{categoryLabel(detail.category)}</span>
            <StatusBadge status={detail.status} />
            <BandBadge confidence={detail.confidence} band={detail.band} />
            <span className="lab-accepted-tag">{detail.accepted_count} accepted</span>
          </div>

          <div className="lab-drill-field">
            <span className="lab-drill-label">Question</span>
            <p className="lab-drill-question">{detail.question}</p>
          </div>

          <div className="lab-drill-field">
            <span className="lab-drill-label">Verdict</span>
            <p className="lab-drill-verdict">{detail.verdict}</p>
          </div>

          <div className="lab-drill-field">
            <span className="lab-drill-label">
              Checks{" "}
              {!detail.checks_available && (
                <span className="lab-check-note">
                  — not persisted in the recorded run (computed against gold.json at
                  runner time); overall status above is the source of truth
                </span>
              )}
            </span>
            <div className="lab-checks">
              <CheckRow label="required facts" />
              <CheckRow label="forbidden facts" />
              <CheckRow label="verdict regex" />
              <CheckRow label="confidence band" />
              <CheckRow label="breakdown_requires" />
            </div>
          </div>

          <div className="lab-drill-field">
            <span className="lab-drill-label">
              Evidence ({detail.evidence.length})
            </span>
            <ul className="evidence-list">
              {detail.evidence.map((ev) => (
                <EvidenceRow key={ev.source_id} ev={ev} />
              ))}
            </ul>
          </div>
        </>
      )}
    </div>
  );
}

export default function RegressionLabPage() {
  const navigate = useNavigate();
  const [summary, setSummary] = useState<RegressionLabSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set());
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);

  useEffect(() => {
    getRegressionLabSummary()
      .then(setSummary)
      .catch((e) => setError(String(e)));
  }, []);

  const categories = useMemo(
    () => Array.from(new Set((summary?.cases ?? []).map((c) => c.category))).sort(),
    [summary]
  );
  const statuses = useMemo(
    () => Array.from(new Set((summary?.cases ?? []).map((c) => c.status))).sort(),
    [summary]
  );

  const filtered = useMemo(() => {
    if (!summary) return [];
    return summary.cases.filter(
      (c) =>
        (categoryFilter === "" || c.category === categoryFilter) &&
        (statusFilter === "" || c.status === statusFilter)
    );
  }, [summary, categoryFilter, statusFilter]);

  function toggleExpand(caseId: string) {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(caseId)) next.delete(caseId);
      else next.add(caseId);
      return next;
    });
  }

  if (error) return <div className="app wide"><div className="error">{error}</div></div>;
  if (!summary) return <div className="app wide"><p>Loading Regression Lab…</p></div>;

  const date = summary.recorded_at ? summary.recorded_at.slice(0, 10) : "";

  return (
    <div className="app wide">
      <button className="link-button" onClick={() => navigate("/")}>← Back</button>

      <header className="lab-header">
        <span className="kicker">Regression Lab</span>
        <h1>ADR-019–022 milestone</h1>
        <p className="lab-sub">
          {summary.model || "model n/a"} · {summary.retriever} retriever · confidence{" "}
          {summary.confidence_model} · baseline <code>{summary.tag}</code>
          {date && ` · ${date}`}
        </p>
        <p className="repro-note">
          Every number below is read from a recorded run — no live LLM calls, no
          recomputation. Holdout is shown as an aggregate only: its gold file is
          never opened, so holdout cases have no drill-down (that would burn them
          as an unseen check).
        </p>

        <details className="advanced lab-explainer">
          <summary>Where this data comes from &amp; what confidence means</summary>
          <div className="advanced-body lab-explainer-body">
            <div className="lab-explainer-block">
              <span className="lab-drill-label">Data sources</span>
              <p>
                <code>regression-baseline-adr022-gold9.json</code> is the accepted,
                post-review baseline: just the per-case verdict of a run — status
                (PASS/FAIL), confidence, band — frozen once gold v9 was reviewed and
                checked in. This is where the "24/24" at the top comes from.
              </p>
              <p>
                <code>regression-dev-embedding.json</code> is the full LIVE run
                behind that baseline: the actual question, verdict text, and complete
                evidence trail (relevance, engine-labeled source authority,
                accepted/rejected/contradicts) for every case, recorded 2026-07-04.
                Nothing on this page recomputes it — the table and drill-down below
                are that recorded transcript, read as-is.
              </p>
              <p>
                Holdout (8/8) is <em>not</em> read from a per-case file: its gold
                file (<code>gold_holdout.json</code>) is intentionally never opened,
                even here, so the number is the documented milestone result from the
                run ledger — and holdout case ids have no drill-down on this page.
              </p>
            </div>
            <div className="lab-explainer-block">
              <span className="lab-drill-label">What confidence means</span>
              <p>
                Confidence is not the LLM reporting how sure it feels — it's a
                deterministic 0–1 score computed by <code>ConfidenceModel v4</code>{" "}
                (ADR-022) from the evidence list attached to a conclusion:
              </p>
              <ul className="spec-list">
                <li>accepted evidence adds support, contradicting evidence subtracts;</li>
                <li>
                  <strong>derivative-source dedup</strong> — near-duplicate excerpts
                  (e.g. syndicated press copies) are clustered into one "voice" via
                  excerpt containment, so three copies of the same press release don't
                  count as three independent confirmations (see <code>dup-001</code>/
                  <code>dup-002</code>, capped at 0.65 — the single-voice cap);
                </li>
                <li>
                  <strong>source-authority weighting</strong> — an engine-labeled
                  source type (specification &gt; press release &gt; forum post, etc.)
                  scales how much a piece of evidence moves the score, so an official
                  directive can outweigh a contradicting forum anecdote;
                </li>
                <li>
                  <strong>monotonic support</strong> — more independent accepted
                  evidence never lowers confidence (the old "weak evidence" cliff from
                  v2/v3 was removed).
                </li>
              </ul>
              <p>
                <span className="lab-band lab-band-high">high</span>,{" "}
                <span className="lab-band lab-band-medium">medium</span>, and{" "}
                <span className="lab-band lab-band-low">low</span> bands are just a
                display bucket over that same number — not a separate metric.
              </p>
            </div>
          </div>
        </details>
      </header>

      <div className="lab-milestone">
        <div className="lab-stat">
          <span className="lab-stat-label">Dev</span>
          <span className="lab-stat-val">
            {summary.dev.passed}/{summary.dev.total}
          </span>
          <span className="lab-stat-sub">
            gold v{summary.dev.version ?? "?"}
          </span>
        </div>
        <div className="lab-stat">
          <span className="lab-stat-label">Holdout</span>
          <span className="lab-stat-val">
            {summary.holdout.passed}/{summary.holdout.total}
          </span>
          <span className="lab-stat-sub">
            holdout v{summary.holdout.version ?? "?"} · unseen
          </span>
        </div>
        <div className="lab-stat">
          <span className="lab-stat-label">Model</span>
          <span className="lab-stat-val lab-stat-small">{summary.model || "n/a"}</span>
          <span className="lab-stat-sub">{summary.retriever} · {summary.confidence_model}</span>
        </div>
      </div>

      <div className="lab-filters">
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          aria-label="Filter by trap category"
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>{categoryLabel(c)}</option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by status"
        >
          <option value="">All statuses</option>
          {statuses.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
        <span className="lab-filter-count">
          {filtered.length} of {summary.cases.length} cases
        </span>
      </div>

      <table className="lab-table">
        <thead>
          <tr>
            <th>case</th>
            <th>category</th>
            <th>status</th>
            <th>confidence</th>
            <th>accepted</th>
            <th>verdict</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((c) => (
            <CaseRow
              key={c.case_id}
              c={c}
              expanded={expandedIds.has(c.case_id)}
              onToggleExpand={() => toggleExpand(c.case_id)}
              onOpenDetail={() => setSelectedCaseId(c.case_id)}
              active={selectedCaseId === c.case_id}
            />
          ))}
          {filtered.length === 0 && (
            <tr>
              <td colSpan={6} className="lab-empty">
                No cases match this filter.
              </td>
            </tr>
          )}
        </tbody>
      </table>

      {selectedCaseId && (
        <CaseDrillDown caseId={selectedCaseId} onClose={() => setSelectedCaseId(null)} />
      )}
    </div>
  );
}
