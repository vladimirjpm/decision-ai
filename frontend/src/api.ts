import type {
  AppConfig,
  Comparison,
  DecisionSpec,
  DocumentSummary,
  EvalCaseReport,
  EvalRunSummary,
  Investigation,
  RegressionCaseDetail,
  RegressionLabSummary,
  TreeNode,
} from "./types";

export async function getConfig(): Promise<AppConfig> {
  return jsonOrThrow(await fetch("/api/config"));
}

export async function getEvalRuns(): Promise<EvalRunSummary[]> {
  return jsonOrThrow(await fetch("/api/eval-runs"));
}

export async function getEvalCase(caseId: string): Promise<EvalCaseReport> {
  return jsonOrThrow(await fetch(`/api/eval-runs/${caseId}`));
}

async function jsonOrThrow<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${res.status}: ${body}`);
  }
  return res.json() as Promise<T>;
}

export async function normalizeQuestion(question: string): Promise<DecisionSpec> {
  return jsonOrThrow(
    await fetch("/api/normalize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    })
  );
}

export async function createInvestigation(question?: string): Promise<Investigation> {
  return jsonOrThrow(
    await fetch("/api/investigations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: question ?? "" }),
    })
  );
}

export async function getInvestigation(id: string): Promise<Investigation> {
  return jsonOrThrow(await fetch(`/api/investigations/${id}`));
}

export type ChallengeType = "include_rejected" | "exclude";

export async function challenge(
  investigationId: string,
  evidenceSourceId: string,
  type: ChallengeType = "include_rejected"
): Promise<Investigation> {
  return jsonOrThrow(
    await fetch(`/api/investigations/${investigationId}/challenge`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ evidence_source_id: evidenceSourceId, type }),
    })
  );
}

export async function getTree(rootId: string): Promise<TreeNode[]> {
  return jsonOrThrow(await fetch(`/api/investigations/${rootId}/tree`));
}

export async function getComparison(branchId: string): Promise<Comparison> {
  return jsonOrThrow(await fetch(`/api/investigations/${branchId}/comparison`));
}

export async function getDocuments(): Promise<DocumentSummary[]> {
  return jsonOrThrow(await fetch("/api/documents"));
}

export async function getRegressionLabSummary(): Promise<RegressionLabSummary> {
  return jsonOrThrow(await fetch("/api/regression-lab/summary"));
}

export async function getRegressionLabCase(
  caseId: string
): Promise<RegressionCaseDetail> {
  return jsonOrThrow(await fetch(`/api/regression-lab/cases/${caseId}`));
}
