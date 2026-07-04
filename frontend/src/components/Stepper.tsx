// Wizard progress header for the guided flow: Ask → Evidence → Verdict → Challenge.
// Purely presentational; the current step is owned by the page that renders it.

const STEPS = [
  { label: "Ask", hint: "your question" },
  { label: "Evidence", hint: "what the AI found" },
  { label: "Verdict", hint: "and why" },
  { label: "Challenge", hint: "disagree & re-run" },
];

export default function Stepper({ current }: { current: number }) {
  return (
    <ol className="stepper" aria-label={`Step ${current} of ${STEPS.length}`}>
      {STEPS.map((s, i) => {
        const n = i + 1;
        const state = n < current ? "done" : n === current ? "active" : "todo";
        return (
          <li key={s.label} className={`step step-${state}`}>
            <span className="step-num">{n < current ? "✓" : n}</span>
            <span className="step-text">
              <span className="step-label">{s.label}</span>
              <span className="step-hint">{s.hint}</span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}
