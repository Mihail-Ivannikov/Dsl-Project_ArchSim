import { useEffect, useMemo, useState, type FC } from "react";
import ReactFlow, {
  Background,
  Controls,
  ReactFlowProvider,
  useNodesInitialized,
  useReactFlow,
  type Edge,
  type Node,
} from "reactflow";
import "reactflow/dist/style.css";
import {
  ArrowDownUp,
  ArrowLeftRight,
  BookOpen,
  Layers,
  Maximize2,
  PanelLeftOpen,
  PanelRightOpen,
  Plus,
  X,
} from "lucide-react";
import type {
  CatalogResponse,
  GraphPayload,
  LayoutDirection,
  Percentile,
} from "../types/analysis";
import { buildLayoutedGraph, type CloudNodeViewData } from "../utils/dagreLayout";
import { CloudNode } from "./CloudNode";

const nodeTypes = { cloudNode: CloudNode };

interface ArchitectureCanvasProps {
  graph: GraphPayload | null;
  percentile: Percentile;
  direction: LayoutDirection;
  layoutEpoch: number;
  isStale: boolean;
  catalog: CatalogResponse | null;
  leftOpen: boolean;
  rightOpen: boolean;
  onToggleLeft: () => void;
  onToggleRight: () => void;
  onToggleDirection: () => void;
  onInsertSnippet: (snippet: string) => void;
}

interface CanvasViewportProps {
  nodes: Node<CloudNodeViewData>[];
  edges: Edge[];
  fitTrigger: string;
}

const CanvasViewport: FC<CanvasViewportProps> = ({ nodes, edges, fitTrigger }) => {
  const { fitView } = useReactFlow();
  const nodesInitialized = useNodesInitialized();

  useEffect(() => {
    if (!nodesInitialized || nodes.length === 0) {
      return;
    }
    const timer = window.setTimeout(() => {
      fitView({ padding: 0.18, duration: 220 });
    }, 40);
    return () => window.clearTimeout(timer);
  }, [nodesInitialized, fitTrigger, fitView, nodes.length]);

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      nodeTypes={nodeTypes}
      fitView
      fitViewOptions={{ padding: 0.18 }}
      minZoom={0.2}
      maxZoom={1.75}
      proOptions={{ hideAttribution: true }}
    >
      <Background color="#1e293b" gap={20} size={1} />
      <Controls className="!border-slate-700 !bg-slate-900 !fill-slate-200" />
      {/* MiniMap removed */}
    </ReactFlow>
  );
};

function defaultPortForCategory(category: string): number | null {
  switch (category) {
    case "gateway":
      return 443;
    case "compute":
      return 8080;
    case "cache":
      return 6379;
    case "database":
      return 5432;
    default:
      return null;
  }
}

export const ArchitectureCanvas: FC<ArchitectureCanvasProps> = ({
  graph,
  percentile,
  direction,
  layoutEpoch,
  isStale,
  catalog,
  leftOpen,
  rightOpen,
  onToggleLeft,
  onToggleRight,
  onToggleDirection,
  onInsertSnippet,
}) => {
  const [showCatalog, setShowCatalog] = useState(false);
  const [catalogTab, setCatalogTab] = useState<"all" | "aws" | "azure" | "networks">("all");
  const [manualFitCount, setManualFitCount] = useState(0);

  const { nodes, edges } = useMemo(() => {
    if (!graph) {
      return { nodes: [], edges: [] };
    }
    return buildLayoutedGraph(graph.nodes, graph.edges, direction, percentile);
  }, [graph, direction, percentile]);

  const fitTrigger = useMemo(() => {
    const ids = nodes.map((n) => n.id).join(",");
    return `${direction}:${layoutEpoch}:${manualFitCount}:${ids}`;
  }, [direction, layoutEpoch, manualFitCount, nodes]);

  const handleInsertService = (provider: string, svcName: string, category: string): void => {
    const baseName = `${provider.toUpperCase()}_${svcName.replace(/[^a-zA-Z0-9]+/g, "_")}`;
    const port = defaultPortForCategory(category);
    const lines = [
      "",
      `node ${baseName} {`,
      `    provider: "${provider}"`,
      `    service:  "${svcName}"`,
    ];
    if (port !== null) {
      lines.push(`    port:     ${port}`);
    }
    if (category === "database" || category === "storage") {
      lines.push("    storage:  50GB");
    }
    lines.push("}");
    onInsertSnippet(lines.join("\n"));
  };

  const handleInsertNetwork = (netName: string): void => {
    onInsertSnippet(`\nconnection SourceNode -> TargetNode { network: "${netName}" }`);
  };

  return (
    <section className="relative flex h-full min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-slate-950">
      {/* Edge Unfold Bar for Left Editor when folded */}
      {!leftOpen && (
        <button
          type="button"
          onClick={onToggleLeft}
          title="Restore DSL Editor Panel"
          className="absolute left-2 top-14 z-30 flex items-center gap-1.5 rounded-r-lg border border-l-0 border-sky-500/50 bg-slate-900/90 px-2.5 py-1.5 text-xs font-semibold text-sky-300 shadow-xl backdrop-blur transition hover:bg-sky-500 hover:text-slate-950"
        >
          <PanelLeftOpen className="h-4 w-4" />
          <span>Editor</span>
        </button>
      )}

      {/* Edge Unfold Bar for Right Metrics when folded */}
      {!rightOpen && (
        <button
          type="button"
          onClick={onToggleRight}
          title="Restore Metrics Dashboard"
          className="absolute right-2 top-14 z-30 flex items-center gap-1.5 rounded-l-lg border border-r-0 border-emerald-500/50 bg-slate-900/90 px-2.5 py-1.5 text-xs font-semibold text-emerald-300 shadow-xl backdrop-blur transition hover:bg-emerald-500 hover:text-slate-950"
        >
          <PanelRightOpen className="h-4 w-4" />
          <span>Metrics</span>
        </button>
      )}

      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/95 px-3 py-2">
        <div className="flex items-center gap-2 whitespace-nowrap text-xs font-semibold uppercase tracking-wider text-slate-300">
          <Layers className="h-4 w-4 text-sky-400" />
          <span>Topology</span>
          {isStale && (
            <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold normal-case text-amber-300">
              Last valid model
            </span>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          <button
            type="button"
            onClick={() => setManualFitCount((c) => c + 1)}
            title="Fit Diagram to View"
            className="flex items-center gap-1 whitespace-nowrap rounded-md border border-slate-700 bg-slate-800 px-2 py-1 text-xs font-medium text-slate-200 hover:border-sky-500 hover:text-white"
          >
            <Maximize2 className="h-3.5 w-3.5 text-sky-400" />
            <span>Fit</span>
          </button>

          <button
            type="button"
            onClick={onToggleDirection}
            title="Toggle Horizontal / Vertical Auto-Layout"
            className="flex items-center gap-1 whitespace-nowrap rounded-md border border-slate-700 bg-slate-800 px-2 py-1 text-xs font-medium text-slate-200 hover:border-sky-500 hover:text-white"
          >
            {direction === "LR" ? (
              <>
                <ArrowLeftRight className="h-3.5 w-3.5 text-sky-400" />
                <span>LR</span>
              </>
            ) : (
              <>
                <ArrowDownUp className="h-3.5 w-3.5 text-sky-400" />
                <span>TB</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={() => setShowCatalog((prev) => !prev)}
            className={`flex items-center gap-1 whitespace-nowrap rounded-md border px-2.5 py-1 text-xs font-medium transition ${
              showCatalog
                ? "border-emerald-500 bg-emerald-500/20 text-emerald-200"
                : "border-slate-700 bg-slate-800 text-slate-200 hover:border-emerald-500 hover:text-white"
            }`}
          >
            <BookOpen className="h-3.5 w-3.5 text-emerald-400" />
            <span>Catalog</span>
          </button>
        </div>
      </div>

      <div className="relative min-h-0 flex-1">
        {nodes.length === 0 ? (
          <div className="flex h-full items-center justify-center px-6 text-center text-sm text-slate-500">
            Declare nodes or components in the DSL editor (or click Catalog → + Insert) to visualize your architecture.
          </div>
        ) : (
          <ReactFlowProvider>
            <CanvasViewport nodes={nodes} edges={edges} fitTrigger={fitTrigger} />
          </ReactFlowProvider>
        )}

        {showCatalog && catalog && (
          <div className="absolute right-3 top-3 z-20 flex max-h-[88%] w-80 flex-col rounded-xl border border-slate-700 bg-slate-900/95 shadow-2xl backdrop-blur">
            <div className="flex shrink-0 items-center justify-between border-b border-slate-800 px-3 py-2">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-200">
                Cloud Service Catalog
              </span>
              <button
                type="button"
                aria-label="Close catalog"
                onClick={() => setShowCatalog(false)}
                className="rounded p-0.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex shrink-0 gap-1 border-b border-slate-800 px-3 py-1.5 text-[11px] font-semibold">
              {(["all", "aws", "azure", "networks"] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setCatalogTab(tab)}
                  className={`rounded px-2 py-0.5 uppercase transition ${
                    catalogTab === tab
                      ? "bg-sky-500 text-slate-950"
                      : "text-slate-400 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  {tab}
                </button>
              ))}
            </div>

            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3">
              {Object.entries(catalog.providers)
                .filter(([provider]) => catalogTab === "all" || catalogTab === provider)
                .map(([provider, services]) => (
                  <div key={provider}>
                    <div className="mb-1.5 text-[11px] font-bold uppercase text-sky-400">
                      {provider} Services
                    </div>
                    <div className="space-y-1.5">
                      {Object.entries(services).map(([svcName, profile]) => (
                        <div
                          key={svcName}
                          className="rounded-lg border border-slate-800 bg-slate-950/80 px-2.5 py-2 text-[11px]"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <div className="truncate font-mono font-semibold text-slate-100">
                                {svcName}
                              </div>
                              <div className="text-[10px] text-slate-500">{profile.specs}</div>
                            </div>
                            <button
                              type="button"
                              onClick={() =>
                                handleInsertService(provider, svcName, profile.category)
                              }
                              className="flex shrink-0 items-center gap-0.5 rounded bg-sky-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-sky-300 hover:bg-sky-500 hover:text-slate-950"
                            >
                              <Plus className="h-3 w-3" />
                              <span>Insert</span>
                            </button>
                          </div>
                          <div className="mt-1 flex justify-between font-mono text-[10px] text-slate-400">
                            <span className="text-emerald-300">
                              ${profile.monthly_base_cost.toFixed(2)}/mo
                              {profile.storage_cost_per_gb > 0
                                ? ` + $${profile.storage_cost_per_gb}/GB`
                                : ""}
                            </span>
                            <span>
                              p50 {profile.base_latency_p50}ms · p95 {profile.base_latency_p95}ms
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}

              {(catalogTab === "all" || catalogTab === "networks") && (
                <div>
                  <div className="mb-1.5 text-[11px] font-bold uppercase text-emerald-400">
                    Network Boundaries
                  </div>
                  <div className="space-y-1.5">
                    {Object.entries(catalog.networks).map(([netName, net]) => (
                      <div
                        key={netName}
                        className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/80 px-2.5 py-1.5 text-[11px]"
                      >
                        <div className="min-w-0">
                          <div className="font-mono font-semibold text-slate-200">{netName}</div>
                          <div className="truncate text-[10px] text-slate-500">
                            {net.latency_ms}ms · {net.description}
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleInsertNetwork(netName)}
                          className="flex shrink-0 items-center gap-0.5 rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300 hover:bg-emerald-500 hover:text-slate-950"
                        >
                          <Plus className="h-3 w-3" />
                          <span>Insert</span>
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  );
};