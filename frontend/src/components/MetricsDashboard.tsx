import { useEffect, useState, type FC, type ReactElement } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  DollarSign,
  Flame,
  PanelRightClose,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { ComparePanel } from "./ComparePanel";
import type { AnalyzeResponse, FlowResult, Percentile, CompareResponse } from "../types/analysis";

interface MetricsDashboardProps {
  analysis: AnalyzeResponse | null;
  availableFlows: string[];
  selectedFlow: string | null;
  percentile: Percentile;
  pinnedBaselineName?: string | null;
  comparison?: CompareResponse | null;
  onUnpinBaseline?: () => void;
  onSelectFlow: (flowName: string | null) => void;
  onSelectPercentile: (percentile: Percentile) => void;
  onCollapse: () => void;
}

interface GaugeProps {
  label: string;
  currentText: string;
  limitText: string;
  ratio: number;
  passed: boolean;
  deltaText: string | null;
  subText: string;
  icon: ReactElement;
  higherIsBetter?: boolean;
}

const MetricGauge: FC<GaugeProps> = ({
  label,
  currentText,
  limitText,
  ratio,
  passed,
  deltaText,
  subText,
  icon,
  higherIsBetter = false,
}) => {
  const clampedPct = Math.min(100, Math.max(0, Math.round(ratio * 100)));
  const barColor = !passed
    ? "bg-red-500"
    : higherIsBetter
      ? "bg-emerald-500"
      : ratio >= 0.8
        ? "bg-amber-400"
        : "bg-emerald-500";

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-300">
          {icon}
          <span>{label}</span>
        </div>
        <span
          className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
            passed ? "bg-emerald-500/15 text-emerald-300" : "bg-red-500/20 text-red-300"
          }`}
        >
          {passed ? "PASS" : "FAIL"}
        </span>
      </div>

      <div className="mt-2 flex items-baseline justify-between font-mono">
        <span className="text-lg font-bold text-slate-100">{currentText}</span>
        <span className="text-xs text-slate-400">/ {limitText}</span>
      </div>

      <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-800">
        <div
          className={`h-full rounded-full transition-all duration-300 ${barColor}`}
          style={{ width: `${clampedPct}%` }}
        />
      </div>

      <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-400">
        <span>{subText}</span>
        {deltaText ? <span className="font-semibold text-red-400">{deltaText}</span> : null}
      </div>
    </div>
  );
};

export const MetricsDashboard: FC<MetricsDashboardProps> = ({
  analysis,
  availableFlows,
  selectedFlow,
  percentile,
  onSelectFlow,
  onSelectPercentile,
  onCollapse,
  pinnedBaselineName,
  comparison,
  onUnpinBaseline,
}) => {
  const activeFlow: FlowResult | null = analysis && analysis.flows.length > 0 ? analysis.flows[0] : null;
  const flowOptions =
    availableFlows.length > 0
      ? availableFlows
      : analysis?.flows.map((f) => f.flow_name) ?? [];

  const activeColdMiss = activeFlow
    ? activeFlow.evaluated_percentile === "p50"
      ? activeFlow.cold_miss_latency_p50
      : activeFlow.cold_miss_latency_p95
    : 0;

  const [activeTab, setActiveTab] = useState<"metrics" | "compare">("metrics");

  useEffect(() => {
    if (!pinnedBaselineName) {
      setActiveTab("metrics");
    }
  }, [pinnedBaselineName]);

  const findings = analysis?.findings ?? [];
  const criticalCount = findings.filter((f) => f.severity === "critical").length;
  const warningCount = findings.filter((f) => f.severity === "warning").length;

  let cumulative = 0;

  return (
    <aside className="flex h-full min-h-0 w-[340px] shrink-0 flex-col overflow-hidden border-l border-slate-800 bg-slate-950 xl:w-[370px]">
      <div className="flex shrink-0 items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/95 px-3 py-2">
        <div className="flex items-center gap-1.5 whitespace-nowrap text-xs font-semibold uppercase tracking-wider text-slate-300">
          <Activity className="h-4 w-4 text-emerald-400" />
          <span>Metrics</span>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          <div className="flex rounded-md border border-slate-700 bg-slate-800 p-0.5 text-xs font-semibold">
            {(["p50", "p95"] as const).map((pct) => (
              <button
                key={pct}
                type="button"
                onClick={() => onSelectPercentile(pct)}
                className={`rounded px-2 py-0.5 uppercase transition ${
                  percentile === pct
                    ? "bg-sky-500 text-slate-950"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                {pct}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={onCollapse}
            title="Hide Metrics Panel"
            aria-label="Hide Metrics Panel"
            className="rounded-md border border-slate-700 bg-slate-800 p-1 text-slate-300 hover:border-sky-500 hover:text-white"
          >
            <PanelRightClose className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3">
        
        {pinnedBaselineName && (
          <div className="grid grid-cols-2 gap-1 rounded-lg border border-slate-800 bg-slate-900 p-1 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setActiveTab("metrics")}
              className={`rounded-md py-1 transition ${
                activeTab === "metrics"
                  ? "bg-sky-500 text-slate-950"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Metrics
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("compare")}
              className={`rounded-md py-1 transition ${
                activeTab === "compare"
                  ? "bg-indigo-500 text-white"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Compare{" "}
              {comparison ? (
                <span className="ml-1 font-mono text-[10px]">
                  ({comparison.delta_total_cost >= 0 ? "+" : "-"}$
                  {Math.abs(comparison.delta_total_cost).toFixed(2)})
                </span>
              ) : null}
            </button>
          </div>
        )}

        {activeTab === "compare" && pinnedBaselineName && onUnpinBaseline ? (
          <ComparePanel
            baselineName={pinnedBaselineName}
            comparison={comparison ?? null}
            onUnpin={onUnpinBaseline}
          />
        ) : !analysis ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-center text-xs text-slate-400">
            Waiting for valid architecture analysis...
          </div>
        ) : (
          <>
            <div
              className={`flex items-center justify-between rounded-xl border px-3 py-2.5 ${
                analysis.is_compliant
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                  : "border-red-500/40 bg-red-500/10 text-red-200"
              }`}
            >
              <div className="flex items-center gap-2 text-xs font-bold">
                {analysis.is_compliant ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                ) : (
                  <XCircle className="h-4 w-4 text-red-400" />
                )}
                <span>
                  {analysis.is_compliant
                    ? "All Declared Contracts Passed"
                    : "Contract Violation Detected"}
                </span>
              </div>
              <span className="font-mono text-xs font-semibold">
                ${analysis.cost.total_monthly_cost.toFixed(2)}/mo
              </span>
            </div>

            {flowOptions.length > 0 && (
              <div>
                <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Active Flow
                </label>
                <select
                  aria-label="Select Active Flow"
                  value={selectedFlow ?? activeFlow?.flow_name ?? ""}
                  onChange={(e) => onSelectFlow(e.target.value || null)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-100 focus:border-sky-500 focus:outline-none"
                >
                  {flowOptions.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {activeFlow ? (
              <div className="space-y-3">
                {activeFlow.max_allowed !== null && activeFlow.is_sla_met !== null ? (
                  <MetricGauge
                    label={`SLA Latency (${activeFlow.evaluated_percentile})`}
                    currentText={`${activeFlow.total_latency}ms`}
                    limitText={`${activeFlow.max_allowed}ms max`}
                    ratio={activeFlow.total_latency / activeFlow.max_allowed}
                    passed={activeFlow.is_sla_met}
                    deltaText={
                      activeFlow.is_sla_met
                        ? null
                        : `+${activeFlow.total_latency - activeFlow.max_allowed}ms over`
                    }
                    subText={`p50: ${activeFlow.total_latency_p50}ms · p95: ${activeFlow.total_latency_p95}ms`}
                    icon={<Clock className="h-3.5 w-3.5 text-sky-400" />}
                  />
                ) : (
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-xs text-slate-400">
                    <div className="font-semibold text-slate-300">SLA Latency: No contract</div>
                    <div className="mt-1 font-mono text-slate-200">
                      p50: {activeFlow.total_latency_p50}ms · p95: {activeFlow.total_latency_p95}ms
                    </div>
                  </div>
                )}

                {activeFlow.max_budget !== null && activeFlow.is_budget_met !== null ? (
                  <MetricGauge
                    label="Monthly Cloud Budget"
                    currentText={`$${activeFlow.total_monthly_cost.toFixed(2)}`}
                    limitText={`$${activeFlow.max_budget.toFixed(2)}/mo`}
                    ratio={activeFlow.total_monthly_cost / activeFlow.max_budget}
                    passed={activeFlow.is_budget_met}
                    deltaText={
                      activeFlow.is_budget_met
                        ? null
                        : `+$${(activeFlow.total_monthly_cost - activeFlow.max_budget).toFixed(2)} over`
                    }
                    subText={
                      analysis.cost.most_expensive_node
                        ? `Top driver: ${analysis.cost.most_expensive_node.node_name}`
                        : "Architecture total"
                    }
                    icon={<DollarSign className="h-3.5 w-3.5 text-emerald-400" />}
                  />
                ) : (
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-xs text-slate-400">
                    <div className="font-semibold text-slate-300">Monthly Budget: No contract</div>
                    <div className="mt-1 font-mono text-emerald-300">
                      Provisioned total: ${analysis.cost.total_monthly_cost.toFixed(2)}/month
                    </div>
                  </div>
                )}

                {activeFlow.min_availability_pct !== null && activeFlow.is_availability_met !== null ? (
                  <MetricGauge
                    label="Composite Availability"
                    currentText={`${activeFlow.availability_pct.toFixed(3)}%`}
                    limitText={`${activeFlow.min_availability_pct}% min`}
                    ratio={Math.min(1, activeFlow.availability_pct / 100)}
                    passed={activeFlow.is_availability_met}
                    higherIsBetter
                    deltaText={
                      activeFlow.is_availability_met
                        ? null
                        : `~${activeFlow.downtime_minutes_per_month.toFixed(1)}m/mo down`
                    }
                    subText={`Est. downtime: ${activeFlow.downtime_minutes_per_month.toFixed(2)} min/mo`}
                    icon={<ShieldCheck className="h-3.5 w-3.5 text-purple-400" />}
                  />
                ) : (
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-xs text-slate-400">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-300">Composite Availability</span>
                      <span className="font-mono font-semibold text-purple-300">
                        {activeFlow.availability_pct.toFixed(3)}%
                      </span>
                    </div>
                    <div className="mt-1 font-mono text-[11px] text-slate-400">
                      ~{activeFlow.downtime_minutes_per_month.toFixed(2)} min/mo est. downtime
                    </div>
                  </div>
                )}

                {(activeColdMiss > activeFlow.total_latency || activeFlow.async_lag_ms > 0) && (
                  <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
                    {activeColdMiss > activeFlow.total_latency && (
                      <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2 text-amber-200">
                        <div className="font-sans text-[10px] font-semibold uppercase text-amber-300">
                          Cold-Miss (0% hit)
                        </div>
                        <div className="mt-0.5 font-bold">{activeColdMiss}ms</div>
                      </div>
                    )}
                    {activeFlow.async_lag_ms > 0 && (
                      <div className="rounded-lg border border-purple-500/30 bg-purple-500/10 p-2 text-purple-200">
                        <div className="font-sans text-[10px] font-semibold uppercase text-purple-300">
                          Async Lag
                        </div>
                        <div className="mt-0.5 font-bold">{activeFlow.async_lag_ms}ms</div>
                      </div>
                    )}
                  </div>
                )}

                <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-3">
                  <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-red-300">
                    <Flame className="h-3.5 w-3.5" />
                    <span>Primary Bottleneck ({activeFlow.evaluated_percentile})</span>
                  </div>
                  <div className="mt-1 flex items-center justify-between font-mono text-xs">
                    <span className="font-bold text-slate-100">{activeFlow.bottleneck.name}</span>
                    <span className="rounded bg-red-500/20 px-1.5 py-0.5 text-red-200">
                      {activeFlow.bottleneck.latency}ms ({activeFlow.bottleneck.item_type})
                    </span>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-3">
                  <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
                    Execution Trace ({activeFlow.evaluated_percentile})
                  </div>
                  <div className="space-y-1 font-mono text-[11px]">
                    {activeFlow.trace.map((step, idx) => {
                      cumulative += step.latency;
                      const isBottleneck =
                        step.name === activeFlow.bottleneck.name &&
                        step.item_type === activeFlow.bottleneck.item_type;
                      return (
                        <div
                          key={`${step.name}-${idx}`}
                          className={`flex items-center justify-between rounded px-2 py-1 ${
                            isBottleneck
                              ? "bg-red-500/20 text-red-200"
                              : "bg-slate-950/60 text-slate-300"
                          }`}
                        >
                          <div className="min-w-0 truncate pr-2">
                            <span className="text-slate-500">{idx + 1}. </span>
                            <span className="text-[10px] text-slate-400">
                              [{step.item_type === "component" ? "node" : "link"}]{" "}
                            </span>
                            <span>{step.name}</span>
                          </div>
                          <div className="shrink-0 text-right">
                            <span className="font-semibold">{step.latency}ms</span>
                            <span className="ml-1.5 text-[10px] text-slate-500">
                              ({cumulative}ms)
                            </span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-xs text-slate-400">
                No flows declared in this architecture. Provisioned infrastructure BOM is shown below.
              </div>
            )}

            <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-3">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                  Bill of Materials (BOM)
                </span>
                <span className="font-mono text-xs font-bold text-emerald-300">
                  ${analysis.cost.total_monthly_cost.toFixed(2)}/mo
                </span>
              </div>

              {analysis.cost.items.length === 0 ? (
                <div className="text-xs text-slate-500">No provisioned resources.</div>
              ) : (
                <>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left font-mono text-[11px]">
                      <thead>
                        <tr className="border-b border-slate-800 text-slate-400">
                          <th className="pb-1.5 font-semibold">Node</th>
                          <th className="pb-1.5 font-semibold">Service</th>
                          <th className="pb-1.5 text-right font-semibold">Cost</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {analysis.cost.items.map((item) => (
                          <tr key={item.node_name}>
                            <td className="py-1.5 pr-2 font-semibold text-slate-200">
                              <span>{item.node_name}</span>
                              {item.replicas > 1 && (
                                <span className="ml-1 rounded bg-purple-500/20 px-1 py-0.5 text-[9px] text-purple-300">
                                  ×{item.replicas}
                                </span>
                              )}
                            </td>
                            <td className="py-1.5 pr-2 text-slate-400">
                              <div>{item.service}</div>
                              {item.storage_gb > 0 && (
                                <div className="text-[10px] text-slate-500">
                                  +{item.storage_gb}GB (${item.storage_cost.toFixed(2)})
                                </div>
                              )}
                              {item.request_cost > 0 && (
                                <div className="text-[10px] text-sky-400/80">
                                  +req (${item.request_cost.toFixed(2)})
                                </div>
                              )}
                              {item.egress_cost > 0 && (
                                <div className="text-[10px] text-amber-400/80">
                                  +egress (${item.egress_cost.toFixed(2)})
                                </div>
                              )}
                            </td>
                            <td className="py-1.5 text-right font-semibold text-emerald-300">
                              ${item.total_cost.toFixed(2)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {(analysis.cost.total_request_cost > 0 || analysis.cost.total_egress_cost > 0) && (
                    <div className="mt-2 space-y-0.5 border-t border-slate-800 pt-2 font-mono text-[10px] text-slate-400">
                      {analysis.cost.total_request_cost > 0 && (
                        <div className="flex justify-between">
                          <span>Request Fees</span>
                          <span className="text-sky-300">
                            ${analysis.cost.total_request_cost.toFixed(2)}/mo
                          </span>
                        </div>
                      )}
                      {analysis.cost.total_egress_cost > 0 && (
                        <div className="flex justify-between">
                          <span>Network Egress</span>
                          <span className="text-amber-300">
                            ${analysis.cost.total_egress_cost.toFixed(2)}/mo
                          </span>
                        </div>
                      )}
                    </div>
                  )}
                </>
              )}
            </div>

            {findings.length > 0 && (
              <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-3">
                <div className="mb-2 flex items-center justify-between">
                  <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                    <span>Architecture Audit</span>
                  </div>
                  <div className="flex items-center gap-1 font-mono text-[10px] font-bold">
                    {criticalCount > 0 && (
                      <span className="rounded bg-red-500/20 px-1.5 py-0.5 text-red-300">
                        {criticalCount} CRIT
                      </span>
                    )}
                    {warningCount > 0 && (
                      <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-amber-300">
                        {warningCount} WARN
                      </span>
                    )}
                  </div>
                </div>

                <div className="space-y-2 text-[11px]">
                  {findings.map((finding, idx) => (
                    <div
                      key={`${finding.rule_id}-${finding.target}-${idx}`}
                      className={`rounded-lg border p-2 ${
                        finding.severity === "critical"
                          ? "border-red-500/40 bg-red-950/40"
                          : finding.severity === "warning"
                            ? "border-amber-500/35 bg-amber-950/30"
                            : "border-sky-500/30 bg-sky-950/30"
                      }`}
                    >
                      <div className="flex items-center justify-between font-mono text-[10px]">
                        <span
                          className={`font-bold ${
                            finding.severity === "critical"
                              ? "text-red-300"
                              : finding.severity === "warning"
                                ? "text-amber-300"
                                : "text-sky-300"
                          }`}
                        >
                          {finding.rule_id} · {finding.severity.toUpperCase()}
                        </span>
                        <span className="text-slate-400">
                          L{finding.line}:{finding.column}
                        </span>
                      </div>
                      <div className="mt-1 text-slate-200">{finding.message}</div>
                      <div className="mt-1 text-[10px] text-emerald-300/90">
                        Fix: {finding.remediation}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </aside>
  );
};