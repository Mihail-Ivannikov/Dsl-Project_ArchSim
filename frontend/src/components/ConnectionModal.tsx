import { useState, type FC, type FormEvent } from "react";
import { Link2, X } from "lucide-react";
import type { CatalogResponse } from "../types/analysis";

export interface ConnectionModalProps {
  sourceNode: string;
  targetNode: string;
  catalog: CatalogResponse | null;
  activeFlow: string | null;
  onSubmit: (params: {
    source: string;
    target: string;
    network?: string;
    latency?: number;
    addStepToFlow?: string | null;
  }) => void;
  onClose: () => void;
}

export const ConnectionModal: FC<ConnectionModalProps> = ({
  sourceNode,
  targetNode,
  catalog,
  activeFlow,
  onSubmit,
  onClose,
}) => {
  const networks = catalog?.networks ? Object.keys(catalog.networks) : [];
  const [connType, setConnType] = useState<"network" | "latency">("network");
  const [selectedNetwork, setSelectedNetwork] = useState<string>(
    networks.includes("vpc-internal") ? "vpc-internal" : networks[0] || "vpc-internal"
  );
  const [customLatency, setCustomLatency] = useState<number>(10);
  const [addToFlow, setAddToFlow] = useState<boolean>(Boolean(activeFlow));

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (connType === "network") {
      onSubmit({
        source: sourceNode,
        target: targetNode,
        network: selectedNetwork,
        addStepToFlow: addToFlow ? activeFlow : null,
      });
    } else {
      onSubmit({
        source: sourceNode,
        target: targetNode,
        latency: Math.max(0, customLatency),
        addStepToFlow: addToFlow ? activeFlow : null,
      });
    }
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-5 text-slate-100 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-500/20 text-emerald-400">
              <Link2 className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-100">Connect Nodes</h3>
              <p className="font-mono text-[11px] text-slate-400">
                {sourceNode} <span className="text-sky-400">→</span> {targetNode}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4 text-xs">
          <div>
            <label className="mb-1 block font-semibold uppercase tracking-wider text-slate-400">
              Connection Type
            </label>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setConnType("network")}
                className={`rounded-lg border px-3 py-2 text-center font-semibold transition ${
                  connType === "network"
                    ? "border-sky-500 bg-sky-500/20 text-sky-200"
                    : "border-slate-700 bg-slate-950 text-slate-400 hover:border-slate-600"
                }`}
              >
                Catalog Network
              </button>
              <button
                type="button"
                onClick={() => setConnType("latency")}
                className={`rounded-lg border px-3 py-2 text-center font-semibold transition ${
                  connType === "latency"
                    ? "border-sky-500 bg-sky-500/20 text-sky-200"
                    : "border-slate-700 bg-slate-950 text-slate-400 hover:border-slate-600"
                }`}
              >
                Custom Latency (ms)
              </button>
            </div>
          </div>

          {connType === "network" ? (
            <div>
              <label className="mb-1 block font-semibold uppercase tracking-wider text-slate-400">
                Network Profile
              </label>
              <select
                value={selectedNetwork}
                onChange={(e) => setSelectedNetwork(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-slate-200 focus:border-sky-500 focus:outline-none"
              >
                {networks.map((netName) => {
                  const profile = catalog?.networks[netName];
                  return (
                    <option key={netName} value={netName}>
                      {netName} ({profile?.latency_ms ?? 0}ms) — {profile?.description ?? ""}
                    </option>
                  );
                })}
              </select>
            </div>
          ) : (
            <div>
              <label className="mb-1 block font-semibold uppercase tracking-wider text-slate-400">
                Network Latency (ms)
              </label>
              <input
                type="number"
                min="0"
                value={customLatency}
                onChange={(e) => setCustomLatency(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-slate-200 focus:border-sky-500 focus:outline-none"
              />
            </div>
          )}

          {activeFlow && (
            <label className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-slate-300">
              <input
                type="checkbox"
                checked={addToFlow}
                onChange={(e) => setAddToFlow(e.target.checked)}
                className="rounded border-slate-700 bg-slate-900 text-sky-500 focus:ring-0"
              />
              <span>
                Append step to active flow:{" "}
                <span className="font-mono font-semibold text-sky-400">{activeFlow}</span>
              </span>
            </label>
          )}

          <div className="flex justify-end gap-2 pt-2 border-t border-slate-800">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-700 px-3 py-1.5 font-medium text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-lg bg-sky-500 px-4 py-1.5 font-semibold text-slate-950 transition hover:bg-sky-400"
            >
              Create Connection
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};