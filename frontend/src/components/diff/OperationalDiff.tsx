import type { Comparison } from "../../types";

// Operational footprint of a challenge (ADR-010 #10): a separate register from
// the epistemic diff. Compares cost / duration between the original and the
// branch, and frames the trade-off the way an enterprise buyer reasons about it
// ("was the extra cost worth the confidence gain?"). MVP numbers are zero-cost
// from the scripted engine; a real engine lights this up with no UI change.

function fmtDuration(ms: number | null): string {
  if (ms === null) return "—";
  if (ms < 1000) return `${ms} ms`;
  const s = ms / 1000;
  if (s < 60) return `${s.toFixed(s < 10 ? 1 : 0)} s`;
  return `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`;
}

function fmtCost(amount: number | null, currency: string | null): string {
  if (amount === null) return "—";
  const sym = currency === "USD" ? "$" : "";
  return `${sym}${amount.toFixed(2)}${sym ? "" : ` ${currency ?? ""}`}`;
}

function Row({
  label,
  before,
  after,
  delta,
}: {
  label: string;
  before: string;
  after: string;
  delta?: string;
}) {
  return (
    <div className="op-row">
      <span className="op-label">{label}</span>
      <span className="op-before">{before}</span>
      <span className="op-arrow">→</span>
      <span className="op-after">{after}</span>
      {delta && <span className="op-delta">{delta}</span>}
    </div>
  );
}

export default function OperationalDiff({ cmp }: { cmp: Comparison }) {
  const confPts = Math.round(cmp.confidence_delta * 100);

  // Cost-per-confidence-point framing, only when there is a real cost to weigh.
  let verdict: string | null = null;
  if (cmp.cost_delta !== null && cmp.cost_delta > 0 && confPts !== 0) {
    const perPoint = cmp.cost_delta / Math.abs(confPts);
    verdict = `This branch cost ${fmtCost(cmp.cost_delta, cmp.cost_currency)} more for ${
      confPts > 0 ? "+" : ""
    }${confPts} pt${Math.abs(confPts) === 1 ? "" : "s"} of confidence (${fmtCost(
      perPoint,
      cmp.cost_currency
    )} / point).`;
  }

  return (
    <div className="op-diff">
      <Row
        label="Est. cost"
        before={fmtCost(cmp.cost_before, cmp.cost_currency)}
        after={fmtCost(cmp.cost_after, cmp.cost_currency)}
        delta={
          cmp.cost_delta !== null
            ? `${cmp.cost_delta >= 0 ? "+" : ""}${fmtCost(cmp.cost_delta, cmp.cost_currency)}`
            : undefined
        }
      />
      <Row
        label="Duration"
        before={fmtDuration(cmp.duration_before_ms)}
        after={fmtDuration(cmp.duration_after_ms)}
      />
      {verdict && <p className="op-verdict">{verdict}</p>}
      <p className="op-note">
        Cost is an estimate{cmp.pricing_table_version ? ` · pricing ${cmp.pricing_table_version}` : ""}.
      </p>
    </div>
  );
}
