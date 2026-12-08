import type { FC } from "react";
import { ArrowRight, CheckCircle2, GitCompare, PinOff, XCircle } from "lucide-react";
import type { CompareResponse, DiffStatus } from "../types/analysis";

interface ComparePanelProps {
  baselineName: string;
  comparison: CompareResponse | null;
  onUnpin: () => void;
}

function formatSignedUsd(value: number): string {
  if (value > 0) return `+$${value.toFixed(2)}`;
  if (value < 0) return `-$${Math.abs(value).toFixed(2)}`;
  return "$0.00";
}

function formatSignedInt(value: number, suffix: string): string {
  if (value > 0) return `+${value}${suffix}`;
  return `${value}${suffix}`;
}

function statusPillClass(status: DiffStatus): string {
  switch (status) {
    case "added":
      return "bg-emerald-500/20 text-emerald-300";
    case "removed":
      return "bg-red-500/20 text-red-300";
    case "modified":
      return "bg-amber-500/20 text-amber-300";
    default:
      return "bg-slate-800 text-slate-400";
  }
}

export const ComparePanel: FC<ComparePanelProps> = ({
  baselineName,
  comparison,
  onUnpin,
}) => {
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between rounded-xl border border-indigo-500/40 bg-indigo-950/40 px-3 py-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-indigo-300">
            <GitCompare className="h-3.5 w-3.5" />
            <span>Baseline Pinned</span>
          </div>
          <div className="truncate font-mono text-xs text-slate-200">{baselineName}.slaf</div>
        </div>
        <button
          type="button"
          onClick={onUnpin}
          className="flex shrink-0 items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] font-semibold text-slate-300 hover:border-red-500 hover:text-red-300"
        >
          <PinOff className="h-3 w-3" />
          <span>Unpin</span>
        </button>
      </div>

      {!comparison ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-center text-xs text-slate-400">
          Computing comparison deltas...
        </div>
      ) : (
        <>
          <div
            className={`flex items-center justify-between rounded-xl border px-3 py-2 text-xs font-bold ${
              comparison.is_regression
                ? "border-red-500/40 bg-red-500/10 text-red-200"
                : "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
            }`}
          >
            <span className="flex items-center gap-1.5">
              {comparison.is_regression ? (
                <XCircle className="h-4 w-4 text-red-400" />
              ) : (
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              )}
              <span>
                {comparison.is_regression ? "Regression Detected" : "No Regressions"}
              </span>
            </span>
            <span className="font-mono">{formatSignedUsd(comparison.delta_total_cost)}/mo</span>
          </div>

          <div className="grid grid-cols-2 gap-2 font-mono text-xs">
            <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-2.5">
              <div className="font-sans text-[10px] font-semibold uppercase text-slate-400">
                Monthly Cost
              </div>
              <div className="mt-1 text-slate-300">
                ${comparison.baseline_total_cost.toFixed(2)} → $
                {comparison.candidate_total_cost.toFixed(2)}
              </div>
              <div
                className={`mt-0.5 text-sm font-bold ${
                  comparison.delta_total_cost < 0
                    ? "text-emerald-400"
                    : comparison.delta_total_cost > 0
                      ? "text-amber-300"
                      : "text-slate-400"
                }`}
              >
                {formatSignedUsd(comparison.delta_total_cost)}/mo
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-2.5">
              <div className="font-sans text-[10px] font-semibold uppercase text-slate-400">
                Critical Risks
              </div>
              <div className="mt-1 text-slate-300">
                {comparison.baseline_critical_findings} → {comparison.candidate_critical_findings}
              </div>
              <div
                className={`mt-0.5 text-sm font-bold ${
                  comparison.delta_critical_findings < 0
                    ? "text-emerald-400"
                    : comparison.delta_critical_findings > 0
                      ? "text-red-400"
                      : "text-slate-400"
                }`}
              >
                {formatSignedInt(comparison.delta_critical_findings, " crit")}
              </div>
            </div>
          </div>

          {comparison.flows.map((flow) => (
            <div
              key={flow.flow_name}
              className="rounded-xl border border-slate-800 bg-slate-900/90 p-3 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate font-bold text-slate-100">{flow.flow_name}</span>
                <div className="flex shrink-0 items-center gap-1">
                  {flow.compliance_improved && (
                    <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 font-mono text-[9px] font-bold text-emerald-300">
                      IMPROVED
                    </span>
                  )}
                  {flow.compliance_regressed && (
                    <span className="rounded bg-red-500/20 px-1.5 py-0.5 font-mono text-[9px] font-bold text-red-300">
                      REGRESSED
                    </span>
                  )}
                  <span
                    className={`rounded px-1.5 py-0.5 font-mono text-[9px] font-bold uppercase ${statusPillClass(
                      flow.status
                    )}`}
                  >
                    {flow.status}
                  </span>
                </div>
              </div>

              {flow.status !== "added" && flow.status !== "removed" && (
                <div className="mt-2 space-y-1.5 font-mono text-[11px]">
                  {flow.delta_latency !== null && (
                    <div className="flex justify-between">
                      <span className="text-slate-400">Latency ({comparison.percentile})</span>
                      <span>
                        <span className="text-slate-300">
                          {flow.baseline_latency}ms → {flow.candidate_latency}ms
                        </span>{" "}
                        <span
                          className={
                            flow.delta_latency < 0
                              ? "font-bold text-emerald-400"
                              : flow.delta_latency > 0
                                ? "font-bold text-red-400"
                                : "text-slate-500"
                          }
                        >
                          ({formatSignedInt(flow.delta_latency, "ms")})
                        </span>
                      </span>
                    </div>
                  )}

                  {flow.delta_availability_pct !== null && (
                    <div className="flex justify-between">
                      <span className="text-slate-400">Availability</span>
                      <span>
                        <span className="text-slate-300">
                          {flow.candidate_availability_pct?.toFixed(3)}%
                        </span>{" "}
                        <span
                          className={
                            flow.delta_availability_pct > 0
                              ? "font-bold text-emerald-400"
                              : flow.delta_availability_pct < 0
                                ? "font-bold text-red-400"
                                : "text-slate-500"
                          }
                        >
                          ({flow.delta_availability_pct > 0 ? "+" : ""}
                          {flow.delta_availability_pct.toFixed(4)}%)
                        </span>
                      </span>
                    </div>
                  )}

                  {flow.baseline_bottleneck && flow.candidate_bottleneck && (
                    <div className="flex items-center justify-between rounded bg-slate-950/70 px-2 py-1 text-[10px]">
                      <span className="text-slate-400">Bottleneck</span>
                      <span className="flex items-center gap-1 text-slate-200">
                        <span>{flow.baseline_bottleneck.name}</span>
                        <ArrowRight className="h-3 w-3 text-sky-400" />
                        <span className={flow.bottleneck_shifted ? "font-bold text-amber-300" : ""}>
                          {flow.candidate_bottleneck.name}
                        </span>
                      </span>
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}

          {comparison.node_diffs.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-3">
              <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
                BOM Diff
              </div>
              <table className="w-full text-left font-mono text-[11px]">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="pb-1 font-semibold">Node</th>
                    <th className="pb-1 font-semibold">Status</th>
                    <th className="pb-1 text-right font-semibold">Delta</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {comparison.node_diffs.map((item) => (
                    <tr key={item.node_name}>
                      <td className="py-1.5 pr-2 font-semibold text-slate-200">
                        {item.node_name}
                        {item.delta_replicas !== 0 && (
                          <span className="ml-1 text-[9px] text-purple-300">
                            ({item.baseline_replicas}→{item.candidate_replicas})
                          </span>
                        )}
                      </td>
                      <td className="py-1.5 pr-2">
                        <span
                          className={`rounded px-1 py-0.5 text-[9px] font-bold uppercase ${statusPillClass(
                            item.status
                          )}`}
                        >
                          {item.status}
                        </span>
                      </td>
                      <td
                        className={`py-1.5 text-right font-semibold ${
                          item.delta_cost < 0
                            ? "text-emerald-400"
                            : item.delta_cost > 0
                              ? "text-amber-300"
                              : "text-slate-500"
                        }`}
                      >
                        {formatSignedUsd(item.delta_cost)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
};