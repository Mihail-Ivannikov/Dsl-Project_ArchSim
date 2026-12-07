from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from sla_flow.ast_nodes import (
    ArchitectureNode,
    AsyncStepNode,
    CachedStepNode,
    ComponentDefNode,
    ConnectionDefNode,
    FlowDefNode,
    FlowItem,
    NodeDefNode,
    ParallelBlockNode,
    SimpleStep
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
class _FlowEvalSnapshot:
    eff_latency: int
    cold_latency: int
    async_lag_ms: int
    trace: list[TraceItem]
    sync_nodes: set[str]
    active_nodes: set[str]
    active_edges: set[str]
    async_edges: set[str]
    cached_edges: set[str]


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
    cold_miss_latency_p50: int = 0
    cold_miss_latency_p95: int = 0
    async_lag_ms: int = 0
    availability_pct: Decimal = Decimal("100.0000")
    min_availability_pct: Decimal | None = None
    is_availability_met: bool | None = None
    downtime_minutes_per_month: Decimal = Decimal("0.00")
    traffic_millions: Decimal = Decimal("0")
    active_nodes: frozenset[str] = field(default_factory=frozenset)
    active_edges: frozenset[str] = field(default_factory=frozenset)
    async_edges: frozenset[str] = field(default_factory=frozenset)
    cached_edges: frozenset[str] = field(default_factory=frozenset)

    @property
    def is_compliant(self) -> bool:
        """
        Determine whether all declared SLA, Budget, and Availability contracts are satisfied.

        Returns:
            bool: True if no declared contract was violated.
        """
        return (
            (self.is_sla_met is not False)
            and (self.is_budget_met is not False)
            and (self.is_availability_met is not False)
        )


class ExecutionEngine:
    DEFAULT_CACHE_HIT = Decimal("0.80")
    DEFAULT_AVAILABILITY_PCT = Decimal("99.9")
    MINUTES_PER_MONTH = Decimal("43200")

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
            ExecutionResult: Immutable latency, availability, cost, contract verdicts, and trace.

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
        Execute dual-percentile latency, composite availability, and budget simulation for a flow.

        Args:
            flow_name (str): The name of the flow to execute.
            percentile (Percentile): Active percentile used for SLA compliance and trace output.
            cost_result (CostResult): Precomputed architecture-wide monthly cost breakdown.

        Returns:
            ExecutionResult: Computed latency, availability, cost, contract status, bottleneck, and trace.

        Raises:
            SLAExecutionError: If the flow is missing, has no steps, or references unresolvable symbols.
        """
        if flow_name not in self.flows:
            raise SLAExecutionError(f"Flow '{flow_name}' not found in architecture.")

        flow = self.flows[flow_name]
        if not flow.items:
            raise SLAExecutionError(f"Flow '{flow_name}' contains no steps to execute.")

        snap_p50 = self._evaluate_flow_items(flow, Percentile.P50)
        snap_p95 = self._evaluate_flow_items(flow, Percentile.P95)

        active_snap = snap_p50 if percentile == Percentile.P50 else snap_p95

        max_allowed = flow.sla_contract.max_latency if flow.sla_contract is not None else None
        is_sla_met = (active_snap.eff_latency <= max_allowed) if max_allowed is not None else None

        max_budget = flow.budget_contract.max_monthly_cost if flow.budget_contract is not None else None
        is_budget_met = (
            (cost_result.total_monthly_cost <= max_budget) if max_budget is not None else None
        )

        availability_pct, downtime_min = self._compute_composite_availability(active_snap.sync_nodes)
        min_avail = (
            flow.availability_contract.min_availability_pct
            if flow.availability_contract is not None
            else None
        )
        is_availability_met = (
            (availability_pct >= min_avail) if min_avail is not None else None
        )

        bottleneck = max(active_snap.trace, key=lambda item: item.latency)

        return ExecutionResult(
            flow_name=flow.name,
            total_latency=active_snap.eff_latency,
            max_allowed=max_allowed,
            is_sla_met=is_sla_met,
            bottleneck=bottleneck,
            trace=active_snap.trace,
            total_latency_p50=snap_p50.eff_latency,
            total_latency_p95=snap_p95.eff_latency,
            evaluated_percentile=percentile,
            total_monthly_cost=cost_result.total_monthly_cost,
            max_budget=max_budget,
            is_budget_met=is_budget_met,
            cost_breakdown=cost_result.items,
            cold_miss_latency_p50=snap_p50.cold_latency,
            cold_miss_latency_p95=snap_p95.cold_latency,
            async_lag_ms=active_snap.async_lag_ms,
            availability_pct=availability_pct,
            min_availability_pct=min_avail,
            is_availability_met=is_availability_met,
            downtime_minutes_per_month=downtime_min,
            traffic_millions=flow.traffic_millions,
            active_nodes=frozenset(active_snap.active_nodes),
            active_edges=frozenset(active_snap.active_edges),
            async_edges=frozenset(active_snap.async_edges),
            cached_edges=frozenset(active_snap.cached_edges),
        )

    def _evaluate_flow_items(
        self,
        flow: FlowDefNode,
        percentile: Percentile
    ) -> _FlowEvalSnapshot:
        """
        Evaluate all executable items in a flow for a single latency percentile.

        Args:
            flow (FlowDefNode): Flow AST node to traverse.
            percentile (Percentile): Latency percentile (P50 or P95).

        Returns:
            _FlowEvalSnapshot: Effective/cold latencies, async lag, critical trace, and topology sets.
        """
        initial_comp_name = self._resolve_initial_source(flow.items[0], flow.name)
        initial_latency = self._get_symbol_latency(initial_comp_name, percentile)

        eff_total = initial_latency
        cold_total = initial_latency
        async_lag = 0

        trace: list[TraceItem] = [
            TraceItem(
                name=initial_comp_name,
                item_type=TraceItemType.COMPONENT,
                latency=initial_latency
            )
        ]
        sync_nodes: set[str] = {initial_comp_name}
        active_nodes: set[str] = {initial_comp_name}
        active_edges: set[str] = set()
        async_edges: set[str] = set()
        cached_edges: set[str] = set()

        for item in flow.items:
            if isinstance(item, ParallelBlockNode):
                if not item.branches:
                    raise SLAExecutionError(f"Parallel block in flow '{flow.name}' contains no branches.")

                branch_snaps = [
                    self._evaluate_simple_steps(branch.steps, percentile, flow.name)
                    for branch in item.branches
                ]
                critical_branch = max(branch_snaps, key=lambda snap: snap.eff_latency)
                max_cold_branch = max(snap.cold_latency for snap in branch_snaps)

                eff_total += critical_branch.eff_latency
                cold_total += max_cold_branch
                trace.extend(critical_branch.trace)

                for b_snap in branch_snaps:
                    async_lag += b_snap.async_lag_ms
                    sync_nodes.update(b_snap.sync_nodes)
                    active_nodes.update(b_snap.active_nodes)
                    active_edges.update(b_snap.active_edges)
                    async_edges.update(b_snap.async_edges)
                    cached_edges.update(b_snap.cached_edges)
            else:
                step_snap = self._evaluate_simple_steps([item], percentile, flow.name)
                eff_total += step_snap.eff_latency
                cold_total += step_snap.cold_latency
                async_lag += step_snap.async_lag_ms
                trace.extend(step_snap.trace)
                sync_nodes.update(step_snap.sync_nodes)
                active_nodes.update(step_snap.active_nodes)
                active_edges.update(step_snap.active_edges)
                async_edges.update(step_snap.async_edges)
                cached_edges.update(step_snap.cached_edges)

        return _FlowEvalSnapshot(
            eff_latency=eff_total,
            cold_latency=cold_total,
            async_lag_ms=async_lag,
            trace=trace,
            sync_nodes=sync_nodes,
            active_nodes=active_nodes,
            active_edges=active_edges,
            async_edges=async_edges,
            cached_edges=cached_edges,
        )

    def _evaluate_simple_steps(
        self,
        steps: list[SimpleStep],
        percentile: Percentile,
        flow_name: str
    ) -> _FlowEvalSnapshot:
        """
        Evaluate a sequential list of sync, async, or cached steps without adding C_initial.

        Args:
            steps (list[SimpleStep]): Ordered step nodes.
            percentile (Percentile): Active percentile for latency lookup.
            flow_name (str): Enclosing flow name for error reporting.

        Returns:
            _FlowEvalSnapshot: Accumulated metrics and trace items for the step list.
        """
        if not steps:
            raise SLAExecutionError(f"Parallel branch in flow '{flow_name}' contains no steps.")

        eff_total = 0
        cold_total = 0
        async_lag = 0
        trace: list[TraceItem] = []
        sync_nodes: set[str] = set()
        active_nodes: set[str] = set()
        active_edges: set[str] = set()
        async_edges: set[str] = set()
        cached_edges: set[str] = set()

        for step in steps:
            if isinstance(step, AsyncStepNode):
                conn_latency = self._get_connection_latency(step.source, step.target)
                target_latency = self._get_symbol_latency(step.target, percentile)
                async_lag += conn_latency + target_latency

                edge_label = f"{step.source} -> {step.target}"
                active_nodes.add(step.source)
                active_nodes.add(step.target)
                active_edges.add(edge_label)
                async_edges.add(edge_label)
                continue

            if isinstance(step, CachedStepNode):
                hit_ratio = self._resolve_cache_hit(step)
                miss_ratio = Decimal("1") - hit_ratio

                cache_net = self._get_connection_latency(step.source, step.cache)
                cache_lat = self._get_symbol_latency(step.cache, percentile)
                l_hit = cache_net + cache_lat

                origin_src = self._resolve_cached_origin_source(step)
                origin_net = self._get_connection_latency(origin_src, step.target)
                origin_lat = self._get_symbol_latency(step.target, percentile)
                l_origin = origin_net + origin_lat

                delta_miss = self._round_ms(miss_ratio * Decimal(l_origin))
                net_weighted = min(delta_miss, self._round_ms(miss_ratio * Decimal(origin_net)))
                origin_weighted = delta_miss - net_weighted

                eff_total += l_hit + delta_miss
                cold_total += l_hit + l_origin

                cache_edge_label = f"{step.source} -> {step.cache}"
                origin_edge_label = f"{origin_src} -> {step.target}"

                trace.append(TraceItem(name=cache_edge_label, item_type=TraceItemType.CONNECTION, latency=cache_net))
                trace.append(TraceItem(name=step.cache, item_type=TraceItemType.COMPONENT, latency=cache_lat))

                if miss_ratio > Decimal("0"):
                    trace.append(
                        TraceItem(
                            name=f"{origin_edge_label} [miss]",
                            item_type=TraceItemType.CONNECTION,
                            latency=net_weighted
                        )
                    )
                    trace.append(
                        TraceItem(
                            name=f"{step.target} [miss]",
                            item_type=TraceItemType.COMPONENT,
                            latency=origin_weighted
                        )
                    )

                sync_nodes.add(step.source)
                sync_nodes.add(step.cache)
                if miss_ratio > Decimal("0"):
                    sync_nodes.add(step.target)

                active_nodes.update({step.source, step.cache, step.target})
                active_edges.update({cache_edge_label, origin_edge_label})
                cached_edges.update({cache_edge_label, origin_edge_label})
                continue

            conn_latency = self._get_connection_latency(step.source, step.target)
            target_latency = self._get_symbol_latency(step.target, percentile)
            eff_total += conn_latency + target_latency
            cold_total += conn_latency + target_latency

            edge_label = f"{step.source} -> {step.target}"
            trace.append(TraceItem(name=edge_label, item_type=TraceItemType.CONNECTION, latency=conn_latency))
            trace.append(TraceItem(name=step.target, item_type=TraceItemType.COMPONENT, latency=target_latency))

            sync_nodes.add(step.source)
            sync_nodes.add(step.target)
            active_nodes.add(step.source)
            active_nodes.add(step.target)
            active_edges.add(edge_label)

        return _FlowEvalSnapshot(
            eff_latency=eff_total,
            cold_latency=cold_total,
            async_lag_ms=async_lag,
            trace=trace,
            sync_nodes=sync_nodes,
            active_nodes=active_nodes,
            active_edges=active_edges,
            async_edges=async_edges,
            cached_edges=cached_edges,
        )

    def _compute_composite_availability(self, sync_nodes: set[str]) -> tuple[Decimal, Decimal]:
        """
        Compute composite serial availability percentage and monthly downtime minutes.

        Args:
            sync_nodes (set[str]): Distinct synchronous dependency node names in the flow.

        Returns:
            tuple[Decimal, Decimal]: Composite availability percentage (4 decimals) and monthly downtime minutes.
        """
        a_flow = Decimal("1")
        for name in sorted(sync_nodes):
            base_pct = self._get_symbol_availability_pct(name)
            replicas = self._get_symbol_replicas(name)
            a_n = base_pct / Decimal("100")
            effective_a_n = Decimal("1") - (Decimal("1") - a_n) ** replicas
            a_flow *= effective_a_n

        availability_pct = (a_flow * Decimal("100")).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        downtime_minutes = ((Decimal("1") - a_flow) * self.MINUTES_PER_MONTH).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        return availability_pct, downtime_minutes

    def _get_symbol_availability_pct(self, symbol_name: str) -> Decimal:
        """
        Resolve base single-instance availability percentage for a symbol.

        Args:
            symbol_name (str): Component or node identifier.

        Returns:
            Decimal: Base availability percentage in (0, 100].
        """
        symbol = self.symbols.get(symbol_name)
        if symbol is None or isinstance(symbol, ComponentDefNode):
            return self.DEFAULT_AVAILABILITY_PCT

        if symbol.availability_override is not None:
            return symbol.availability_override

        if symbol.provider is not None and symbol.service is not None:
            profile = self.catalog.get_service(symbol.provider, symbol.service)
            if profile is not None:
                return profile.availability_pct

        return self.DEFAULT_AVAILABILITY_PCT

    def _get_symbol_replicas(self, symbol_name: str) -> int:
        """
        Retrieve replica count for a symbol (1 for legacy components).

        Args:
            symbol_name (str): Component or node identifier.

        Returns:
            int: Replica count (>= 1).
        """
        symbol = self.symbols.get(symbol_name)
        if isinstance(symbol, NodeDefNode):
            return symbol.replicas
        return 1

    def _resolve_cache_hit(self, step: CachedStepNode) -> Decimal:
        """
        Resolve effective cache hit ratio for a CachedStepNode.

        Args:
            step (CachedStepNode): Cached step AST node.

        Returns:
            Decimal: Hit ratio in [0, 1].
        """
        if step.cache_hit is not None:
            return step.cache_hit
        cache_sym = self.symbols.get(step.cache)
        if isinstance(cache_sym, NodeDefNode) and cache_sym.cache_hit is not None:
            return cache_sym.cache_hit
        return self.DEFAULT_CACHE_HIT

    def _resolve_cached_origin_source(self, step: CachedStepNode) -> str:
        """
        Determine whether origin connection is cache-aside (source -> target) or read-through (cache -> target).

        Args:
            step (CachedStepNode): Cached step AST node.

        Returns:
            str: Origin connection source symbol name.

        Raises:
            SLAExecutionError: If neither origin connection exists in context.
        """
        if (step.source, step.target) in self.connections:
            return step.source
        if (step.cache, step.target) in self.connections:
            return step.cache
        raise SLAExecutionError(
            f"Cached step origin connection '{step.source} -> {step.target}' "
            f"or '{step.cache} -> {step.target}' not found in execution context."
        )

    @staticmethod
    def _resolve_initial_source(first_item: FlowItem, flow_name: str) -> str:
        """
        Extract the initial entry component/node from the first flow item.

        Args:
            first_item (FlowItem): First AST item in the flow.
            flow_name (str): Enclosing flow name for diagnostics.

        Returns:
            str: Initial symbol name.

        Raises:
            SLAExecutionError: If a leading parallel block has no branches or steps.
        """
        if isinstance(first_item, ParallelBlockNode):
            if not first_item.branches or not first_item.branches[0].steps:
                raise SLAExecutionError(f"Flow '{flow_name}' starts with an empty parallel block.")
            return first_item.branches[0].steps[0].source
        return first_item.source

    @staticmethod
    def _round_ms(value: Decimal) -> int:
        """
        Round a fractional Decimal millisecond value to the nearest integer using ROUND_HALF_UP.

        Args:
            value (Decimal): Fractional millisecond value.

        Returns:
            int: Rounded integer milliseconds.
        """
        return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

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