import type { FC } from "react";
import { Handle, Position, type NodeProps } from "reactflow";
import type { CloudNodeViewData } from "../utils/dagreLayout";
import { CloudIcon } from "./CloudIcons";

export const CloudNode: FC<NodeProps<CloudNodeViewData>> = ({ data }) => {
  const isHorizontal = data.layoutDirection === "LR";
  const activeLatency = data.activePercentile === "p50" ? data.latency_p50 : data.latency_p95;
  const nodeFindings = data.findings ?? [];
  const hasCriticalFinding = nodeFindings.some((f) => f.severity === "critical");

  const borderClass = data.is_bottleneck
    ? "border-red-500 bg-slate-900 bottleneck-pulse"
    : data.is_active_in_flow
      ? "border-sky-500/70 bg-slate-900 shadow-lg shadow-sky-950/40"
      : "border-slate-700/80 bg-slate-900/75 opacity-75";

  return (
    <div
      className={`relative w-[256px] rounded-xl border-2 px-3 py-2.5 text-left transition-all ${borderClass}`}
    >
      <Handle
        type="target"
        position={isHorizontal ? Position.Left : Position.Top}
        className="!h-2.5 !w-2.5 !border-slate-950 !bg-sky-400"
      />

      {nodeFindings.length > 0 && (
        <span
          title={nodeFindings.map((f) => `[${f.rule_id}] ${f.message}`).join("\n")}
          className={`absolute -top-2.5 left-2 rounded-full border px-1.5 py-0.5 text-[9px] font-bold tracking-wider shadow ${
            hasCriticalFinding
              ? "border-red-400/60 bg-red-600 text-white"
              : "border-amber-400/60 bg-amber-500 text-slate-950"
          }`}
        >
          ⚠ {nodeFindings.length}
        </span>
      )}

      {data.is_bottleneck && (
        <span className="absolute -top-2.5 right-2 rounded-full bg-red-600 px-2 py-0.5 text-[10px] font-bold tracking-wider text-white shadow">
          BOTTLENECK
        </span>
      )}

      {!data.is_active_in_flow && !data.is_bottleneck && (
        <span className="absolute -top-2.5 right-2 rounded-full border border-slate-600 bg-slate-800 px-2 py-0.5 text-[9px] font-semibold tracking-wider text-slate-300">
          PROVISIONED
        </span>
      )}

      <div className="flex items-start gap-2.5">
        <CloudIcon icon={data.icon} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            <span className="truncate text-sm font-bold text-slate-100">{data.label}</span>
            {data.port !== null && data.port !== undefined && (
              <span className="shrink-0 rounded bg-indigo-500/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-indigo-300">
                :{data.port}
              </span>
            )}
            {data.replicas !== undefined && data.replicas > 1 && (
              <span className="shrink-0 rounded bg-purple-500/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-purple-300">
                ×{data.replicas}
              </span>
            )}
          </div>
          <div className="truncate text-[11px] font-medium text-slate-400">
            {data.provider !== "custom" ? `${data.provider.toUpperCase()} · ` : ""}
            {data.service}
          </div>
          <div className="truncate text-[10px] text-slate-500">
            {data.runtime ? `${data.runtime} · ` : ""}
            {data.specs}
            {data.storage_gb > 0 ? ` · ${data.storage_gb}GB` : ""}
          </div>
        </div>
      </div>

      <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-slate-800 pt-2">
        <span
          className={`rounded-md px-1.5 py-0.5 font-mono text-[11px] font-semibold ${
            data.monthly_cost > 0
              ? "bg-emerald-500/15 text-emerald-300"
              : "bg-slate-800 text-slate-400"
          }`}
        >
          {data.monthly_cost > 0 ? `+$${data.monthly_cost.toFixed(2)}/mo` : "$0.00/mo"}
        </span>

        <span
          className={`rounded-md px-1.5 py-0.5 font-mono text-[11px] font-semibold ${
            data.is_bottleneck
              ? "bg-red-500/20 text-red-300"
              : "bg-sky-500/15 text-sky-300"
          }`}
        >
          {activeLatency}ms {data.activePercentile}
        </span>
      </div>

      <Handle
        type="source"
        position={isHorizontal ? Position.Right : Position.Bottom}
        className="!h-2.5 !w-2.5 !border-slate-950 !bg-sky-400"
      />
    </div>
  );
};