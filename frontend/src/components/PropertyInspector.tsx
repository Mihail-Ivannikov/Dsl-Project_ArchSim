import { useEffect, useState, type FC } from "react";
import { Layers, Network, Trash2, X } from "lucide-react";
import type { CatalogResponse, GraphNodeData } from "../types/analysis";

export interface PropertyInspectorProps {
  selectedElement: { type: "node" | "edge"; id: string } | null;
  nodeData: GraphNodeData | null;
  edgeData: {
    network: string | null;
    latency_ms: number;
    source: string;
    target: string;
  } | null;
  catalog: CatalogResponse | null;
  onUpdateNodeAttr: (attr: string, val: string | number | null) => void;
  onRenameNode: (oldName: string, newName: string) => void;
  onDeleteNode: (name: string) => void;
  onUpdateEdge: (network: string | null, latency: number | null) => void;
  onDeleteEdge: (source: string, target: string) => void;
  onClose: () => void;
}

export const PropertyInspector: FC<PropertyInspectorProps> = ({
  selectedElement,
  nodeData,
  edgeData,
  catalog,
  onUpdateNodeAttr,
  onRenameNode,
  onDeleteNode,
  onUpdateEdge,
  onDeleteEdge,
  onClose,
}) => {
  const [nodeName, setNodeName] = useState("");
  const [port, setPort] = useState<string>("");
  const [storageGb, setStorageGb] = useState<string>("");
  const [costOverride, setCostOverride] = useState<string>("");
  const [latencyOverride, setLatencyOverride] = useState<string>("");

  useEffect(() => {
    if (selectedElement?.type === "node" && nodeData) {
      setNodeName(selectedElement.id);
      setPort(nodeData.port !== null && nodeData.port !== undefined ? String(nodeData.port) : "");
      setStorageGb(nodeData.storage_gb ? String(nodeData.storage_gb) : "");
      setCostOverride(nodeData.is_cost_override && nodeData.monthly_cost ? String(nodeData.monthly_cost) : "");
      setLatencyOverride(
        nodeData.latency_p95 && !nodeData.provider ? String(nodeData.latency_p95) : ""
      );
    }
  }, [selectedElement, nodeData]);

  if (!selectedElement) return null;

  return (
    <div className="absolute bottom-4 left-4 z-20 w-80 max-h-[85%] overflow-y-auto rounded-xl border border-slate-700 bg-slate-900/95 p-3.5 shadow-2xl backdrop-blur text-xs">
      <div className="flex items-center justify-between border-b border-slate-800 pb-2">
        <div className="flex items-center gap-1.5 font-bold uppercase tracking-wider text-slate-200">
          {selectedElement.type === "node" ? (
            <>
              <Layers className="h-4 w-4 text-sky-400" />
              <span>Node Inspector</span>
            </>
          ) : (
            <>
              <Network className="h-4 w-4 text-emerald-400" />
              <span>Connection Inspector</span>
            </>
          )}
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded p-0.5 text-slate-400 hover:bg-slate-800 hover:text-white"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {selectedElement.type === "node" && nodeData && (
        <div className="mt-3 space-y-3">
          <div>
            <label className="mb-1 block font-semibold text-slate-400">Node Identifier</label>
            <input
              type="text"
              value={nodeName}
              onChange={(e) => setNodeName(e.target.value)}
              onBlur={() => {
                const trimmed = nodeName.trim().replace(/[^a-zA-Z0-9_]+/g, "_");
                if (trimmed && trimmed !== selectedElement.id) {
                  onRenameNode(selectedElement.id, trimmed);
                } else {
                  setNodeName(selectedElement.id);
                }
              }}
              className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-slate-100 focus:border-sky-500 focus:outline-none"
            />
          </div>

          {nodeData.provider && catalog?.providers[nodeData.provider] && (
            <div>
              <label className="mb-1 block font-semibold text-slate-400">Service Tier</label>
              <select
                value={nodeData.service}
                onChange={(e) => onUpdateNodeAttr("service", e.target.value)}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-slate-200 focus:border-sky-500 focus:outline-none"
              >
                {Object.keys(catalog.providers[nodeData.provider]).map((svc) => (
                  <option key={svc} value={svc}>
                    {svc}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="mb-1 block font-semibold text-slate-400">TCP/UDP Port</label>
              <input
                type="number"
                placeholder="none"
                value={port}
                onChange={(e) => setPort(e.target.value)}
                onBlur={() => {
                  const val = port.trim() ? Number(port) : null;
                  onUpdateNodeAttr("port", val);
                }}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-slate-100 focus:border-sky-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-400">Storage (GB)</label>
              <input
                type="number"
                placeholder="0"
                value={storageGb}
                onChange={(e) => setStorageGb(e.target.value)}
                onBlur={() => {
                  const val = storageGb.trim() ? Number(storageGb) : null;
                  onUpdateNodeAttr("storage", val);
                }}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-slate-100 focus:border-sky-500 focus:outline-none"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="mb-1 block font-semibold text-slate-400">Cost ($/mo)</label>
              <input
                type="number"
                step="0.01"
                placeholder="catalog"
                value={costOverride}
                onChange={(e) => setCostOverride(e.target.value)}
                onBlur={() => {
                  const val = costOverride.trim() ? Number(costOverride) : null;
                  onUpdateNodeAttr("cost", val);
                }}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-slate-100 focus:border-sky-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-400">Latency (ms)</label>
              <input
                type="number"
                placeholder="catalog"
                value={latencyOverride}
                onChange={(e) => setLatencyOverride(e.target.value)}
                onBlur={() => {
                  const val = latencyOverride.trim() ? Number(latencyOverride) : null;
                  onUpdateNodeAttr("latency", val);
                }}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-slate-100 focus:border-sky-500 focus:outline-none"
              />
            </div>
          </div>

          <div className="pt-2">
            <button
              type="button"
              onClick={() => onDeleteNode(selectedElement.id)}
              className="flex w-full items-center justify-center gap-1.5 rounded border border-red-800 bg-red-950/60 py-1.5 font-semibold text-red-300 hover:bg-red-900/60 hover:text-white"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Delete Node (Cascade)</span>
            </button>
          </div>
        </div>
      )}

      {selectedElement.type === "edge" && edgeData && (
        <div className="mt-3 space-y-3">
          <div className="font-mono text-[11px] text-slate-300">
            {edgeData.source} <span className="text-sky-400">→</span> {edgeData.target}
          </div>

          <div>
            <label className="mb-1 block font-semibold text-slate-400">Network Profile</label>
            <select
              value={edgeData.network ?? "custom"}
              onChange={(e) => {
                if (e.target.value === "custom") {
                  onUpdateEdge(null, edgeData.latency_ms || 10);
                } else {
                  onUpdateEdge(e.target.value, null);
                }
              }}
              className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-slate-200 focus:border-sky-500 focus:outline-none"
            >
              {catalog?.networks &&
                Object.keys(catalog.networks).map((net) => (
                  <option key={net} value={net}>
                    {net} ({catalog.networks[net].latency_ms}ms)
                  </option>
                ))}
              <option value="custom">Custom Fixed Latency (ms)</option>
            </select>
          </div>

          {!edgeData.network && (
            <div>
              <label className="mb-1 block font-semibold text-slate-400">Latency (ms)</label>
              <input
                type="number"
                min="0"
                value={edgeData.latency_ms}
                onChange={(e) => onUpdateEdge(null, Number(e.target.value))}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-slate-100 focus:border-sky-500 focus:outline-none"
              />
            </div>
          )}

          <div className="pt-2">
            <button
              type="button"
              onClick={() => onDeleteEdge(edgeData.source, edgeData.target)}
              className="flex w-full items-center justify-center gap-1.5 rounded border border-red-800 bg-red-950/60 py-1.5 font-semibold text-red-300 hover:bg-red-900/60 hover:text-white"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Delete Connection</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
};