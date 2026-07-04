import { Link } from "react-router-dom";
import type { TreeNode } from "../types";

function pct(n: number) {
  return `${Math.round(n * 100)}%`;
}

function deltaLabel(delta: number | null): string {
  if (delta === null) return "";
  const sign = delta >= 0 ? "+" : "";
  return `${sign}${Math.round(delta * 100)}pp`;
}

function NodeItem({
  node,
  nodes,
  caseId,
  currentId,
  depth,
}: {
  node: TreeNode;
  nodes: TreeNode[];
  caseId: string;
  currentId: string;
  depth: number;
}) {
  const children = nodes.filter((n) => n.parentId === node.id);
  const isRoot = node.parentId === null;
  const isActive = node.id === currentId;
  const href = isRoot
    ? `/case/${caseId}`
    : `/case/${caseId}/branch/${node.id}`;

  return (
    <li className={`tree-node ${isActive ? "active" : ""}`} style={{ paddingLeft: depth * 12 }}>
      <Link to={href} className="tree-node-link">
        <span className="node-label">{node.conclusionLabel}</span>
        <span className="node-meta">
          {node.confidence !== null && (
            <span className="node-conf">{pct(node.confidence)}</span>
          )}
          {node.confidenceDelta !== null && (
            <span className={`node-delta ${node.confidenceDelta >= 0 ? "up" : "down"}`}>
              {deltaLabel(node.confidenceDelta)}
            </span>
          )}
        </span>
      </Link>
      {children.length > 0 && (
        <ul className="tree">
          {children.map((child) => (
            <NodeItem
              key={child.id}
              node={child}
              nodes={nodes}
              caseId={caseId}
              currentId={currentId}
              depth={depth + 1}
            />
          ))}
        </ul>
      )}
    </li>
  );
}

export default function InvestigationTree({
  nodes,
  caseId,
  currentId,
}: {
  nodes: TreeNode[];
  caseId: string;
  currentId: string;
}) {
  const roots = nodes.filter((n) => n.parentId === null);

  return (
    <aside className="tree-rail">
      <h4>Investigation Tree</h4>
      {nodes.length === 0 ? (
        <p className="tree-hint">Loading…</p>
      ) : (
        <ul className="tree">
          {roots.map((root) => (
            <NodeItem
              key={root.id}
              node={root}
              nodes={nodes}
              caseId={caseId}
              currentId={currentId}
              depth={0}
            />
          ))}
        </ul>
      )}
      {nodes.length === 1 && (
        <p className="tree-hint">
          Branches will appear here as you challenge the investigation.
        </p>
      )}
    </aside>
  );
}
