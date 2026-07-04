function pct(n: number) {
  return `${Math.round(n * 100)}%`;
}

function Gauge({
  value,
  tone,
  dir,
}: {
  value: number;
  tone: "before" | "after";
  dir?: "up" | "down";
}) {
  return (
    <div className={`conf-block ${tone} ${dir ?? ""}`}>
      <div className="conf-num">{pct(value)}</div>
      <div className="conf-bar">
        <i style={{ width: pct(value) }} />
      </div>
      <div className="conf-label">{tone === "before" ? "original" : "after challenge"}</div>
    </div>
  );
}

export default function ConfidenceDiff({
  before,
  after,
  delta,
}: {
  before: number;
  after: number;
  delta: number;
}) {
  const points = Math.round(delta * 100);
  const down = points < 0;
  return (
    <div className="delta-hero">
      <Gauge value={before} tone="before" />
      <div className="delta-mid">
        <div className="arrow">→</div>
        <div className={`delta-badge ${down ? "down" : "up"}`}>
          {points > 0 ? "+" : ""}
          {points} pts
        </div>
      </div>
      <Gauge value={after} tone="after" dir={down ? "down" : "up"} />
    </div>
  );
}
