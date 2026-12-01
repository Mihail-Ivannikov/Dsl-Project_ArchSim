import { useEffect, useMemo, useState, type FC } from "react";
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
} from "reactflow";
import "reactflow/dist/style.css";
import { ArrowDownUp, ArrowLeftRight, BookOpen, Layers, X } from "lucide-react";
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
  isStale: boolean;
  catalog: CatalogResponse | null;
  onToggleDirection: () => void;
}

interface CanvasViewportProps {
  nodes: Node<CloudNodeViewData>[];
  edges: Edge[];
  fitTrigger: string;
}

const CanvasViewport: FC<CanvasViewportProps> = ({ nodes, edges, fitTrigger }) => {
  const { fitView } = useReactFlow();

  useEffect(() => {
    if (nodes.length > 0) {
      const id = window.requestAnimationFrame(() => {
        fitView({ padding: 0.22, duration: 220 });
      });
      return () => window.cancelAnimationFrame(id);
    }
    return undefined;
  }, [fitTrigger, fitView, nodes.length]);

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      nodeTypes={nodeTypes}
      fitView
      minZoom={0.25}
      maxZoom={1.75}
      proOptions={{ hideAttribution: true }}
    >
      <Background color="#1e293b" gap={20} size={1} />
      <Controls className="!border-slate-700 !bg-slate-900 !fill-slate-200" />
      <MiniMap
        nodeColor={(node) => {
          const data = node.data as CloudNodeViewData | undefined;
          if (data?.is_bottleneck) return "#ef4444";
          if (data?.is_active_in_flow) return "#38bdf8";
          return "#475569";
        }}
        maskColor="rgba(2, 6, 23, 0.75)"
        className="!border !border-slate-700 !bg-slate-900"
      />
    </ReactFlow>
  );
};

export const ArchitectureCanvas: FC<ArchitectureCanvasProps> = ({
  graph,
  percentile,
  direction,
  isStale,
  catalog,
  onToggleDirection,
}) => {
  const [showCatalog, setShowCatalog] = useState(false);

  const { nodes, edges } = useMemo(() => {
    if (!graph) {
      return { nodes: [], edges: [] };
    }
    return buildLayoutedGraph(graph.nodes, graph.edges, direction, percentile);
  }, [graph, direction, percentile]);

  const fitTrigger = useMemo(() => {
    const ids = nodes.map((n) => n.id).join(",");
    return `${direction}:${ids}`;
  }, [direction, nodes]);

  return (
    <section className="relative flex h-full flex-col bg-slate-950">
      <div className="flex items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/90 px-3 py-2">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
          <Layers className="h-4 w-4 text-sky-400" />
          <span>Topology Canvas</span>
          {isStale && (
            <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold normal-case text-amber-300">
              Showing last valid model
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onToggleDirection}
            className="flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-sky-500 hover:text-white"
          >
            {direction === "LR" ? (
              <>
                <ArrowLeftRight className="h-3.5 w-3.5 text-sky-400" />
                <span>Horizontal (LR)</span>
              </>
            ) : (
              <>
                <ArrowDownUp className="h-3.5 w-3.5 text-sky-400" />
                <span>Vertical (TB)</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={() => setShowCatalog((prev) => !prev)}
            className="flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-sky-500 hover:text-white"
          >
            <BookOpen className="h-3.5 w-3.5 text-emerald-400" />
            <span>Catalog</span>
          </button>
        </div>
      </div>

      <div className="relative min-h-0 flex-1">
        {nodes.length === 0 ? (
          <div className="flex h-full items-center justify-center text-sm text-slate-500">
            Declare nodes or components in the DSL editor to visualize your architecture.
          </div>
        ) : (
          <ReactFlowProvider>
            <CanvasViewport nodes={nodes} edges={edges} fitTrigger={fitTrigger} />
          </ReactFlowProvider>
        )}

        {showCatalog && catalog && (
          <div className="absolute right-3 top-3 z-20 max-h-[82%] w-80 overflow-y-auto rounded-xl border border-slate-700 bg-slate-900/95 p-3 shadow-2xl backdrop-blur">
            <div className="mb-2 flex items-center justify-between border-b border-slate-800 pb-2">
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

            {Object.entries(catalog.providers).map(([provider, services]) => (
              <div key={provider} className="mb-3">
                <div className="mb-1 text-[11px] font-bold uppercase text-sky-400">
                  {provider}
                </div>
                <div className="space-y-1">
                  {Object.entries(services).map(([svcName, profile]) => (
                    <div
                      key={svcName}
                      className="rounded-md border border-slate-800 bg-slate-950/70 px-2 py-1.5 text-[11px]"
                    >
                      <div className="font-mono font-semibold text-slate-200">{svcName}</div>
                      <div className="flex justify-between text-slate-400">
                        <span>
                          ${profile.monthly_base_cost.toFixed(2)}/mo
                          {profile.storage_cost_per_gb > 0
                            ? ` + $${profile.storage_cost_per_gb}/GB`
                            : ""}
                        </span>
                        <span>
                          {profile.base_latency_p50}/{profile.base_latency_p95}ms
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}

            <div>
              <div className="mb-1 text-[11px] font-bold uppercase text-emerald-400">
                Networks
              </div>
              <div className="space-y-1">
                {Object.entries(catalog.networks).map(([netName, net]) => (
                  <div
                    key={netName}
                    className="flex justify-between rounded-md border border-slate-800 bg-slate-950/70 px-2 py-1 text-[11px]"
                  >
                    <span className="font-mono text-slate-200">{netName}</span>
                    <span className="text-sky-300">{net.latency_ms}ms</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </section>
  );
};