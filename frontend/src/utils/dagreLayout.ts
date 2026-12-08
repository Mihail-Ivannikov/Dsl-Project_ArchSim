import dagre from "@dagrejs/dagre";
import { MarkerType, Position, type Edge, type Node } from "reactflow";
import type {
  GraphEdgePayload,
  GraphNodeData,
  GraphNodePayload,
  LayoutDirection,
  LintFinding,
  Percentile,
} from "../types/analysis";

export const NODE_WIDTH = 256;
export const NODE_HEIGHT = 122;

export interface CloudNodeViewData extends GraphNodeData {
  activePercentile: Percentile;
  layoutDirection: LayoutDirection;
  findings?: LintFinding[];
}

export function buildLayoutedGraph(
  rawNodes: GraphNodePayload[],
  rawEdges: GraphEdgePayload[],
  direction: LayoutDirection,
  activePercentile: Percentile,
  findings: LintFinding[] = []
): { nodes: Node<CloudNodeViewData>[]; edges: Edge[] } {
  if (rawNodes.length === 0) {
    return { nodes: [], edges: [] };
  }

  const graph = new dagre.graphlib.Graph();
  graph.setDefaultEdgeLabel(() => ({}));
  graph.setGraph({
    rankdir: direction,
    nodesep: 80,
    ranksep: 165,
    marginx: 40,
    marginy: 40,
  });

  for (const node of rawNodes) {
    graph.setNode(node.id, { width: NODE_WIDTH, height: NODE_HEIGHT });
  }

  for (const edge of rawEdges) {
    graph.setEdge(edge.source, edge.target);
  }

  dagre.layout(graph);

  const findingsByTarget = new Map<string, LintFinding[]>();
  for (const finding of findings) {
    const list = findingsByTarget.get(finding.target) ?? [];
    list.push(finding);
    findingsByTarget.set(finding.target, list);
  }

  const isHorizontal = direction === "LR";

  const nodes: Node<CloudNodeViewData>[] = rawNodes.map((node) => {
    const pos = graph.node(node.id);
    const x = pos ? pos.x - NODE_WIDTH / 2 : 0;
    const y = pos ? pos.y - NODE_HEIGHT / 2 : 0;

    return {
      id: node.id,
      type: "cloudNode",
      position: { x, y },
      sourcePosition: isHorizontal ? Position.Right : Position.Bottom,
      targetPosition: isHorizontal ? Position.Left : Position.Top,
      data: {
        ...node.data,
        activePercentile,
        layoutDirection: direction,
        findings: findingsByTarget.get(node.id) ?? [],
      },
    };
  });

  const edges: Edge[] = rawEdges.map((edge) => {
    const isBottleneck = edge.data.is_bottleneck;
    const isActive = edge.data.is_active_in_flow;
    const isAsync = Boolean(edge.data.is_async);
    const isCached = Boolean(edge.data.is_cached);
    const edgeFindings = findingsByTarget.get(`${edge.source} -> ${edge.target}`) ?? [];
    const hasCriticalEdgeFinding = edgeFindings.some((f) => f.severity === "critical");

    const strokeColor = isBottleneck
      ? "#ef4444"
      : hasCriticalEdgeFinding
        ? "#f59e0b"
        : isAsync
          ? "#a855f7"
          : isCached && isActive
            ? "#10b981"
            : isActive
              ? "#38bdf8"
              : "#475569";

    const baseLabel = edge.data.network
      ? `${edge.data.latency_ms}ms · ${edge.data.network}`
      : `${edge.data.latency_ms}ms`;
    const rawLabel = isAsync ? `${baseLabel} · async` : baseLabel;
    const labelText = edgeFindings.length > 0 ? `⚠ ${rawLabel}` : rawLabel;

    return {
      id: edge.id,
      source: edge.source,
      target: edge.target,
      type: "smoothstep",
      animated: isActive,
      label: labelText,
      style: {
        stroke: strokeColor,
        strokeWidth: isBottleneck ? 3 : hasCriticalEdgeFinding || isActive ? 2.25 : 1.5,
        strokeDasharray: isAsync ? "6 4" : isActive ? undefined : "5 5",
      },
      labelStyle: {
        fill: isBottleneck
          ? "#fecaca"
          : hasCriticalEdgeFinding
            ? "#fde68a"
            : isActive
              ? "#e0f2fe"
              : "#94a3b8",
        fontWeight: isBottleneck || hasCriticalEdgeFinding ? 700 : 600,
        fontSize: 11,
      },
      labelBgStyle: {
        fill: isBottleneck ? "#450a0a" : hasCriticalEdgeFinding ? "#451a03" : "#0f172a",
        fillOpacity: 0.92,
        stroke: strokeColor,
        strokeWidth: 1,
      },
      labelBgPadding: [6, 3] as [number, number],
      labelBgBorderRadius: 6,
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: strokeColor,
        width: 18,
        height: 18,
      },
      data: {
        ...edge.data,
        findings: edgeFindings,
      },
    };
  });

  return { nodes, edges };
}