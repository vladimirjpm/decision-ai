import type { ConfidenceMode } from "./types";
import { MODES } from "./config";

// Renders one button per registered mode (no hardcoded list — reads the registry).
export default function ConfidenceModeSelector({
  mode,
  onChange,
}: {
  mode: ConfidenceMode;
  onChange: (m: ConfidenceMode) => void;
}) {
  const entries = Object.entries(MODES) as [ConfidenceMode, (typeof MODES)[ConfidenceMode]][];
  return (
    <div className="conf-mode-selector">
      <span className="conf-mode-label">View as</span>
      {entries.map(([key, def]) => (
        <button
          key={key}
          className={`conf-mode-btn ${mode === key ? "active" : ""}`}
          onClick={() => onChange(key)}
        >
          {def.label}
        </button>
      ))}
    </div>
  );
}
