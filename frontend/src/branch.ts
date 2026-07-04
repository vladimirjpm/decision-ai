/**
 * Short, human label for an investigation version, derived from existing data
 * (no backend change). "Original" for the root; "Include Evidence E3" /
 * "Exclude Evidence E4" for a branch.
 */
export function branchLabel(
  parentId: string | null,
  challengeDescription: string | null
): string {
  if (!parentId) return "Original";
  const id = challengeDescription?.match(/'([^']+)'/)?.[1] ?? "";
  const verb = (challengeDescription ?? "").toLowerCase().includes("exclude")
    ? "Exclude"
    : "Include";
  return id ? `${verb} Evidence ${id}` : "Branch";
}
