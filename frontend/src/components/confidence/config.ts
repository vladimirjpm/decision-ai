import type { ConfidenceMode, ConfidenceModeDef } from "./types";
import PercentageView from "./modes/PercentageView";
import BalanceView from "./modes/BalanceView";
import VerdictView from "./modes/VerdictView";

// Single registry of presentation modes. The dispatcher (ConfidenceView) and the
// selector both read this, so adding a mode = a new file in modes/ + one line
// here. The underlying decision logic is never touched.
export const MODES: Record<ConfidenceMode, ConfidenceModeDef> = {
  verdict: { label: "Verdict status", component: VerdictView },
  balance: { label: "Balance of evidence", component: BalanceView },
  percentage: { label: "Percentage", component: PercentageView },
};

export const DEFAULT_MODE: ConfidenceMode = "verdict";
export const STORAGE_KEY = "decisionai.confidenceMode";
