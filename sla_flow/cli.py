from sla_flow.linter import LintFinding, LintSeverity
import argparse
import json
from sla_flow.comparator import (
    ArchitectureComparator,
    ComparisonReport,
    DiffStatus,
    FlowComparisonItem,
    NodeCostDiff
)
import sys
from decimal import Decimal, ROUND_HALF_UP
from enum import IntEnum
from pathlib import Path
from typing import Any
from sla_flow.cost_engine import CostBreakdownItem, CostResult
from sla_flow.engine import ExecutionResult, Percentile
from sla_flow.exceptions import (
    SLACatalogError,
    SLAErrorCollection,
    SLAExecutionError,
    SLAFlowException,
    SLALexicalError,
    SLASemanticError,
    SLASyntaxError
)
from sla_flow.exporters import ArchitectureExporter, ExportFormat
from sla_flow.graph import GraphSerializer
from sla_flow.pipeline import AnalysisBundle, SLAFlowPipeline


class ExitCode(IntEnum):
    PASS = 0
    SLA_VIOLATION = 1
    ERROR = 2


class ReportFormatter:
    CENT = Decimal("0.01")

    PREFIX_MAP: dict[type[SLAFlowException], str] = {
        SLALexicalError: "[LEXICAL ERROR]",
        SLASyntaxError: "[SYNTAX ERROR]",
        SLASemanticError: "[SEMANTIC ERROR]",
        SLAExecutionError: "[EXECUTION ERROR]",
        SLACatalogError: "[CATALOG ERROR]",
    }

    def format_flow_result(self, result: ExecutionResult) -> str:
        """
        Format a single flow execution result into a readable terminal report block.

        Args:
            result (ExecutionResult): Computed execution metrics and trace for a flow.

        Returns:
            str: Formatted multi-line report string for the flow.
        """
        divider = "=" * 60

        if result.max_allowed is not None:
            if result.is_sla_met:
                status_line = f"Status     : PASS ({result.total_latency}ms / {result.max_allowed}ms max)"
            else:
                exceeded = result.total_latency - result.max_allowed
                status_line = (
                    f"Status     : FAIL ({result.total_latency}ms / {result.max_allowed}ms max, "
                    f"exceeded by {exceeded}ms)"
                )
        else:
            status_line = (
                f"Status     : N/A (No SLA contract, {result.total_latency}ms "
                f"{result.evaluated_percentile.value})"
            )

        lines = [
            divider,
            f"Flow: {result.flow_name}",
            divider,
            status_line,
        ]

        if result.max_budget is not None:
            budget_cap = result.max_budget.quantize(self.CENT, rounding=ROUND_HALF_UP)
            if result.is_budget_met:
                lines.append(f"Budget     : PASS (${result.total_monthly_cost:.2f} / ${budget_cap:.2f} max)")
            else:
                exceeded_cost = (result.total_monthly_cost - budget_cap).quantize(
                    self.CENT, rounding=ROUND_HALF_UP
                )
                lines.append(
                    f"Budget     : FAIL (${result.total_monthly_cost:.2f} / ${budget_cap:.2f} max, "
                    f"exceeded by ${exceeded_cost:.2f})"
                )

        if result.min_availability_pct is not None:
            avail_status = "PASS" if result.is_availability_met else "FAIL"
            lines.append(
                f"Availability: {avail_status} ({result.availability_pct:.4f}% / "
                f"{result.min_availability_pct}% min, "
                f"~{result.downtime_minutes_per_month:.2f} min/mo downtime)"
            )

        if result.total_latency_p50 > 0 or result.total_latency_p95 > 0:
            lines.append(
                f"Percentile : {result.evaluated_percentile.value} "
                f"(p50: {result.total_latency_p50}ms, p95: {result.total_latency_p95}ms)"
            )

        active_cold = (
            result.cold_miss_latency_p50
            if result.evaluated_percentile == Percentile.P50
            else result.cold_miss_latency_p95
        )
        if active_cold > result.total_latency:
            lines.append(f"Cold-Miss  : {active_cold}ms (worst-case 0% cache hit)")

        if result.async_lag_ms > 0:
            lines.append(f"Async Lag  : {result.async_lag_ms}ms (excluded from sync SLA)")

        bottleneck_line = (
            f"Bottleneck : {result.bottleneck.name} "
            f"[{result.bottleneck.item_type.value}] ({result.bottleneck.latency}ms)"
        )
        lines.extend([
            bottleneck_line,
            "",
            "Execution Trace:",
        ])

        max_name_len = max((len(item.name) for item in result.trace), default=1)
        max_lat_width = len(str(max((item.latency for item in result.trace), default=0)))
        max_cum_width = len(str(result.total_latency))

        cumulative = 0
        for idx, item in enumerate(result.trace, start=1):
            cumulative += item.latency
            type_tag = f"[{item.item_type.value:<10}]"
            lines.append(
                f"  {idx}. {type_tag} {item.name:<{max_name_len}}  "
                f"{item.latency:>{max_lat_width}}ms (cumulative: {cumulative:>{max_cum_width}}ms)"
            )

        return "\n".join(lines)

    def format_bom(self, cost_result: CostResult) -> str:
        """
        Format the architecture-wide Cloud Bill of Materials (BOM) into an ASCII table.

        Args:
            cost_result (CostResult): Computed monthly cost summary and itemized breakdown.

        Returns:
            str: Formatted multi-line BOM table and cost summary.
        """
        divider = "=" * 60
        lines = [
            divider,
            "Bill of Materials (Monthly Cloud Cost)",
            divider,
        ]

        if not cost_result.items:
            lines.append("No nodes or components declared.")
            return "\n".join(lines)

        headers = ("Node", "Provider", "Service", "Rep", "Storage", "Base", "Storage Cost", "Total/mo")
        rows = [
            (
                item.node_name,
                item.provider,
                item.service,
                f"x{item.replicas}",
                f"{item.storage_gb}GB",
                f"${item.base_cost:.2f}",
                f"${item.storage_cost:.2f}",
                f"${item.total_cost:.2f}",
            )
            for item in cost_result.items
        ]

        widths = [
            max(len(headers[col]), max(len(row[col]) for row in rows))
            for col in range(len(headers))
        ]

        header_line = (
            f"{headers[0]:<{widths[0]}}  "
            f"{headers[1]:<{widths[1]}}  "
            f"{headers[2]:<{widths[2]}}  "
            f"{headers[3]:>{widths[3]}}  "
            f"{headers[4]:>{widths[4]}}  "
            f"{headers[5]:>{widths[5]}}  "
            f"{headers[6]:>{widths[6]}}  "
            f"{headers[7]:>{widths[7]}}"
        )
        lines.append(header_line)
        lines.append("-" * len(header_line))

        for row in rows:
            lines.append(
                f"{row[0]:<{widths[0]}}  "
                f"{row[1]:<{widths[1]}}  "
                f"{row[2]:<{widths[2]}}  "
                f"{row[3]:>{widths[3]}}  "
                f"{row[4]:>{widths[4]}}  "
                f"{row[5]:>{widths[5]}}  "
                f"{row[6]:>{widths[6]}}  "
                f"{row[7]:>{widths[7]}}"
            )

        lines.append("-" * len(header_line))
        if cost_result.total_request_cost > Decimal("0.00"):
            lines.append(f"Request Fees      : ${cost_result.total_request_cost:.2f}/month")
        if cost_result.total_egress_cost > Decimal("0.00"):
            lines.append(f"Network Egress    : ${cost_result.total_egress_cost:.2f}/month")
        lines.append(f"Total Monthly Cost: ${cost_result.total_monthly_cost:.2f}/month")
        if cost_result.most_expensive_node is not None:
            top = cost_result.most_expensive_node
            lines.append(f"Top Cost Driver   : {top.node_name} (${top.total_cost:.2f}/month)")

        return "\n".join(lines)

    

    def format_findings(self, findings: list[LintFinding]) -> str:
        """
        Format DevOps architecture linter findings into a readable terminal section.

        Args:
            findings (list[LintFinding]): Ordered audit findings from ArchitectureLinter.

        Returns:
            str: Formatted findings section with severity, rule ID, coordinates, and remediation.
        """
        divider = "=" * 60
        lines = [
            divider,
            f"Architecture Audit Findings ({len(findings)})",
            divider,
        ]
        for finding in findings:
            sev = finding.severity.value.upper()
            lines.append(
                f"  [{sev}] {finding.rule_id} (L{finding.line}:{finding.column}) "
                f"[{finding.target}] {finding.message}"
            )
            lines.append(f"      Fix: {finding.remediation}")
        return "\n".join(lines)

    def format_report(
        self,
        results: list[ExecutionResult],
        cost_result: CostResult | None = None,
        include_bom: bool = False,
        findings: list[LintFinding] | None = None
    ) -> str:
        """
        Format flow execution results, optional BOM summary, and audit findings into a terminal report.

        Args:
            results (list[ExecutionResult]): List of evaluated flow results.
            cost_result (CostResult | None): Optional architecture cost breakdown.
            include_bom (bool): Whether to append the BOM table when items exist.
            findings (list[LintFinding] | None): Optional architecture audit findings.

        Returns:
            str: Complete formatted report or an empty-architecture notice.
        """
        blocks: list[str] = []
        if not results:
            blocks.append("No flows declared in architecture.")
        else:
            blocks.extend(self.format_flow_result(result) for result in results)

        if include_bom and cost_result is not None and cost_result.items:
            blocks.append(self.format_bom(cost_result))

        if findings:
            blocks.append(self.format_findings(findings))

        return "\n\n".join(blocks)

    @staticmethod
    def _serialize_finding(finding: LintFinding) -> dict[str, Any]:
        """
        Convert a LintFinding into a JSON-serializable dictionary.

        Args:
            finding (LintFinding): Architecture linter finding.

        Returns:
            dict[str, Any]: Serialized finding payload.
        """
        return {
            "rule_id": finding.rule_id,
            "severity": finding.severity.value,
            "message": finding.message,
            "remediation": finding.remediation,
            "line": finding.line,
            "column": finding.column,
            "target": finding.target,
        }

    def format_json_report(self, bundle: AnalysisBundle, graph_payload: dict[str, Any]) -> str:
        """
        Serialize a complete AnalysisBundle, linter findings, and React Flow graph into JSON.

        Args:
            bundle (AnalysisBundle): Evaluated analysis results, cost summary, and findings.
            graph_payload (dict[str, Any]): Serialized React Flow nodes and edges.

        Returns:
            str: Pretty-printed JSON string.
        """
        payload = {
            "percentile": bundle.percentile.value,
            "is_compliant": bundle.is_compliant,
            "cost": self._serialize_cost_result(bundle.cost_result),
            "flows": [self._serialize_execution_result(result) for result in bundle.results],
            "findings": [self._serialize_finding(f) for f in bundle.findings],
            "graph": graph_payload,
        }
        return json.dumps(payload, indent=2)

    @staticmethod
    def _serialize_cost_item(item: CostBreakdownItem) -> dict[str, Any]:
        """
        Convert a CostBreakdownItem into a JSON-serializable dictionary.

        Args:
            item (CostBreakdownItem): BOM line item.

        Returns:
            dict[str, Any]: Serialized line item with float monetary amounts.
        """
        return {
            "node_name": item.node_name,
            "provider": item.provider,
            "service": item.service,
            "replicas": item.replicas,
            "base_cost": float(item.base_cost),
            "storage_gb": item.storage_gb,
            "storage_cost": float(item.storage_cost),
            "request_cost": float(item.request_cost),
            "egress_cost": float(item.egress_cost),
            "total_cost": float(item.total_cost),
            "is_override": item.is_override,
        }

    def _serialize_cost_result(self, cost_result: CostResult) -> dict[str, Any]:
        """
        Convert a CostResult into a JSON-serializable dictionary.

        Args:
            cost_result (CostResult): Architecture-wide cost result.

        Returns:
            dict[str, Any]: Serialized cost summary and BOM items.
        """
        most_expensive = (
            self._serialize_cost_item(cost_result.most_expensive_node)
            if cost_result.most_expensive_node is not None
            else None
        )
        return {
            "total_monthly_cost": float(cost_result.total_monthly_cost),
            "total_request_cost": float(cost_result.total_request_cost),
            "total_egress_cost": float(cost_result.total_egress_cost),
            "most_expensive_node": most_expensive,
            "items": [self._serialize_cost_item(item) for item in cost_result.items],
        }

    @staticmethod
    def _serialize_execution_result(result: ExecutionResult) -> dict[str, Any]:
        """
        Convert an ExecutionResult into a JSON-serializable dictionary.

        Args:
            result (ExecutionResult): Flow execution result.

        Returns:
            dict[str, Any]: Serialized flow metrics, compliance flags, bottleneck, and trace.
        """
        return {
            "flow_name": result.flow_name,
            "total_latency": result.total_latency,
            "total_latency_p50": result.total_latency_p50,
            "total_latency_p95": result.total_latency_p95,
            "cold_miss_latency_p50": result.cold_miss_latency_p50,
            "cold_miss_latency_p95": result.cold_miss_latency_p95,
            "async_lag_ms": result.async_lag_ms,
            "evaluated_percentile": result.evaluated_percentile.value,
            "max_allowed": result.max_allowed,
            "is_sla_met": result.is_sla_met,
            "total_monthly_cost": float(result.total_monthly_cost),
            "max_budget": float(result.max_budget) if result.max_budget is not None else None,
            "is_budget_met": result.is_budget_met,
            "availability_pct": float(result.availability_pct),
            "min_availability_pct": (
                float(result.min_availability_pct)
                if result.min_availability_pct is not None
                else None
            ),
            "is_availability_met": result.is_availability_met,
            "downtime_minutes_per_month": float(result.downtime_minutes_per_month),
            "traffic_millions": float(result.traffic_millions),
            "is_compliant": result.is_compliant,
            "bottleneck": {
                "name": result.bottleneck.name,
                "item_type": result.bottleneck.item_type.value,
                "latency": result.bottleneck.latency,
            },
            "trace": [
                {
                    "name": item.name,
                    "item_type": item.item_type.value,
                    "latency": item.latency,
                }
                for item in result.trace
            ],
        }

    def format_error(self, error: SLAFlowException) -> str:
        """
        Format a single SLA-Flow exception or error collection with stage prefixes.

        Args:
            error (SLAFlowException): The raised domain exception or error collection.

        Returns:
            str: Prefixed human-readable error message(s).
        """
        if isinstance(error, SLAErrorCollection):
            formatted_errors = [
                f"{self.PREFIX_MAP.get(type(sub_err), '[ERROR]')} {sub_err}"
                for sub_err in error.errors
            ]
            return "\n".join(formatted_errors)

        prefix = self.PREFIX_MAP.get(type(error), "[ERROR]")
        return f"{prefix} {error}"

    @staticmethod
    def format_file_error(file_path: Path, error: Exception) -> str:
        """
        Format a file I/O or decoding failure message.

        Args:
            file_path (Path): Path to the file that failed to load.
            error (Exception): The underlying I/O or encoding exception.

        Returns:
            str: Prefixed file error message.
        """
        return f"[FILE ERROR] Cannot read '{file_path}': {error}"
    @staticmethod
    def _format_signed_int(value: int, suffix: str = "") -> str:
        """
        Format a signed integer delta with explicit '+' or '-' prefix.

        Args:
            value (int): Integer delta value.
            suffix (str): Optional unit suffix (e.g., 'ms').

        Returns:
            str: Signed delta string.
        """
        sign = "+" if value > 0 else ""
        return f"{sign}{value}{suffix}"

    @staticmethod
    def _format_signed_usd(value: Decimal) -> str:
        """
        Format a signed USD monetary delta with two decimal places.

        Args:
            value (Decimal): Monetary delta.

        Returns:
            str: Formatted signed currency string (e.g., '-$4.60', '+$12.00', '$0.00').
        """
        if value > Decimal("0"):
            return f"+${value:.2f}"
        if value < Decimal("0"):
            return f"-${abs(value):.2f}"
        return "$0.00"

    def format_comparison_report(
        self,
        report: ComparisonReport,
        baseline_label: str,
        candidate_label: str
    ) -> str:
        """
        Format a ComparisonReport into an aligned terminal what-if diff report.

        Args:
            report (ComparisonReport): Computed comparison deltas across cost, flows, and audits.
            baseline_label (str): Display label or path for the baseline architecture.
            candidate_label (str): Display label or path for the candidate architecture.

        Returns:
            str: Formatted multi-line terminal comparison report.
        """
        divider = "=" * 60
        sub_divider = "-" * 60

        all_unchanged = (
            report.delta_total_cost == Decimal("0.00")
            and report.delta_critical_findings == 0
            and report.delta_warning_findings == 0
            and all(f.status == DiffStatus.UNCHANGED for f in report.flows)
            and all(n.status == DiffStatus.UNCHANGED for n in report.node_diffs)
        )
        if report.is_regression:
            verdict = "REGRESSION DETECTED"
        elif all_unchanged:
            verdict = "NO CHANGE"
        else:
            verdict = "MODIFIED / IMPROVED (0 regressions)"

        lines = [
            divider,
            "Architecture What-If Comparison",
            f"Baseline  : {baseline_label}",
            f"Candidate : {candidate_label}",
            f"Percentile: {report.percentile.value}",
            divider,
            "Summary Deltas:",
            f"  Monthly Cost        : ${report.baseline_total_cost:.2f} -> "
            f"${report.candidate_total_cost:.2f} ({self._format_signed_usd(report.delta_total_cost)}/month)",
            f"  Critical Audit Risks: {report.baseline_critical_findings} -> "
            f"{report.candidate_critical_findings} ({self._format_signed_int(report.delta_critical_findings)})",
            f"  Warning Audit Risks : {report.baseline_warning_findings} -> "
            f"{report.candidate_warning_findings} ({self._format_signed_int(report.delta_warning_findings)})",
            f"  Overall Verdict     : {verdict}",
        ]

        if report.flows:
            lines.extend(["", "Flow Comparisons:", sub_divider])
            for flow in report.flows:
                lines.append(f"Flow: {flow.flow_name} ({flow.status.value.upper()})")
                if flow.status == DiffStatus.ADDED:
                    status_str = "PASS" if flow.candidate_compliant else "FAIL"
                    lines.append(
                        f"  Added Flow     : {flow.candidate_latency}ms ({report.percentile.value}), "
                        f"Availability {flow.candidate_availability_pct}%, Status {status_str}"
                    )
                elif flow.status == DiffStatus.REMOVED:
                    lines.append(f"  Removed Flow   : was {flow.baseline_latency}ms ({report.percentile.value})")
                else:
                    base_st = "PASS" if flow.baseline_compliant else "FAIL"
                    cand_st = "PASS" if flow.candidate_compliant else "FAIL"
                    lines.append(f"  Status         : {base_st} -> {cand_st}")
                    if flow.delta_latency_p95 is not None:
                        lines.append(
                            f"  Latency (p95)  : {flow.baseline_latency_p95}ms -> "
                            f"{flow.candidate_latency_p95}ms ({self._format_signed_int(flow.delta_latency_p95, 'ms')})"
                        )
                    if flow.delta_latency_p50 is not None:
                        lines.append(
                            f"  Latency (p50)  : {flow.baseline_latency_p50}ms -> "
                            f"{flow.candidate_latency_p50}ms ({self._format_signed_int(flow.delta_latency_p50, 'ms')})"
                        )
                    if flow.delta_cold_miss_p95 is not None:
                        lines.append(
                            f"  Cold-Miss (p95): {flow.baseline_cold_miss_p95}ms -> "
                            f"{flow.candidate_cold_miss_p95}ms ({self._format_signed_int(flow.delta_cold_miss_p95, 'ms')})"
                        )
                    if flow.delta_availability_pct is not None:
                        avail_sign = "+" if flow.delta_availability_pct > Decimal("0") else ""
                        lines.append(
                            f"  Availability   : {flow.baseline_availability_pct}% -> "
                            f"{flow.candidate_availability_pct}% ({avail_sign}{flow.delta_availability_pct}%)"
                        )
                    if flow.delta_downtime_minutes is not None:
                        down_sign = "+" if flow.delta_downtime_minutes > Decimal("0") else ""
                        lines.append(
                            f"  Downtime Est.  : {flow.baseline_downtime_minutes}m -> "
                            f"{flow.candidate_downtime_minutes}m ({down_sign}{flow.delta_downtime_minutes} min/month)"
                        )
                    if flow.baseline_bottleneck is not None and flow.candidate_bottleneck is not None:
                        shift_tag = " [SHIFTED]" if flow.bottleneck_shifted else ""
                        lines.append(
                            f"  Bottleneck     : {flow.baseline_bottleneck.name} ({flow.baseline_bottleneck.latency}ms) -> "
                            f"{flow.candidate_bottleneck.name} ({flow.candidate_bottleneck.latency}ms){shift_tag}"
                        )

        if report.node_diffs:
            lines.extend(["", "Bill of Materials (BOM) Diffs:", sub_divider])
            headers = ("Node", "Status", "Rep", "Baseline $/mo", "Candidate $/mo", "Delta $/mo")
            rows = [
                (
                    item.node_name,
                    item.status.value.upper(),
                    f"{item.baseline_replicas}->{item.candidate_replicas}",
                    f"${item.baseline_cost:.2f}",
                    f"${item.candidate_cost:.2f}",
                    self._format_signed_usd(item.delta_cost),
                )
                for item in report.node_diffs
            ]
            widths = [
                max(len(headers[col]), max(len(row[col]) for row in rows))
                for col in range(len(headers))
            ]
            header_line = (
                f"{headers[0]:<{widths[0]}}  "
                f"{headers[1]:<{widths[1]}}  "
                f"{headers[2]:>{widths[2]}}  "
                f"{headers[3]:>{widths[3]}}  "
                f"{headers[4]:>{widths[4]}}  "
                f"{headers[5]:>{widths[5]}}"
            )
            lines.append(header_line)
            lines.append("-" * len(header_line))
            for row in rows:
                lines.append(
                    f"{row[0]:<{widths[0]}}  "
                    f"{row[1]:<{widths[1]}}  "
                    f"{row[2]:>{widths[2]}}  "
                    f"{row[3]:>{widths[3]}}  "
                    f"{row[4]:>{widths[4]}}  "
                    f"{row[5]:>{widths[5]}}"
                )

        return "\n".join(lines)

    @staticmethod
    def _serialize_node_diff(diff: NodeCostDiff) -> dict[str, Any]:
        """
        Convert a NodeCostDiff into a JSON-serializable dictionary.

        Args:
            diff (NodeCostDiff): Per-node BOM comparison item.

        Returns:
            dict[str, Any]: Serialized node diff dictionary.
        """
        return {
            "node_name": diff.node_name,
            "status": diff.status.value,
            "provider": diff.provider,
            "service": diff.service,
            "baseline_cost": float(diff.baseline_cost),
            "candidate_cost": float(diff.candidate_cost),
            "delta_cost": float(diff.delta_cost),
            "baseline_replicas": diff.baseline_replicas,
            "candidate_replicas": diff.candidate_replicas,
            "delta_replicas": diff.delta_replicas,
            "is_override": diff.is_override,
        }

    @staticmethod
    def _serialize_flow_comparison(flow: FlowComparisonItem) -> dict[str, Any]:
        """
        Convert a FlowComparisonItem into a JSON-serializable dictionary.

        Args:
            flow (FlowComparisonItem): Per-flow comparison item.

        Returns:
            dict[str, Any]: Serialized flow comparison dictionary.
        """
        return {
            "flow_name": flow.flow_name,
            "status": flow.status.value,
            "baseline_latency": flow.baseline_latency,
            "candidate_latency": flow.candidate_latency,
            "delta_latency": flow.delta_latency,
            "baseline_latency_p50": flow.baseline_latency_p50,
            "candidate_latency_p50": flow.candidate_latency_p50,
            "delta_latency_p50": flow.delta_latency_p50,
            "baseline_latency_p95": flow.baseline_latency_p95,
            "candidate_latency_p95": flow.candidate_latency_p95,
            "delta_latency_p95": flow.delta_latency_p95,
            "baseline_cold_miss_p95": flow.baseline_cold_miss_p95,
            "candidate_cold_miss_p95": flow.candidate_cold_miss_p95,
            "delta_cold_miss_p95": flow.delta_cold_miss_p95,
            "baseline_availability_pct": (
                float(flow.baseline_availability_pct)
                if flow.baseline_availability_pct is not None
                else None
            ),
            "candidate_availability_pct": (
                float(flow.candidate_availability_pct)
                if flow.candidate_availability_pct is not None
                else None
            ),
            "delta_availability_pct": (
                float(flow.delta_availability_pct)
                if flow.delta_availability_pct is not None
                else None
            ),
            "baseline_downtime_minutes": (
                float(flow.baseline_downtime_minutes)
                if flow.baseline_downtime_minutes is not None
                else None
            ),
            "candidate_downtime_minutes": (
                float(flow.candidate_downtime_minutes)
                if flow.candidate_downtime_minutes is not None
                else None
            ),
            "delta_downtime_minutes": (
                float(flow.delta_downtime_minutes)
                if flow.delta_downtime_minutes is not None
                else None
            ),
            "baseline_bottleneck": (
                {
                    "name": flow.baseline_bottleneck.name,
                    "item_type": flow.baseline_bottleneck.item_type.value,
                    "latency": flow.baseline_bottleneck.latency,
                }
                if flow.baseline_bottleneck is not None
                else None
            ),
            "candidate_bottleneck": (
                {
                    "name": flow.candidate_bottleneck.name,
                    "item_type": flow.candidate_bottleneck.item_type.value,
                    "latency": flow.candidate_bottleneck.latency,
                }
                if flow.candidate_bottleneck is not None
                else None
            ),
            "bottleneck_shifted": flow.bottleneck_shifted,
            "baseline_compliant": flow.baseline_compliant,
            "candidate_compliant": flow.candidate_compliant,
            "compliance_improved": flow.compliance_improved,
            "compliance_regressed": flow.compliance_regressed,
        }

    def format_comparison_json(self, report: ComparisonReport) -> str:
        """
        Serialize a ComparisonReport into pretty-printed JSON.

        Args:
            report (ComparisonReport): Computed comparison report.

        Returns:
            str: Formatted JSON string.
        """
        payload = {
            "percentile": report.percentile.value,
            "baseline_total_cost": float(report.baseline_total_cost),
            "candidate_total_cost": float(report.candidate_total_cost),
            "delta_total_cost": float(report.delta_total_cost),
            "baseline_critical_findings": report.baseline_critical_findings,
            "candidate_critical_findings": report.candidate_critical_findings,
            "delta_critical_findings": report.delta_critical_findings,
            "baseline_warning_findings": report.baseline_warning_findings,
            "candidate_warning_findings": report.candidate_warning_findings,
            "delta_warning_findings": report.delta_warning_findings,
            "is_regression": report.is_regression,
            "flows": [self._serialize_flow_comparison(f) for f in report.flows],
            "node_diffs": [self._serialize_node_diff(n) for n in report.node_diffs],
        }
        return json.dumps(payload, indent=2)
    

def build_parser() -> argparse.ArgumentParser:
    """
    Construct the CLI argument parser for SLA-Flow commands.

    Returns:
        argparse.ArgumentParser: Configured argument parser with subcommands.
    """
    parser = argparse.ArgumentParser(
        prog="sla-flow",
        description="Static software architecture modeling, latency, availability, and FinOps cost analysis tool."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Analyze an SLA-Flow (.slaf) architecture file."
    )
    analyze_parser.add_argument(
        "file",
        type=Path,
        help="Path to the .slaf architecture file."
    )
    analyze_parser.add_argument(
        "-f",
        "--flow",
        type=str,
        default=None,
        help="Optional name of a specific flow to evaluate."
    )
    analyze_parser.add_argument(
        "-p",
        "--percentile",
        choices=[Percentile.P50.value, Percentile.P95.value],
        default=Percentile.P95.value,
        help="Latency percentile for SLA evaluation (default: p95)."
    )
    analyze_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON including BOM and graph topology."
    )
    analyze_parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 2 if any CRITICAL architecture linter findings are detected."
    )
    compare_parser = subparsers.add_parser(
        "compare",
        help="Compare a baseline .slaf architecture against a candidate .slaf architecture."
    )
    compare_parser.add_argument(
        "baseline",
        type=Path,
        help="Path to the baseline .slaf architecture file."
    )
    compare_parser.add_argument(
        "candidate",
        type=Path,
        help="Path to the candidate .slaf architecture file."
    )
    compare_parser.add_argument(
        "-f",
        "--flow",
        type=str,
        default=None,
        help="Optional name of a specific flow to compare."
    )
    compare_parser.add_argument(
        "-p",
        "--percentile",
        choices=[Percentile.P50.value, Percentile.P95.value],
        default=Percentile.P95.value,
        help="Latency percentile for comparison (default: p95)."
    )
    compare_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON comparison payload."
    )
    compare_parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 2 if the candidate has any CRITICAL linter findings."
    )
    export_parser = subparsers.add_parser(
        "export",
        help="Export a validated .slaf architecture into DevOps artifacts."
    )
    export_parser.add_argument(
        "file",
        type=Path,
        help="Path to the .slaf architecture file."
    )
    export_parser.add_argument(
        "--format",
        dest="export_format",
        required=True,
        choices=[fmt.value for fmt in ExportFormat],
        help="Target artifact format: adr, compose, prometheus, terraform, or k8s."
    )
    export_parser.add_argument(
        "-f",
        "--flow",
        type=str,
        default=None,
        help="Optional name of a specific flow to evaluate before exporting."
    )
    export_parser.add_argument(
        "-p",
        "--percentile",
        choices=[Percentile.P50.value, Percentile.P95.value],
        default=Percentile.P95.value,
        help="Latency percentile for analysis metrics embedded in exports (default: p95)."
    )
    export_parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Optional output file path; prints artifact to stdout if omitted."
    )
    return parser

def handle_compare(
    args: argparse.Namespace,
    pipeline: SLAFlowPipeline,
    formatter: ReportFormatter,
    graph_serializer: GraphSerializer
) -> int:
    """
    Execute the 'compare' subcommand, evaluating baseline vs candidate architectures.

    Args:
        args (argparse.Namespace): Parsed CLI arguments containing 'baseline' and 'candidate'.
        pipeline (SLAFlowPipeline): Orchestrator instance for running analysis.
        formatter (ReportFormatter): Formatter instance for terminal or JSON output.
        graph_serializer (GraphSerializer): Unused graph serializer matching command handler signature.

    Returns:
        int: Process exit code (0 = pass, 1 = violation/regression, 2 = error/--strict critical).
    """
    _ = graph_serializer
    percentile = Percentile(getattr(args, "percentile", Percentile.P95.value))
    use_json = bool(getattr(args, "json", False))
    strict = bool(getattr(args, "strict", False))

    try:
        baseline_bundle = pipeline.analyze_file(
            args.baseline, flow_name=args.flow, percentile=percentile
        )
    except SLAFlowException as err:
        print(f"[BASELINE] {formatter.format_error(err)}", file=sys.stderr)
        return int(ExitCode.ERROR)
    except (OSError, UnicodeDecodeError) as err:
        print(f"[BASELINE] {formatter.format_file_error(args.baseline, err)}", file=sys.stderr)
        return int(ExitCode.ERROR)

    try:
        candidate_bundle = pipeline.analyze_file(
            args.candidate, flow_name=args.flow, percentile=percentile
        )
    except SLAFlowException as err:
        print(f"[CANDIDATE] {formatter.format_error(err)}", file=sys.stderr)
        return int(ExitCode.ERROR)
    except (OSError, UnicodeDecodeError) as err:
        print(f"[CANDIDATE] {formatter.format_file_error(args.candidate, err)}", file=sys.stderr)
        return int(ExitCode.ERROR)

    report = ArchitectureComparator().compare(baseline_bundle, candidate_bundle)

    if use_json:
        print(formatter.format_comparison_json(report), file=sys.stdout)
    else:
        print(
            formatter.format_comparison_report(
                report,
                baseline_label=str(args.baseline),
                candidate_label=str(args.candidate)
            ),
            file=sys.stdout
        )

    if strict and report.candidate_critical_findings > 0:
        return int(ExitCode.ERROR)
    if not candidate_bundle.is_compliant or report.is_regression:
        return int(ExitCode.SLA_VIOLATION)
    return int(ExitCode.PASS)

def handle_export(
    args: argparse.Namespace,
    pipeline: SLAFlowPipeline,
    formatter: ReportFormatter,
    graph_serializer: GraphSerializer
) -> int:
    """
    Execute the 'export' subcommand, writing the generated DevOps artifact to stdout or a file.

    Args:
        args (argparse.Namespace): Parsed CLI arguments containing 'file', 'export_format', and optional 'output'.
        pipeline (SLAFlowPipeline): Orchestrator instance for running analysis.
        formatter (ReportFormatter): Formatter instance for error diagnostics.
        graph_serializer (GraphSerializer): Unused graph serializer matching command handler signature.

    Returns:
        int: Process exit code (0 = exported cleanly, 2 = compilation or file I/O error).
    """
    _ = graph_serializer
    percentile = Percentile(getattr(args, "percentile", Percentile.P95.value))
    export_format = ExportFormat(args.export_format)

    try:
        bundle = pipeline.analyze_file(args.file, flow_name=args.flow, percentile=percentile)
    except SLAFlowException as err:
        print(formatter.format_error(err), file=sys.stderr)
        return int(ExitCode.ERROR)
    except (OSError, UnicodeDecodeError) as err:
        print(formatter.format_file_error(args.file, err), file=sys.stderr)
        return int(ExitCode.ERROR)

    artifact = ArchitectureExporter(catalog=pipeline.catalog).export(bundle, export_format)
    output_path: Path | None = getattr(args, "output", None)

    if output_path is not None:
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(artifact.content, encoding="utf-8")
        except OSError as err:
            print(formatter.format_file_error(output_path, err), file=sys.stderr)
            return int(ExitCode.ERROR)
        print(f"Exported {export_format.value} artifact to '{output_path}'.", file=sys.stdout)
    else:
        print(artifact.content, file=sys.stdout, end="")

    return int(ExitCode.PASS)

def handle_analyze(
    args: argparse.Namespace,
    pipeline: SLAFlowPipeline,
    formatter: ReportFormatter,
    graph_serializer: GraphSerializer
) -> int:
    """
    Execute the 'analyze' subcommand, writing output to stdout or errors to stderr.

    Args:
        args (argparse.Namespace): Parsed CLI arguments.
        pipeline (SLAFlowPipeline): Orchestrator instance for running the analysis.
        formatter (ReportFormatter): Formatter instance for terminal or JSON output.
        graph_serializer (GraphSerializer): Serializer for React Flow graph output.

    Returns:
        int: Process exit code matching ExitCode contract (0, 1, or 2).
    """
    percentile = Percentile(getattr(args, "percentile", Percentile.P95.value))
    use_json = bool(getattr(args, "json", False))

    try:
        bundle = pipeline.analyze_file(args.file, flow_name=args.flow, percentile=percentile)
    except SLAFlowException as err:
        print(formatter.format_error(err), file=sys.stderr)
        return int(ExitCode.ERROR)
    except (OSError, UnicodeDecodeError) as err:
        print(formatter.format_file_error(args.file, err), file=sys.stderr)
        return int(ExitCode.ERROR)

    if use_json:
        active_result = bundle.results[0] if bundle.results else None
        graph_payload = graph_serializer.serialize(
            ast=bundle.ast,
            cost_result=bundle.cost_result,
            active_result=active_result
        )
        print(formatter.format_json_report(bundle, graph_payload), file=sys.stdout)
    else:
        include_bom = bool(bundle.ast.nodes) or bundle.cost_result.total_monthly_cost > Decimal("0.00")
        print(
            formatter.format_report(
                bundle.results,
                cost_result=bundle.cost_result,
                include_bom=include_bom,
                findings=bundle.findings
            ),
            file=sys.stdout
        )

    strict = bool(getattr(args, "strict", False))
    has_critical_findings = any(f.severity == LintSeverity.CRITICAL for f in bundle.findings)
    if strict and has_critical_findings:
        return int(ExitCode.ERROR)

    if not bundle.results or bundle.is_compliant:
        return int(ExitCode.PASS)

    return int(ExitCode.SLA_VIOLATION)


def main(argv: list[str] | None = None) -> int:
    """
    Run the SLA-Flow CLI entry point and return an integer process exit code.

    Args:
        argv (list[str] | None): Optional list of CLI arguments; defaults to sys.argv[1:].

    Returns:
        int: Exit code (0 = pass, 1 = contract violation, 2 = error).
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    pipeline = SLAFlowPipeline()
    formatter = ReportFormatter()
    graph_serializer = GraphSerializer(catalog=pipeline.catalog)

    command_handlers = {
        "analyze": handle_analyze,
        "compare": handle_compare,
        "export": handle_export,
    }

    handler = command_handlers.get(args.command)
    if handler is None:
        print(f"[ERROR] Unknown command '{args.command}'.", file=sys.stderr)
        return int(ExitCode.ERROR)

    return handler(args, pipeline, formatter, graph_serializer)