import { useState } from "react";
import type { ConfidenceMode, ProjectedAssessment } from "./types";
import { MODES, DEFAULT_MODE, STORAGE_KEY } from "./config";
import ConfidenceModeSelector from "./ConfidenceModeSelector";

function initialMode(): ConfidenceMode {
  const saved = localStorage.getItem(STORAGE_KEY) as ConfidenceMode | null;
  return saved && saved in MODES ? saved : DEFAULT_MODE;
}

// Dispatcher: picks the active presentation mode and renders it over the SAME
// projected assessment. Switching the mode never re-fetches or re-derives the
// decision — only the skin changes (ADR-013).
export default function ConfidenceView({ assessment }: { assessment: ProjectedAssessment }) {
  const [mode, setMode] = useState<ConfidenceMode>(initialMode);

  function change(m: ConfidenceMode) {
    setMode(m);
    localStorage.setItem(STORAGE_KEY, m);
  }

  const Active = MODES[mode].component;
  return (
    <div className="confidence-view">
      <ConfidenceModeSelector mode={mode} onChange={change} />
      <Active a={assessment} />
    </div>
  );
}
