import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type DragEvent,
  type FC,
} from "react";
import ReactFlow, {
  Background,
  Controls,
  ReactFlowProvider,
  useNodesInitialized,
  useReactFlow,
  type Connection,
} from "reactflow";
import "reactflow/dist/style.css";
import {
  ArrowDownUp,
  ArrowLeftRight,
  BookOpen,
  Layers,
  Link2,
  Maximize2,
  PanelLeftOpen,
  PanelRightOpen,
  Plus,
  RefreshCw,
  Sparkles,
  Workflow,
  X,
} from "lucide-react";
import type {
  CatalogResponse,
  GraphNodeData,
  GraphPayload,
  LayoutDirection,
  LintFinding,
  Percentile,
} from "../types/analysis";
import { buildLayoutedGraph } from "../utils/dagreLayout";
import { extractDeclaredNodeNames } from "../utils/slafHints";
import { CloudNode } from "./CloudNode";
import { ConnectionModal } from "./ConnectionModal";
import { FlowBuilderModal } from "./FlowBuilderModal";
import { PropertyInspector } from "./PropertyInspector";

const nodeTypes = { cloudNode: CloudNode };

interface ArchitectureCanvasProps {
  source: string;
  graph: GraphPayload | null;
  percentile: Percentile;
  direction: LayoutDirection;
  layoutEpoch: number;
  isStale: boolean;
  catalog: CatalogResponse | null;
  findings?: LintFinding[];
  leftOpen: boolean;
  rightOpen: boolean;
  activeFlow: string | null;
  userPositions: Record<string, { x: number; y: number }>;
  onNodePositionChange: (id: string, pos: { x: number; y: number }) => void;
  onResetLayout: () => void;
  onToggleLeft: () => void;
  onToggleRight: () => void;
  onToggleDirection: () => void;
  onDropService: (data: {
    provider: string;
    service: string;
    category: string;
    x: number;
    y: number;
  }) => void;
  onConnectEdge: (params: {
    source: string;
    target: string;
    network?: string;
    latency?: number;
    addStepToFlow?: string | null;
  }) => void;
  onUpdateNodeAttr: (nodeName: string, attr: string, value: string | number | null) => void;
  onRenameNode: (oldName: string, newName: string) => void;
  onDeleteNode: (nodeName: string) => void;
  onUpdateEdge: (
    source: string,
    target: string,
    network: string | null,
    latency: number | null
  ) => void;
  onDeleteEdge: (source: string, target: string) => void;
  onCreateFlow: (params: {
    name: string;
    maxLatency?: number | null;
    maxBudget?: number | null;
    steps: Array<{ source: string; target: string }>;
  }) => void;
  onInsertSnippet?: (snippet: string) => void;
  onLoadStarterPreset: () => void;
}

// DELETE THIS UNUSED FUNCTION:

const ArchitectureCanvasInner: FC<ArchitectureCanvasProps> = ({
  source,
  graph,
  percentile,
  direction,
  layoutEpoch,
  isStale,
  catalog,
  findings = [],
  leftOpen,
  rightOpen,
  activeFlow,
  userPositions,
  onNodePositionChange,
  onResetLayout,
  onToggleLeft,
  onToggleRight,
  onToggleDirection,
  onDropService,
  onConnectEdge,
  onUpdateNodeAttr,
  onRenameNode,
  onDeleteNode,
  onUpdateEdge,
  onDeleteEdge,
  onCreateFlow,
  onLoadStarterPreset,
}) => {
  const { fitView, screenToFlowPosition } = useReactFlow();
  const nodesInitialized = useNodesInitialized();

  const [showCatalog, setShowCatalog] = useState(false);
  const [catalogTab, setCatalogTab] = useState<"all" | "aws" | "azure" | "gcp" | "networks">("all");
  const [manualFitCount, setManualFitCount] = useState(0);

  const [selectedElement, setSelectedElement] = useState<{
    type: "node" | "edge";
    id: string;
  } | null>(null);
  const [pendingConnection, setPendingConnection] = useState<{
    source: string;
    target: string;
  } | null>(null);
  const [showFlowBuilder, setShowFlowBuilder] = useState(false);

  const declaredNodeNames = useMemo(() => extractDeclaredNodeNames(source), [source]);
  const [connSource, setConnSource] = useState<string>("");
  const [connTarget, setConnTarget] = useState<string>("");

  useEffect(() => {
    if (declaredNodeNames.length >= 1 && !declaredNodeNames.includes(connSource)) {
      setConnSource(declaredNodeNames[0]);
    }
    if (declaredNodeNames.length >= 2 && !declaredNodeNames.includes(connTarget)) {
      setConnTarget(declaredNodeNames[1]);
    } else if (declaredNodeNames.length === 1 && !declaredNodeNames.includes(connTarget)) {
      setConnTarget(declaredNodeNames[0]);
    }
  }, [declaredNodeNames, connSource, connTarget]);

  const { nodes, edges } = useMemo(() => {
    if (!graph) return { nodes: [], edges: [] };
    const base = buildLayoutedGraph(graph.nodes, graph.edges, direction, percentile);
    const overriddenNodes = base.nodes.map((n) => {
      const customPos = userPositions[n.id];
      if (customPos) {
        return { ...n, position: customPos };
      }
      return n;
    });
    return { nodes: overriddenNodes, edges: base.edges };
  }, [graph, direction, percentile, findings, userPositions]);

  const fitTrigger = useMemo(() => {
    const ids = nodes.map((n) => n.id).join(",");
    return `${direction}:${layoutEpoch}:${manualFitCount}:${ids}`;
  }, [direction, layoutEpoch, manualFitCount, nodes]);

  useEffect(() => {
    if (!nodesInitialized || nodes.length === 0) return;
    const timer = window.setTimeout(() => {
      fitView({ padding: 0.18, duration: 220 });
    }, 40);
    return () => window.clearTimeout(timer);
  }, [nodesInitialized, fitTrigger, fitView, nodes.length]);

  const selectedNodeData: GraphNodeData | null = useMemo(() => {
    if (selectedElement?.type !== "node" || !graph) return null;
    const found = graph.nodes.find((n) => n.id === selectedElement.id);
    return found ? found.data : null;
  }, [selectedElement, graph]);

  const selectedEdgeData = useMemo(() => {
    if (selectedElement?.type !== "edge" || !graph) return null;
    const found = graph.edges.find((e) => e.id === selectedElement.id);
    if (!found) return null;
    return {
      network: found.data.network,
      latency_ms: found.data.latency_ms,
      source: found.source,
      target: found.target,
    };
  }, [selectedElement, graph]);

  const handleDragOver = useCallback((event: DragEvent) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
  }, []);

  const handleDrop = useCallback(
    (event: DragEvent) => {
      event.preventDefault();
      const raw = event.dataTransfer.getData("application/archsim-service");
      if (!raw) return;

      try {
        const payload = JSON.parse(raw) as {
          provider: string;
          service: string;
          category: string;
        };

        const position = screenToFlowPosition({
          x: event.clientX,
          y: event.clientY,
        });

        onDropService({
          provider: payload.provider,
          service: payload.service,
          category: payload.category,
          x: position.x,
          y: position.y,
        });
      } catch {
        // Ignore invalid drop payloads
      }
    },
    [screenToFlowPosition, onDropService]
  );

  const handleConnect = useCallback((params: Connection) => {
    if (params.source && params.target && params.source !== params.target) {
      setPendingConnection({ source: params.source, target: params.target });
    }
  }, []);

  return (
    <section
      onDragOver={handleDragOver}
      onDrop={handleDrop}
      className="relative flex h-full min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-slate-950"
    >
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/95 px-3 py-2">
        <div className="flex items-center gap-2 whitespace-nowrap text-xs font-semibold uppercase tracking-wider text-slate-300">
          {!leftOpen && (
            <button
              type="button"
              onClick={onToggleLeft}
              title="Show DSL Editor"
              className="flex items-center gap-1 rounded-md border border-sky-500/50 bg-sky-500/15 px-2 py-0.5 text-[11px] font-semibold normal-case text-sky-300 hover:bg-sky-500 hover:text-slate-950"
            >
              <PanelLeftOpen className="h-3.5 w-3.5" />
              <span>Editor</span>
            </button>
          )}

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
            onClick={onResetLayout}
            title="Re-run Dagre Auto Layout"
            className="flex items-center gap-1 whitespace-nowrap rounded-md border border-slate-700 bg-slate-800 px-2 py-1 text-xs font-medium text-slate-200 hover:border-sky-500 hover:text-white"
          >
            <RefreshCw className="h-3.5 w-3.5 text-slate-400" />
            <span>Re-Layout</span>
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
            onClick={() => setShowFlowBuilder(true)}
            className="flex items-center gap-1 whitespace-nowrap rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-emerald-500 hover:text-white"
          >
            <Workflow className="h-3.5 w-3.5 text-emerald-400" />
            <span>+ Flow</span>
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

          {!rightOpen && (
            <button
              type="button"
              onClick={onToggleRight}
              title="Show Metrics Dashboard"
              className="flex items-center gap-1 rounded-md border border-emerald-500/50 bg-emerald-500/15 px-2 py-1 text-xs font-semibold text-emerald-300 hover:bg-emerald-500 hover:text-slate-950"
            >
              <PanelRightOpen className="h-3.5 w-3.5" />
              <span>Metrics</span>
            </button>
          )}
        </div>
      </div>

      <div className="relative min-h-0 flex-1">
        {nodes.length === 0 ? (
          <div className="flex h-full items-center justify-center p-6">
            <div className="max-w-md rounded-2xl border border-slate-800 bg-slate-900/80 p-6 text-center shadow-xl">
              <Sparkles className="mx-auto h-8 w-8 text-sky-400" />
              <h2 className="mt-3 text-sm font-bold text-slate-100">
                Blank Architecture Workspace
              </h2>
              <p className="mt-1.5 text-xs text-slate-400">
                Drag and drop cloud services directly from the Catalog, or pick a starter below:
              </p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowCatalog(true)}
                  className="rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-1.5 text-xs font-semibold text-sky-300 hover:bg-sky-500 hover:text-slate-950"
                >
                  Open Palette (Drag & Drop)
                </button>
                <button
                  type="button"
                  onClick={onLoadStarterPreset}
                  className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-slate-500"
                >
                  Load AWS Example
                </button>
              </div>
            </div>
          </div>
        ) : (
          <ReactFlow
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            fitView
            fitViewOptions={{ padding: 0.18 }}
            minZoom={0.2}
            maxZoom={1.75}
            onNodeDragStop={(_event, node) => onNodePositionChange(node.id, node.position)}
            onNodeClick={(_event, node) => setSelectedElement({ type: "node", id: node.id })}
            onEdgeClick={(_event, edge) => setSelectedElement({ type: "edge", id: edge.id })}
            onPaneClick={() => setSelectedElement(null)}
            onConnect={handleConnect}
            proOptions={{ hideAttribution: true }}
          >
            <Background color="#1e293b" gap={20} size={1} />
            <Controls className="!border-slate-700 !bg-slate-900 !fill-slate-200" />
          </ReactFlow>
        )}

        <PropertyInspector
          selectedElement={selectedElement}
          nodeData={selectedNodeData}
          edgeData={selectedEdgeData}
          catalog={catalog}
          onUpdateNodeAttr={(attr: string, val: string | number | null) => {
            if (selectedElement?.type === "node") {
              onUpdateNodeAttr(selectedElement.id, attr, val);
            }
          }}
          onRenameNode={(oldN: string, newN: string) => {
            onRenameNode(oldN, newN);
            setSelectedElement({ type: "node", id: newN });
          }}
          onDeleteNode={(name: string) => {
            onDeleteNode(name);
            setSelectedElement(null);
          }}
          onUpdateEdge={(net: string | null, lat: number | null) => {
            if (selectedEdgeData) {
              onUpdateEdge(selectedEdgeData.source, selectedEdgeData.target, net, lat);
            }
          }}
          onDeleteEdge={(src: string, tgt: string) => {
            onDeleteEdge(src, tgt);
            setSelectedElement(null);
          }}
          onClose={() => setSelectedElement(null)}
        />

        {pendingConnection && (
          <ConnectionModal
            sourceNode={pendingConnection.source}
            targetNode={pendingConnection.target}
            catalog={catalog}
            activeFlow={activeFlow}
            onSubmit={onConnectEdge}
            onClose={() => setPendingConnection(null)}
          />
        )}

        {showFlowBuilder && (
          <FlowBuilderModal
            declaredNodeNames={declaredNodeNames}
            onSubmit={onCreateFlow}
            onClose={() => setShowFlowBuilder(false)}
          />
        )}

        {showCatalog && catalog && (
          <div className="absolute right-3 top-3 z-20 flex max-h-[88%] w-80 flex-col rounded-xl border border-slate-700 bg-slate-900/95 shadow-2xl backdrop-blur">
            <div className="flex shrink-0 items-center justify-between border-b border-slate-800 px-3 py-2">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-200">
                Service Palette (Drag & Drop)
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
              {(["all", "aws", "azure", "gcp", "networks"] as const).map((tab) => (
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
                          draggable
                          onDragStart={(e) => {
                            e.dataTransfer.setData(
                              "application/archsim-service",
                              JSON.stringify({
                                provider,
                                service: svcName,
                                category: profile.category,
                              })
                            );
                            e.dataTransfer.effectAllowed = "copy";
                          }}
                          className="cursor-grab rounded-lg border border-slate-800 bg-slate-950/80 px-2.5 py-2 text-[11px] hover:border-sky-500/60 active:cursor-grabbing"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <div className="truncate font-mono font-semibold text-slate-100">
                                {svcName}
                              </div>
                              <div className="text-[10px] text-slate-500">{profile.specs}</div>
                            </div>
                            <span className="rounded bg-slate-800 px-1 py-0.5 font-mono text-[9px] text-slate-400">
                              drag
                            </span>
                          </div>
                          <div className="mt-1 flex items-center justify-between font-mono text-[10px]">
                            <span className="text-emerald-300">
                              ${profile.monthly_base_cost.toFixed(2)}/mo
                            </span>
                            <span className="text-purple-300">
                              {profile.availability_pct}% SLA
                            </span>
                            <span className="text-slate-400">p95 {profile.base_latency_p95}ms</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}

              {(catalogTab === "all" || catalogTab === "networks") && (
                <div>
                  <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold uppercase text-emerald-400">
                    <Link2 className="h-3.5 w-3.5" />
                    <span>Connect Declared Nodes</span>
                  </div>

                  {declaredNodeNames.length < 2 ? (
                    <div className="mb-2 rounded-lg border border-slate-800 bg-slate-950/70 p-2 text-[11px] text-slate-400">
                      Drag or declare at least 2 nodes first to create a valid connection.
                    </div>
                  ) : (
                    <div className="mb-2 grid grid-cols-[1fr_auto_1fr] items-center gap-1 rounded-lg border border-slate-800 bg-slate-950 p-2 text-[11px]">
                      <select
                        aria-label="Source Node"
                        value={connSource}
                        onChange={(e) => setConnSource(e.target.value)}
                        className="min-w-0 rounded border border-slate-700 bg-slate-900 px-1.5 py-1 font-mono text-slate-200"
                      >
                        {declaredNodeNames.map((name) => (
                          <option key={name} value={name}>
                            {name}
                          </option>
                        ))}
                      </select>
                      <span className="font-mono text-slate-400">→</span>
                      <select
                        aria-label="Target Node"
                        value={connTarget}
                        onChange={(e) => setConnTarget(e.target.value)}
                        className="min-w-0 rounded border border-slate-700 bg-slate-900 px-1.5 py-1 font-mono text-slate-200"
                      >
                        {declaredNodeNames.map((name) => (
                          <option key={name} value={name}>
                            {name}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  <div className="space-y-1.5">
                    {Object.entries(catalog.networks).map(([netName, net]) => (
                      <div
                        key={netName}
                        className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/80 px-2.5 py-1.5 text-[11px]"
                      >
                        <div className="min-w-0">
                          <div className="font-mono font-semibold text-slate-200">{netName}</div>
                          <div className="truncate text-[10px] text-slate-500">
                            {net.latency_ms}ms · ${net.egress_cost_per_gb}/GB · {net.description}
                          </div>
                        </div>
                        <button
                          type="button"
                          disabled={declaredNodeNames.length < 2 || !connSource || !connTarget || connSource === connTarget}
                          onClick={() =>
                            onConnectEdge({
                              source: connSource,
                              target: connTarget,
                              network: netName,
                              addStepToFlow: activeFlow,
                            })
                          }
                          className="flex shrink-0 items-center gap-0.5 rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300 hover:bg-emerald-500 hover:text-slate-950 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                          <Plus className="h-3 w-3" />
                          <span>Connect</span>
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

export const ArchitectureCanvas: FC<ArchitectureCanvasProps> = (props) => (
  <ReactFlowProvider>
    <ArchitectureCanvasInner {...props} />
  </ReactFlowProvider>
);