from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from sla_flow.cost_engine import CostBreakdownItem
from sla_flow.engine import ExecutionResult, Percentile, TraceItem
from sla_flow.linter import LintSeverity
from sla_flow.pipeline import AnalysisBundle


class DiffStatus(Enum):
    ADDED = "added"
    REMOVED = "removed"
    MODIFIED = "modified"
    UNCHANGED = "unchanged"


@dataclass(frozen=True)
class NodeCostDiff:
    node_name: str
    status: DiffStatus
    provider: str
    service: str
    baseline_cost: Decimal
    candidate_cost: Decimal
    delta_cost: Decimal
    baseline_replicas: int
    candidate_replicas: int
    delta_replicas: int
    is_override: bool


@dataclass(frozen=True)
class FlowComparisonItem:
    flow_name: str
    status: DiffStatus
    baseline_latency: int | None
    candidate_latency: int | None
    delta_latency: int | None
    baseline_latency_p50: int | None
    candidate_latency_p50: int | None
    delta_latency_p50: int | None
    baseline_latency_p95: int | None
    candidate_latency_p95: int | None
    delta_latency_p95: int | None
    baseline_cold_miss_p95: int | None
    candidate_cold_miss_p95: int | None
    delta_cold_miss_p95: int | None
    baseline_availability_pct: Decimal | None
    candidate_availability_pct: Decimal | None
    delta_availability_pct: Decimal | None
    baseline_downtime_minutes: Decimal | None
    candidate_downtime_minutes: Decimal | None
    delta_downtime_minutes: Decimal | None
    baseline_bottleneck: TraceItem | None
    candidate_bottleneck: TraceItem | None
    bottleneck_shifted: bool
    baseline_compliant: bool | None
    candidate_compliant: bool | None
    compliance_improved: bool
    compliance_regressed: bool


@dataclass(frozen=True)
class ComparisonReport:
    percentile: Percentile
    baseline_total_cost: Decimal
    candidate_total_cost: Decimal
    delta_total_cost: Decimal
    baseline_critical_findings: int
    candidate_critical_findings: int
    delta_critical_findings: int
    baseline_warning_findings: int
    candidate_warning_findings: int
    delta_warning_findings: int
    flows: list[FlowComparisonItem]
    node_diffs: list[NodeCostDiff]
    is_regression: bool


class ArchitectureComparator:
    CENT = Decimal("0.01")
    AVAIL_QUANT = Decimal("0.0001")

    def compare(
        self,
        baseline_bundle: AnalysisBundle,
        candidate_bundle: AnalysisBundle
    ) -> ComparisonReport:
        """
        Compare a baseline AnalysisBundle against a candidate AnalysisBundle using candidate - baseline deltas.

        Args:
            baseline_bundle (AnalysisBundle): Evaluated baseline architecture bundle.
            candidate_bundle (AnalysisBundle): Evaluated candidate architecture bundle.

        Returns:
            ComparisonReport: Immutable side-by-side latency, cost, availability, audit, and BOM diffs.
        """
        node_diffs = self._compare_nodes(
            baseline_bundle.cost_result.items,
            candidate_bundle.cost_result.items
        )
        flow_diffs = self._compare_flows(
            baseline_bundle.results,
            candidate_bundle.results
        )

        baseline_total_cost = baseline_bundle.cost_result.total_monthly_cost
        candidate_total_cost = candidate_bundle.cost_result.total_monthly_cost
        delta_total_cost = (candidate_total_cost - baseline_total_cost).quantize(
            self.CENT, rounding=ROUND_HALF_UP
        )

        base_crit = sum(1 for f in baseline_bundle.findings if f.severity == LintSeverity.CRITICAL)
        cand_crit = sum(1 for f in candidate_bundle.findings if f.severity == LintSeverity.CRITICAL)
        base_warn = sum(1 for f in baseline_bundle.findings if f.severity == LintSeverity.WARNING)
        cand_warn = sum(1 for f in candidate_bundle.findings if f.severity == LintSeverity.WARNING)

        is_regression = (
            any(flow.compliance_regressed for flow in flow_diffs)
            or (cand_crit > base_crit)
        )

        return ComparisonReport(
            percentile=candidate_bundle.percentile,
            baseline_total_cost=baseline_total_cost,
            candidate_total_cost=candidate_total_cost,
            delta_total_cost=delta_total_cost,
            baseline_critical_findings=base_crit,
            candidate_critical_findings=cand_crit,
            delta_critical_findings=cand_crit - base_crit,
            baseline_warning_findings=base_warn,
            candidate_warning_findings=cand_warn,
            delta_warning_findings=cand_warn - base_warn,
            flows=flow_diffs,
            node_diffs=node_diffs,
            is_regression=is_regression,
        )

    def _compare_nodes(
        self,
        baseline_items: list[CostBreakdownItem],
        candidate_items: list[CostBreakdownItem]
    ) -> list[NodeCostDiff]:
        """
        Compute itemized Bill of Materials diffs matched by node name.

        Args:
            baseline_items (list[CostBreakdownItem]): Baseline BOM items.
            candidate_items (list[CostBreakdownItem]): Candidate BOM items.

        Returns:
            list[NodeCostDiff]: Deterministically sorted per-node cost and replica diffs.
        """
        base_map = {item.node_name: item for item in baseline_items}
        cand_map = {item.node_name: item for item in candidate_items}
        all_names = sorted(set(base_map.keys()) | set(cand_map.keys()))

        diffs: list[NodeCostDiff] = []
        for name in all_names:
            base = base_map.get(name)
            cand = cand_map.get(name)

            if base is None and cand is not None:
                diffs.append(
                    NodeCostDiff(
                        node_name=name,
                        status=DiffStatus.ADDED,
                        provider=cand.provider,
                        service=cand.service,
                        baseline_cost=Decimal("0.00"),
                        candidate_cost=cand.total_cost,
                        delta_cost=cand.total_cost,
                        baseline_replicas=0,
                        candidate_replicas=cand.replicas,
                        delta_replicas=cand.replicas,
                        is_override=cand.is_override,
                    )
                )
            elif base is not None and cand is None:
                diffs.append(
                    NodeCostDiff(
                        node_name=name,
                        status=DiffStatus.REMOVED,
                        provider=base.provider,
                        service=base.service,
                        baseline_cost=base.total_cost,
                        candidate_cost=Decimal("0.00"),
                        delta_cost=(-base.total_cost).quantize(self.CENT, rounding=ROUND_HALF_UP),
                        baseline_replicas=base.replicas,
                        candidate_replicas=0,
                        delta_replicas=-base.replicas,
                        is_override=base.is_override,
                    )
                )
            elif base is not None and cand is not None:
                delta_cost = (cand.total_cost - base.total_cost).quantize(
                    self.CENT, rounding=ROUND_HALF_UP
                )
                delta_replicas = cand.replicas - base.replicas
                is_unchanged = (
                    base.total_cost == cand.total_cost
                    and base.replicas == cand.replicas
                    and base.provider == cand.provider
                    and base.service == cand.service
                    and base.storage_gb == cand.storage_gb
                )
                diffs.append(
                    NodeCostDiff(
                        node_name=name,
                        status=DiffStatus.UNCHANGED if is_unchanged else DiffStatus.MODIFIED,
                        provider=cand.provider,
                        service=cand.service,
                        baseline_cost=base.total_cost,
                        candidate_cost=cand.total_cost,
                        delta_cost=delta_cost,
                        baseline_replicas=base.replicas,
                        candidate_replicas=cand.replicas,
                        delta_replicas=delta_replicas,
                        is_override=cand.is_override,
                    )
                )

        return diffs

    def _compare_flows(
        self,
        baseline_results: list[ExecutionResult],
        candidate_results: list[ExecutionResult]
    ) -> list[FlowComparisonItem]:
        """
        Compute flow latency, availability, bottleneck, and compliance diffs matched by flow name.

        Args:
            baseline_results (list[ExecutionResult]): Baseline flow execution results.
            candidate_results (list[ExecutionResult]): Candidate flow execution results.

        Returns:
            list[FlowComparisonItem]: Deterministically sorted flow comparison items.
        """
        base_map = {res.flow_name: res for res in baseline_results}
        cand_map = {res.flow_name: res for res in candidate_results}
        all_names = sorted(set(base_map.keys()) | set(cand_map.keys()))

        diffs: list[FlowComparisonItem] = []
        for name in all_names:
            base = base_map.get(name)
            cand = cand_map.get(name)

            if base is None and cand is not None:
                diffs.append(
                    FlowComparisonItem(
                        flow_name=name,
                        status=DiffStatus.ADDED,
                        baseline_latency=None,
                        candidate_latency=cand.total_latency,
                        delta_latency=None,
                        baseline_latency_p50=None,
                        candidate_latency_p50=cand.total_latency_p50,
                        delta_latency_p50=None,
                        baseline_latency_p95=None,
                        candidate_latency_p95=cand.total_latency_p95,
                        delta_latency_p95=None,
                        baseline_cold_miss_p95=None,
                        candidate_cold_miss_p95=cand.cold_miss_latency_p95,
                        delta_cold_miss_p95=None,
                        baseline_availability_pct=None,
                        candidate_availability_pct=cand.availability_pct,
                        delta_availability_pct=None,
                        baseline_downtime_minutes=None,
                        candidate_downtime_minutes=cand.downtime_minutes_per_month,
                        delta_downtime_minutes=None,
                        baseline_bottleneck=None,
                        candidate_bottleneck=cand.bottleneck,
                        bottleneck_shifted=False,
                        baseline_compliant=None,
                        candidate_compliant=cand.is_compliant,
                        compliance_improved=False,
                        compliance_regressed=False,
                    )
                )
            elif base is not None and cand is None:
                diffs.append(
                    FlowComparisonItem(
                        flow_name=name,
                        status=DiffStatus.REMOVED,
                        baseline_latency=base.total_latency,
                        candidate_latency=None,
                        delta_latency=None,
                        baseline_latency_p50=base.total_latency_p50,
                        candidate_latency_p50=None,
                        delta_latency_p50=None,
                        baseline_latency_p95=base.total_latency_p95,
                        candidate_latency_p95=None,
                        delta_latency_p95=None,
                        baseline_cold_miss_p95=base.cold_miss_latency_p95,
                        candidate_cold_miss_p95=None,
                        delta_cold_miss_p95=None,
                        baseline_availability_pct=base.availability_pct,
                        candidate_availability_pct=None,
                        delta_availability_pct=None,
                        baseline_downtime_minutes=base.downtime_minutes_per_month,
                        candidate_downtime_minutes=None,
                        delta_downtime_minutes=None,
                        baseline_bottleneck=base.bottleneck,
                        candidate_bottleneck=None,
                        bottleneck_shifted=False,
                        baseline_compliant=base.is_compliant,
                        candidate_compliant=None,
                        compliance_improved=False,
                        compliance_regressed=False,
                    )
                )
            elif base is not None and cand is not None:
                delta_latency = cand.total_latency - base.total_latency
                delta_p50 = cand.total_latency_p50 - base.total_latency_p50
                delta_p95 = cand.total_latency_p95 - base.total_latency_p95
                delta_cold_p95 = cand.cold_miss_latency_p95 - base.cold_miss_latency_p95
                delta_avail = (cand.availability_pct - base.availability_pct).quantize(
                    self.AVAIL_QUANT, rounding=ROUND_HALF_UP
                )
                delta_downtime = (
                    cand.downtime_minutes_per_month - base.downtime_minutes_per_month
                ).quantize(self.CENT, rounding=ROUND_HALF_UP)

                bottleneck_shifted = (
                    base.bottleneck.name != cand.bottleneck.name
                    or base.bottleneck.item_type != cand.bottleneck.item_type
                )
                compliance_improved = (not base.is_compliant) and cand.is_compliant
                compliance_regressed = base.is_compliant and (not cand.is_compliant)

                is_unchanged = (
                    delta_latency == 0
                    and delta_p50 == 0
                    and delta_p95 == 0
                    and delta_cold_p95 == 0
                    and delta_avail == Decimal("0.0000")
                    and delta_downtime == Decimal("0.00")
                    and base.bottleneck == cand.bottleneck
                    and base.is_compliant == cand.is_compliant
                )

                diffs.append(
                    FlowComparisonItem(
                        flow_name=name,
                        status=DiffStatus.UNCHANGED if is_unchanged else DiffStatus.MODIFIED,
                        baseline_latency=base.total_latency,
                        candidate_latency=cand.total_latency,
                        delta_latency=delta_latency,
                        baseline_latency_p50=base.total_latency_p50,
                        candidate_latency_p50=cand.total_latency_p50,
                        delta_latency_p50=delta_p50,
                        baseline_latency_p95=base.total_latency_p95,
                        candidate_latency_p95=cand.total_latency_p95,
                        delta_latency_p95=delta_p95,
                        baseline_cold_miss_p95=base.cold_miss_latency_p95,
                        candidate_cold_miss_p95=cand.cold_miss_latency_p95,
                        delta_cold_miss_p95=delta_cold_p95,
                        baseline_availability_pct=base.availability_pct,
                        candidate_availability_pct=cand.availability_pct,
                        delta_availability_pct=delta_avail,
                        baseline_downtime_minutes=base.downtime_minutes_per_month,
                        candidate_downtime_minutes=cand.downtime_minutes_per_month,
                        delta_downtime_minutes=delta_downtime,
                        baseline_bottleneck=base.bottleneck,
                        candidate_bottleneck=cand.bottleneck,
                        bottleneck_shifted=bottleneck_shifted,
                        baseline_compliant=base.is_compliant,
                        candidate_compliant=cand.is_compliant,
                        compliance_improved=compliance_improved,
                        compliance_regressed=compliance_regressed,
                    )
                )

        return diffs