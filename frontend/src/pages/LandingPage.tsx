import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  normalizeQuestion,
  createInvestigation,
  getConfig,
  getEvalRuns,
} from "../api";
import type { AppConfig, DecisionSpec, EvalRunSummary } from "../types";
import Stepper from "../components/Stepper";

function ModeBadge({ config }: { config: AppConfig | null }) {
  if (!config) return null;
  const live = config.live;
  return (
    <div className={`mode-badge ${live ? "mode-live" : "mode-scripted"}`}>
      <span className="mode-dot" />
      <span className="mode-label">
        {live ? "LIVE" : "SCRIPTED"}
      </span>
      <span className="mode-detail">
        {live
          ? `${config.llm_model} · paid API calls`
          : "offline demo · no API calls, $0"}
      </span>
    </div>
  );
}

// Example questions grouped by the themes the ingested PDF corpus actually
// covers. Retrieval is semantic (EmbeddingRetriever, ADR-017) — it matches by
// meaning, not shared tokens — but the embedding model itself is English, so
// questions stay English for now. A question outside the corpus returns no
// evidence (HTTP 422). Each theme names the paper(s) that back it.
type Theme = {
  title: string;
  source: string;
  // Recorded eval case backing this theme (tests/eval/runs/<case>.json), if any.
  evalCaseId?: string;
  questions: string[];
};

const EXAMPLE_THEMES: Theme[] = [
  {
    title: "Long COVID symptoms",
    source: "Lopez-Leon 2021 · Natarajan 2023",
    evalCaseId: "factual_reliable_symptoms",
    questions: [
      "What are the most common persistent symptoms of long COVID?",
      "Which neurological and neuropsychiatric symptoms are reported in long COVID?",
      "How long do long COVID symptoms like fatigue and shortness of breath last?",
    ],
  },
  {
    title: "Long COVID by SARS-CoV-2 variant",
    source: "Du 2022 (variant comparison)",
    evalCaseId: "calibration_variants",
    questions: [
      "How do long COVID symptoms differ across SARS-CoV-2 variants?",
      "Is long COVID less common after Omicron than earlier strains?",
      "Which SARS-CoV-2 strain carries the highest risk of long COVID?",
    ],
  },
  {
    title: "Prevalence & risk factors",
    source: "Halas 2025 (prospective cohorts)",
    evalCaseId: "prevalence_longcovid",
    questions: [
      "What is the overall prevalence of long COVID in prospective cohort studies?",
      "Which risk factors make long COVID more likely?",
      "Are women at higher risk of developing long COVID than men?",
    ],
  },
  {
    title: "Living with long COVID",
    source: "Hossain 2023 (qualitative review)",
    evalCaseId: "living_with_experience",
    questions: [
      "How does long COVID affect patients' daily lives and ability to work?",
      "What psychological and social challenges do long COVID patients face?",
      "What do qualitative studies say about the lived experience of long COVID?",
    ],
  },
  {
    title: "Vaccine effectiveness",
    source: "Srinivasan / ACIP 2025",
    evalCaseId: "vaccine_effectiveness",
    questions: [
      "How effective are the updated COVID-19 vaccines?",
      "Does COVID-19 vaccination reduce the risk of long COVID?",
      "What is the evidence on vaccine effectiveness against COVID-19 hospitalization?",
    ],
  },
  {
    title: "COVID-19 epidemiology & surveillance",
    source: "WHO Epidemiological Update, Dec 2024",
    evalCaseId: "epidemiology_surveillance",
    questions: [
      "What are the latest global trends in COVID-19 hospitalizations and mortality?",
      "Which SARS-CoV-2 variants are currently circulating worldwide?",
      "What do recent surveillance reports show about COVID-19 test positivity?",
    ],
  },
];

function RunsBadge({
  run,
  onOpen,
}: {
  run: EvalRunSummary | undefined;
  onOpen?: () => void;
}) {
  if (!run || run.run_count === 0) {
    return <span className="runs-badge runs-none">no runs yet</span>;
  }
  const date = run.recorded_at ? run.recorded_at.slice(0, 10) : "";
  const cls = run.paid ? "runs-paid" : "runs-free";
  const label = run.paid ? "paid" : "free replay";
  return (
    <button
      type="button"
      className={`runs-badge runs-clickable ${cls}`}
      onClick={onOpen}
      title={`${run.run_count} ${run.mode} runs · ${run.model || "model n/a"}${
        date ? " · " + date : ""
      } — open report`}
    >
      {run.run_count} runs · {label} →
    </button>
  );
}

function ExampleQuestions({
  onPick,
  runsByCase,
  onOpenReport,
}: {
  onPick: (q: string) => void;
  runsByCase: Record<string, EvalRunSummary>;
  onOpenReport: (caseId: string) => void;
}) {
  return (
    <div className="examples">
      <div className="examples-head">
        <span className="examples-title">Try a question our documents can answer</span>
        <span className="examples-sub">
          Evidence comes from an ingested corpus of Long COVID papers (English only).
          Pick one to fill it in. The badge shows how many eval runs each theme has
          had, and whether those runs were paid (live API) or free replays.
        </span>
      </div>
      <div className="examples-grid">
        {EXAMPLE_THEMES.map((theme) => (
          <div className="example-theme" key={theme.title}>
            <div className="example-theme-head">
              <div className="example-theme-titlerow">
                <span className="example-theme-title">{theme.title}</span>
                <RunsBadge
                  run={theme.evalCaseId ? runsByCase[theme.evalCaseId] : undefined}
                  onOpen={
                    theme.evalCaseId
                      ? () => onOpenReport(theme.evalCaseId as string)
                      : undefined
                  }
                />
              </div>
              <span className="example-theme-source">{theme.source}</span>
            </div>
            <ul className="example-list">
              {theme.questions.map((q) => (
                <li key={q}>
                  <button
                    type="button"
                    className="example-q"
                    onClick={() => onPick(q)}
                  >
                    {q}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}

function ProvenanceBadge({ p }: { p: string }) {
  if (p === "user_stated") return <span className="prov prov-user">from you</span>;
  if (p === "template") return <span className="prov prov-template">template</span>;
  if (p === "ai_suggested") return <span className="prov prov-ai">suggested</span>;
  return null;
}

function DecisionSpecCard({ spec }: { spec: DecisionSpec }) {
  const typeLabel = spec.decision_type.replace(/_/g, " ");
  return (
    <div className="spec-card">
      <div className="spec-type-row">
        <span className="spec-type-badge">{typeLabel}</span>
        <span className="spec-canonical">key: {spec.canonical_key}</span>
      </div>

      <div className="spec-field">
        <span className="spec-field-label">Decision</span>
        <p className="spec-field-value">{spec.decision}</p>
      </div>

      <div className="spec-field">
        <span className="spec-field-label">Business goal</span>
        <p className="spec-field-value">{spec.business_goal}</p>
      </div>

      <div className="spec-field">
        <span className="spec-field-label">Time horizon</span>
        <p className="spec-field-value">{spec.time_horizon}</p>
      </div>

      {spec.constraints.length > 0 && (
        <div className="spec-field">
          <span className="spec-field-label">Constraints</span>
          <ul className="spec-list">
            {spec.constraints.map((c, i) => (
              <li key={i}>
                {c.text} <ProvenanceBadge p={c.provenance} />
              </li>
            ))}
          </ul>
        </div>
      )}

      {spec.alternatives.length > 0 && (
        <div className="spec-field">
          <span className="spec-field-label">Alternatives considered</span>
          <ul className="spec-list">
            {spec.alternatives.map((a) => (
              <li key={a.id}>
                {a.label} <ProvenanceBadge p={a.provenance} />
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="spec-field">
        <span className="spec-field-label">Evaluation criteria</span>
        <ul className="spec-list spec-criteria">
          {spec.criteria.map((c) => (
            <li key={c.id}>
              {c.label} <ProvenanceBadge p={c.provenance} />
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export default function LandingPage() {
  const navigate = useNavigate();
  const [question, setQuestion] = useState("");
  const [spec, setSpec] = useState<DecisionSpec | null>(null);
  const [step, setStep] = useState<"input" | "review">("input");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [runsByCase, setRunsByCase] = useState<Record<string, EvalRunSummary>>({});

  useEffect(() => {
    getConfig().then(setConfig).catch(() => setConfig(null));
    getEvalRuns()
      .then((runs) =>
        setRunsByCase(
          Object.fromEntries(runs.map((r) => [r.case_id, r]))
        )
      )
      .catch(() => setRunsByCase({}));
  }, []);

  // Primary path: send the user's question verbatim to the investigation
  // pipeline. The ScriptedDecisionNormalizer hardcodes an AI-regulation spec,
  // so running it against the live corpus (Long COVID) would investigate the
  // wrong question. Until a real normalizer exists we skip normalize entirely.
  async function handleInvestigateDirect() {
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const inv = await createInvestigation(question.trim());
      navigate(`/case/${inv.id}/guided`);
    } catch (e) {
      setError(String(e));
      setBusy(false);
    }
  }

  async function handleAnalyze() {
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const proposed = await normalizeQuestion(question.trim());
      setSpec(proposed);
      setStep("review");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirm() {
    setBusy(true);
    setError(null);
    try {
      // Always send the user's raw question — the scripted normalizer's
      // spec.decision is a hardcoded placeholder, not what the user asked.
      const inv = await createInvestigation(question.trim());
      navigate(`/case/${inv.id}/guided`);
    } catch (e) {
      setError(String(e));
      setBusy(false);
    }
  }

  function handleBack() {
    setStep("input");
    setSpec(null);
    setError(null);
  }

  return (
    <div className="app">
      <header>
        <div className="header-row">
          <h1>DecisionAI</h1>
        </div>
        <p className="tagline">
          Ask a question — the AI investigates it like a case: shows every piece
          of evidence, explains its verdict, and lets you challenge any call it
          made.
        </p>
      </header>

      {step === "input" && (
        <div className="landing-input">
          <Stepper current={1} />
          <div className="guide-help">
            <strong>Step 1 · Ask.</strong> Type a question (or pick an example).
            The AI answers only from its ingested document corpus — currently
            Long&nbsp;COVID research papers, English only — so every claim is
            traceable to a real page.
          </div>
          <textarea
            className="question-input"
            placeholder="Describe the decision or question you want to investigate…"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            rows={3}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.metaKey || e.ctrlKey))
                handleInvestigateDirect();
            }}
          />
          <div className="landing-actions">
            <button
              className="primary"
              disabled={busy || !question.trim()}
              onClick={handleInvestigateDirect}
            >
              {busy ? "Investigating…" : "Investigate →"}
            </button>
          </div>

          <div className="examples-simple">
            <span className="examples-title">Or try one of these:</span>
            <div className="example-chips">
              {EXAMPLE_THEMES.map((t) => (
                <button
                  key={t.title}
                  type="button"
                  className="example-chip"
                  onClick={() => setQuestion(t.questions[0])}
                  title={t.title}
                >
                  {t.questions[0]}
                </button>
              ))}
            </div>
          </div>

          <details className="advanced">
            <summary>Advanced: corpus themes, eval runs & decision spec</summary>
            <div className="advanced-body">
              <ModeBadge config={config} />
              <button
                className="link-button"
                disabled={busy || !question.trim()}
                onClick={handleAnalyze}
                title="Preview the normalized decision spec before running (scripted, placeholder)"
              >
                Preview decision spec
              </button>
              <ExampleQuestions
                onPick={(q) => setQuestion(q)}
                runsByCase={runsByCase}
                onOpenReport={(caseId) => navigate(`/reproducibility/${caseId}`)}
              />
            </div>
          </details>
        </div>
      )}

      {step === "review" && spec && (
        <div className="landing-review">
          <div className="review-header">
            <span className="kicker">Decision setup</span>
            <h2 className="review-title">Here's how we understood your question</h2>
            <p className="review-sub">
              Review the decision spec before running the investigation.
              The criteria and constraints below determine what evidence we'll look for.
            </p>
          </div>

          <div className="review-original">
            <span className="review-original-label">You asked:</span>
            <span className="review-original-text">"{question}"</span>
          </div>

          <DecisionSpecCard spec={spec} />

          <div className="review-actions">
            <button onClick={handleBack}>← Edit question</button>
            <button className="primary" disabled={busy} onClick={handleConfirm}>
              {busy ? "Opening case…" : "Confirm & Run investigation"}
            </button>
          </div>
        </div>
      )}

      {error && <div className="error">{error}</div>}
    </div>
  );
}
