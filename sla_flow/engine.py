from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from sla_flow.ast_nodes import (
    ArchitectureNode,
    ComponentDefNode,
    ConnectionDefNode,
    FlowDefNode,
    NodeDefNode
)
from sla_flow.catalog import CloudCatalog
from sla_flow.cost_engine import CostBreakdownItem, CostEngine, CostResult
from sla_flow.exceptions import SLAExecutionError


class TraceItemType(Enum):
    COMPONENT = "component"
    CONNECTION = "connection"


class Percentile(Enum):
    P50 = "p50"
    P95 = "p95"


@dataclass(frozen=True)
class TraceItem:
    name: str
    item_type: TraceItemType
    latency: int


@dataclass(frozen=True)
class ExecutionResult:
    flow_name: str
    total_latency: int
    max_allowed: int | None
    is_sla_met: bool | None
    bottleneck: TraceItem
    trace: list[TraceItem]
    total_latency_p50: int = 0
    total_latency_p95: int = 0
    evaluated_percentile: Percentile = Percentile.P95
    total_monthly_cost: Decimal = Decimal("0.00")
    max_budget: Decimal | None = None
    is_budget_met: bool | None = None
    cost_breakdown: list[CostBreakdownItem] = field(default_factory=list)

    @property
    def is_compliant(self) -> bool:
        """
        Determine whether all declared SLA and Budget contracts are satisfied.

        Returns:
            bool: True if neither SLA nor Budget contract was violated.
        """
        return (self.is_sla_met is not False) and (self.is_budget_met is not False)


class ExecutionEngine:
    def __init__(
        self,
        catalog: CloudCatalog | None = None,
        cost_engine: CostEngine | None = None
    ) -> None:
        self.catalog = catalog if catalog is not None else CloudCatalog.default()
        self.cost_engine = cost_engine if cost_engine is not None else CostEngine(self.catalog)
        self.symbols: dict[str, ComponentDefNode | NodeDefNode] = {}
        self.connections: dict[tuple[str, str], ConnectionDefNode] = {}
        self.flows: dict[str, FlowDefNode] = {}

    def evaluate(
        self,
        ast: ArchitectureNode,
        flow_name: str,
        percentile: Percentile = Percentile.P95
    ) -> ExecutionResult:
        """
        Evaluate a single named flow within the validated architecture AST.

        Args:
            ast (ArchitectureNode): The validated architecture AST.
            flow_name (str): The name of the flow to simulate.
            percentile (Percentile): Target latency percentile for SLA evaluation.

        Returns:
            ExecutionResult: Immutable latency metrics, cost breakdown, contract verdicts, and trace.

        Raises:
            SLAExecutionError: If the target flow does not exist or cannot be executed.
        """
        self._build_context(ast)
        if flow_name not in self.flows:
            raise SLAExecutionError(f"Flow '{flow_name}' not found in architecture.")

        cost_result = self.cost_engine.calculate(ast)
        return self._execute_flow(flow_name, percentile, cost_result)

    def evaluate_all(
        self,
        ast: ArchitectureNode,
        percentile: Percentile = Percentile.P95
    ) -> list[ExecutionResult]:
        """
        Evaluate all flows declared in the validated architecture AST in declaration order.

        Args:
            ast (ArchitectureNode): The validated architecture AST.
            percentile (Percentile): Target latency percentile for SLA evaluation.

        Returns:
            list[ExecutionResult]: Ordered list of execution results for every flow.

        Raises:
            SLAExecutionError: If any flow cannot be executed.
        """
        self._build_context(ast)
        if not ast.flows:
            return []

        cost_result = self.cost_engine.calculate(ast)
        return [self._execute_flow(flow.name, percentile, cost_result) for flow in ast.flows]

    def _build_context(self, ast: ArchitectureNode) -> None:
        """
        Reset internal state and index AST declarations into O(1) lookup tables.

        Args:
            ast (ArchitectureNode): The architecture AST to index.
        """
        self.symbols = {}
        for comp in ast.components:
            self.symbols[comp.name] = comp
        for node in ast.nodes:
            self.symbols[node.name] = node

        self.connections = {(conn.source, conn.target): conn for conn in ast.connections}
        self.flows = {flow.name: flow for flow in ast.flows}

    def _execute_flow(
        self,
        flow_name: str,
        percentile: Percentile,
        cost_result: CostResult
    ) -> ExecutionResult:
        """
        Execute dual-percentile latency simulation and budget validation for a resolved flow.

        Args:
            flow_name (str): The name of the flow to execute.
            percentile (Percentile): Active percentile used for SLA compliance and trace output.
            cost_result (CostResult): Precomputed architecture-wide monthly cost breakdown.

        Returns:
            ExecutionResult: Computed latency, cost, contract status, bottleneck, and trace.

        Raises:
            SLAExecutionError: If the flow is missing, has no steps, or references unresolvable symbols.
        """
        if flow_name not in self.flows:
            raise SLAExecutionError(f"Flow '{flow_name}' not found in architecture.")

        flow = self.flows[flow_name]
        if not flow.steps:
            raise SLAExecutionError(f"Flow '{flow_name}' contains no steps to execute.")

        total_p50, trace_p50 = self._compute_trace(flow, Percentile.P50)
        total_p95, trace_p95 = self._compute_trace(flow, Percentile.P95)

        if percentile == Percentile.P50:
            active_total = total_p50
            active_trace = trace_p50
        else:
            active_total = total_p95
            active_trace = trace_p95

        max_allowed = flow.sla_contract.max_latency if flow.sla_contract is not None else None
        is_sla_met = (active_total <= max_allowed) if max_allowed is not None else None

        max_budget = flow.budget_contract.max_monthly_cost if flow.budget_contract is not None else None
        is_budget_met = (
            (cost_result.total_monthly_cost <= max_budget) if max_budget is not None else None
        )

        bottleneck = max(active_trace, key=lambda item: item.latency)

        return ExecutionResult(
            flow_name=flow.name,
            total_latency=active_total,
            max_allowed=max_allowed,
            is_sla_met=is_sla_met,
            bottleneck=bottleneck,
            trace=active_trace,
            total_latency_p50=total_p50,
            total_latency_p95=total_p95,
            evaluated_percentile=percentile,
            total_monthly_cost=cost_result.total_monthly_cost,
            max_budget=max_budget,
            is_budget_met=is_budget_met,
            cost_breakdown=cost_result.items
        )

    def _compute_trace(self, flow: FlowDefNode, percentile: Percentile) -> tuple[int, list[TraceItem]]:
        """
        Compute sequential latency sum and discrete trace items for a single percentile.

        Args:
            flow (FlowDefNode): Flow AST node to traverse.
            percentile (Percentile): Latency percentile (P50 or P95) to resolve.

        Returns:
            tuple[int, list[TraceItem]]: Total sequential latency and discrete trace list.
        """
        initial_comp_name = flow.steps[0].source
        initial_latency = self._get_symbol_latency(initial_comp_name, percentile)
        total_latency = initial_latency

        trace: list[TraceItem] = [
            TraceItem(
                name=initial_comp_name,
                item_type=TraceItemType.COMPONENT,
                latency=initial_latency
            )
        ]

        for step in flow.steps:
            conn_latency = self._get_connection_latency(step.source, step.target)
            total_latency += conn_latency
            trace.append(TraceItem(
                name=f"{step.source} -> {step.target}",
                item_type=TraceItemType.CONNECTION,
                latency=conn_latency
            ))

            target_latency = self._get_symbol_latency(step.target, percentile)
            total_latency += target_latency
            trace.append(TraceItem(
                name=step.target,
                item_type=TraceItemType.COMPONENT,
                latency=target_latency
            ))

        return total_latency, trace

    def _get_symbol_latency(self, symbol_name: str, percentile: Percentile) -> int:
        """
        Retrieve processing latency for a registered component or cloud/custom node.

        Args:
            symbol_name (str): Component or node identifier.
            percentile (Percentile): Target percentile for catalog-backed cloud nodes.

        Returns:
            int: Processing latency in milliseconds.

        Raises:
            SLAExecutionError: If the symbol is absent or its latency cannot be resolved.
        """
        if symbol_name not in self.symbols:
            raise SLAExecutionError(f"Component '{symbol_name}' not found in execution context.")

        symbol = self.symbols[symbol_name]
        if isinstance(symbol, ComponentDefNode):
            return symbol.latency

        if symbol.latency_override is not None:
            return symbol.latency_override

        if symbol.provider is not None and symbol.service is not None:
            profile = self.catalog.get_service(symbol.provider, symbol.service)
            if profile is not None:
                return profile.base_latency_p50 if percentile == Percentile.P50 else profile.base_latency_p95

        if symbol.cost_override is not None:
            return 0

        raise SLAExecutionError(f"Node '{symbol_name}' latency cannot be resolved from catalog or override.")

    def _get_connection_latency(self, source: str, target: str) -> int:
        """
        Retrieve network latency for a registered connection from explicit value or catalog profile.

        Args:
            source (str): Source component or node name.
            target (str): Target component or node name.

        Returns:
            int: Connection network latency in milliseconds.

        Raises:
            SLAExecutionError: If the connection or its network profile is not registered.
        """
        conn_key = (source, target)
        if conn_key not in self.connections:
            raise SLAExecutionError(f"Connection '{source} -> {target}' not found in execution context.")

        conn = self.connections[conn_key]
        if conn.latency is not None:
            return conn.latency

        if conn.network is not None:
            net_profile = self.catalog.get_network(conn.network)
            if net_profile is None:
                raise SLAExecutionError(f"Network profile '{conn.network}' not found in catalog.")
            return net_profile.latency_ms

        raise SLAExecutionError(f"Connection '{source} -> {target}' has neither latency nor network profile.")