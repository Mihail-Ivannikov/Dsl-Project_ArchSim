from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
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
    SimpleStep,
    StepNode
)
from sla_flow.catalog import CloudCatalog
from sla_flow.cost_engine import CostResult
from sla_flow.engine import ExecutionResult


class LintSeverity(Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


SEVERITY_RANK: dict[LintSeverity, int] = {
    LintSeverity.CRITICAL: 0,
    LintSeverity.WARNING: 1,
    LintSeverity.INFO: 2,
}


@dataclass(frozen=True)
class LintFinding:
    rule_id: str
    severity: LintSeverity
    message: str
    remediation: str
    line: int
    column: int
    target: str


class ArchitectureLinter:
    SPOF_CATEGORIES: frozenset[str] = frozenset({
        "compute",
        "database",
        "cache",
        "load_balancer",
    })

    SENSITIVE_PORTS: dict[int, str] = {
        5432: "PostgreSQL",
        3306: "MySQL",
        1433: "MSSQL",
        6379: "Redis",
        27017: "MongoDB",
        80: "HTTP (Insecure)",
    }

    WAN_NETWORKS: frozenset[str] = frozenset({
        "public-to-vpc",
        "cross-region",
    })

    DATABASE_KEYWORDS: tuple[str, ...] = (
        "db",
        "sql",
        "postgres",
        "mysql",
        "mongo",
        "rds",
    )

    HIGH_TRAFFIC_THRESHOLD = Decimal("10")
    DEFAULT_CACHE_HIT = Decimal("0.80")

    def __init__(self, catalog: CloudCatalog | None = None) -> None:
        self.catalog = catalog if catalog is not None else CloudCatalog.default()

    def lint(
        self,
        ast: ArchitectureNode,
        cost_result: CostResult,
        execution_results: list[ExecutionResult]
    ) -> list[LintFinding]:
        """
        Audit a validated architecture AST and simulation outputs against rules ARCH-001 through ARCH-006.

        Args:
            ast (ArchitectureNode): Validated architecture syntax tree.
            cost_result (CostResult): Computed architecture-wide monthly cost breakdown.
            execution_results (list[ExecutionResult]): Evaluated flow execution results.

        Returns:
            list[LintFinding]: Deterministically sorted list of architectural audit findings.
        """
        _ = execution_results
        nodes_by_name = {node.name: node for node in ast.nodes}
        components_by_name = {comp.name: comp for comp in ast.components}
        connections_by_key = {(conn.source, conn.target): conn for conn in ast.connections}

        findings: list[LintFinding] = []
        findings.extend(self._check_orphaned_paid_resources(ast, cost_result, nodes_by_name))
        findings.extend(self._check_single_points_of_failure(ast, nodes_by_name))
        findings.extend(self._check_sensitive_port_exposure(ast, nodes_by_name))
        findings.extend(
            self._check_timeout_inversions(ast, nodes_by_name, components_by_name, connections_by_key)
        )
        findings.extend(self._check_multihop_cross_region(ast, connections_by_key))
        findings.extend(self._check_high_traffic_uncached_db(ast, nodes_by_name))

        findings.sort(
            key=lambda f: (SEVERITY_RANK[f.severity], f.rule_id, f.line, f.column, f.target)
        )
        return findings

    def _check_orphaned_paid_resources(
        self,
        ast: ArchitectureNode,
        cost_result: CostResult,
        nodes_by_name: dict[str, NodeDefNode]
    ) -> list[LintFinding]:
        """
        Detect paid resources with zero connections and zero flow steps (ARCH-001).

        Args:
            ast (ArchitectureNode): Validated architecture AST.
            cost_result (CostResult): Computed BOM cost breakdown.
            nodes_by_name (dict[str, NodeDefNode]): Node lookup table.

        Returns:
            list[LintFinding]: ARCH-001 findings.
        """
        used_symbols: set[str] = set()
        for conn in ast.connections:
            used_symbols.add(conn.source)
            used_symbols.add(conn.target)

        for flow in ast.flows:
            for step in self._iter_simple_steps(flow.items):
                used_symbols.add(step.source)
                used_symbols.add(step.target)
                if isinstance(step, CachedStepNode):
                    used_symbols.add(step.cache)

        findings: list[LintFinding] = []
        for item in cost_result.items:
            if item.total_cost > Decimal("0.00") and item.node_name not in used_symbols:
                node = nodes_by_name.get(item.node_name)
                line = node.line if node is not None else ast.line
                col = node.column if node is not None else ast.column
                findings.append(
                    LintFinding(
                        rule_id="ARCH-001",
                        severity=LintSeverity.WARNING,
                        message=(
                            f"Node '{item.node_name}' incurs ${item.total_cost:.2f}/month "
                            "but has no connections or flow steps."
                        ),
                        remediation=(
                            f"Connect '{item.node_name}' to an execution flow or remove it "
                            f"to save ${item.total_cost:.2f}/month."
                        ),
                        line=line,
                        column=col,
                        target=item.node_name,
                    )
                )
        return findings

    def _check_single_points_of_failure(
        self,
        ast: ArchitectureNode,
        nodes_by_name: dict[str, NodeDefNode]
    ) -> list[LintFinding]:
        """
        Detect single-replica non-managed nodes on synchronous request paths (ARCH-002).

        Args:
            ast (ArchitectureNode): Validated architecture AST.
            nodes_by_name (dict[str, NodeDefNode]): Node lookup table.

        Returns:
            list[LintFinding]: ARCH-002 CRITICAL findings.
        """
        sync_nodes: set[str] = set()
        for flow in ast.flows:
            if not flow.items:
                continue
            entry = self._resolve_initial_source(flow.items[0])
            if entry is not None:
                sync_nodes.add(entry)
            for step in self._iter_simple_steps(flow.items):
                if isinstance(step, AsyncStepNode):
                    continue
                sync_nodes.add(step.source)
                if isinstance(step, CachedStepNode):
                    sync_nodes.add(step.cache)
                    hit_ratio = self._resolve_cache_hit(step, nodes_by_name)
                    if hit_ratio < Decimal("1"):
                        sync_nodes.add(step.target)
                else:
                    sync_nodes.add(step.target)

        findings: list[LintFinding] = []
        for name in sorted(sync_nodes):
            node = nodes_by_name.get(name)
            if node is None or node.replicas != 1:
                continue

            category: str | None = None
            if node.provider is not None and node.service is not None:
                profile = self.catalog.get_service(node.provider, node.service)
                if profile is not None:
                    category = profile.category

            if category is not None and category not in self.SPOF_CATEGORIES:
                continue

            findings.append(
                LintFinding(
                    rule_id="ARCH-002",
                    severity=LintSeverity.CRITICAL,
                    message=(
                        f"Node '{node.name}' is a Single Point of Failure on a synchronous "
                        "request path with replicas: 1."
                    ),
                    remediation=(
                        f"Set 'replicas: 2' or higher on '{node.name}' to eliminate single-instance outages."
                    ),
                    line=node.line,
                    column=node.column,
                    target=node.name,
                )
            )
        return findings

    def _check_sensitive_port_exposure(
        self,
        ast: ArchitectureNode,
        nodes_by_name: dict[str, NodeDefNode]
    ) -> list[LintFinding]:
        """
        Detect sensitive database, cache, or plaintext HTTP ports exposed over WAN links (ARCH-003).

        Args:
            ast (ArchitectureNode): Validated architecture AST.
            nodes_by_name (dict[str, NodeDefNode]): Node lookup table.

        Returns:
            list[LintFinding]: ARCH-003 CRITICAL findings.
        """
        findings: list[LintFinding] = []
        for conn in ast.connections:
            if conn.network not in self.WAN_NETWORKS:
                continue
            target_node = nodes_by_name.get(conn.target)
            if target_node is None or target_node.port not in self.SENSITIVE_PORTS:
                continue

            port = target_node.port
            service_label = self.SENSITIVE_PORTS[port]
            edge_target = f"{conn.source} -> {conn.target}"
            findings.append(
                LintFinding(
                    rule_id="ARCH-003",
                    severity=LintSeverity.CRITICAL,
                    message=(
                        f"Sensitive port {port} ({service_label}) on '{conn.target}' "
                        f"is exposed over WAN boundary '{conn.network}'."
                    ),
                    remediation=(
                        f"Route traffic to '{conn.target}' through a private 'vpc-internal' link "
                        "behind an API gateway or load balancer, or enforce TLS on port 443."
                    ),
                    line=conn.line,
                    column=conn.column,
                    target=edge_target,
                )
            )
        return findings

    def _check_timeout_inversions(
        self,
        ast: ArchitectureNode,
        nodes_by_name: dict[str, NodeDefNode],
        components_by_name: dict[str, ComponentDefNode],
        connections_by_key: dict[tuple[str, str], ConnectionDefNode]
    ) -> list[LintFinding]:
        """
        Detect retry-amplified timeout breaches and nested synchronous timeout inversions (ARCH-004).

        Args:
            ast (ArchitectureNode): Validated architecture AST.
            nodes_by_name (dict[str, NodeDefNode]): Node lookup table.
            components_by_name (dict[str, ComponentDefNode]): Legacy component lookup table.
            connections_by_key (dict[tuple[str, str], ConnectionDefNode]): Connection lookup table.

        Returns:
            list[LintFinding]: ARCH-004 WARNING findings.
        """
        findings: list[LintFinding] = []

        for flow in ast.flows:
            for step in self._iter_simple_steps(flow.items):
                if step.timeout_ms is None:
                    continue
                step_p95 = self._resolve_step_p95_latency(
                    step, nodes_by_name, components_by_name, connections_by_key
                )
                worst_case = (1 + step.retries) * step_p95
                if step.timeout_ms < worst_case:
                    edge_target = f"{step.source} -> {step.target}"
                    findings.append(
                        LintFinding(
                            rule_id="ARCH-004",
                            severity=LintSeverity.WARNING,
                            message=(
                                f"Step '{edge_target}' timeout ({step.timeout_ms}ms) is shorter than "
                                f"worst-case p95 duration ({worst_case}ms with {step.retries} retries)."
                            ),
                            remediation=(
                                f"Increase timeout on '{edge_target}' to at least {worst_case}ms "
                                "or reduce retry count to prevent retry storms."
                            ),
                            line=step.line,
                            column=step.column,
                            target=edge_target,
                        )
                    )

            findings.extend(self._check_nested_timeout_pairs(flow.items))

        return findings

    def _check_nested_timeout_pairs(self, items: list[FlowItem]) -> list[LintFinding]:
        """
        Detect nested synchronous call chains (A -> B followed by B -> C) where upstream timeout <= downstream timeout.

        Args:
            items (list[FlowItem]): Ordered executable flow items.

        Returns:
            list[LintFinding]: Pairwise ARCH-004 WARNING findings.
        """
        findings: list[LintFinding] = []

        def check_pair(upstream: SimpleStep, downstream: SimpleStep) -> None:
            if isinstance(upstream, AsyncStepNode) or isinstance(downstream, AsyncStepNode):
                return
            if upstream.timeout_ms is None or downstream.timeout_ms is None:
                return
            if upstream.target != downstream.source:
                return
            if upstream.timeout_ms <= downstream.timeout_ms:
                up_label = f"{upstream.source} -> {upstream.target}"
                down_label = f"{downstream.source} -> {downstream.target}"
                findings.append(
                    LintFinding(
                        rule_id="ARCH-004",
                        severity=LintSeverity.WARNING,
                        message=(
                            f"Timeout inversion: upstream '{up_label}' ({upstream.timeout_ms}ms) "
                            f"<= downstream '{down_label}' ({downstream.timeout_ms}ms)."
                        ),
                        remediation=(
                            f"Set upstream timeout on '{up_label}' strictly greater than "
                            f"downstream timeout ({downstream.timeout_ms}ms)."
                        ),
                        line=upstream.line,
                        column=upstream.column,
                        target=up_label,
                    )
                )

        prev_sync_step: SimpleStep | None = None
        for item in items:
            if isinstance(item, ParallelBlockNode):
                for branch in item.branches:
                    if prev_sync_step is not None and branch.steps:
                        check_pair(prev_sync_step, branch.steps[0])
                    for idx in range(len(branch.steps) - 1):
                        check_pair(branch.steps[idx], branch.steps[idx + 1])
                prev_sync_step = None
            else:
                if prev_sync_step is not None:
                    check_pair(prev_sync_step, item)
                prev_sync_step = None if isinstance(item, AsyncStepNode) else item

        return findings

    def _check_multihop_cross_region(
        self,
        ast: ArchitectureNode,
        connections_by_key: dict[tuple[str, str], ConnectionDefNode]
    ) -> list[LintFinding]:
        """
        Detect flows chaining two or more synchronous cross-region WAN hops (ARCH-005).

        Args:
            ast (ArchitectureNode): Validated architecture AST.
            connections_by_key (dict[tuple[str, str], ConnectionDefNode]): Connection lookup table.

        Returns:
            list[LintFinding]: ARCH-005 WARNING findings.
        """
        cross_region_profile = self.catalog.get_network("cross-region")
        hop_ms = cross_region_profile.latency_ms if cross_region_profile is not None else 75

        findings: list[LintFinding] = []
        for flow in ast.flows:
            cross_region_count = 0
            for step in self._iter_simple_steps(flow.items):
                if isinstance(step, AsyncStepNode):
                    continue
                if isinstance(step, CachedStepNode):
                    cache_conn = connections_by_key.get((step.source, step.cache))
                    if cache_conn is not None and cache_conn.network == "cross-region":
                        cross_region_count += 1
                    origin_conn = (
                        connections_by_key.get((step.source, step.target))
                        or connections_by_key.get((step.cache, step.target))
                    )
                    if origin_conn is not None and origin_conn.network == "cross-region":
                        cross_region_count += 1
                else:
                    conn = connections_by_key.get((step.source, step.target))
                    if conn is not None and conn.network == "cross-region":
                        cross_region_count += 1

            if cross_region_count >= 2:
                findings.append(
                    LintFinding(
                        rule_id="ARCH-005",
                        severity=LintSeverity.WARNING,
                        message=(
                            f"Flow '{flow.name}' traverses {cross_region_count} synchronous "
                            f"cross-region WAN hops (~{cross_region_count * hop_ms}ms WAN overhead)."
                        ),
                        remediation=(
                            "Colocate tightly coupled services in the same region or "
                            "decouple remote calls with 'async step' queues."
                        ),
                        line=flow.line,
                        column=flow.column,
                        target=flow.name,
                    )
                )
        return findings

    def _check_high_traffic_uncached_db(
        self,
        ast: ArchitectureNode,
        nodes_by_name: dict[str, NodeDefNode]
    ) -> list[LintFinding]:
        """
        Detect high-traffic flows (>= 10M req/mo) hitting database nodes directly without caching (ARCH-006).

        Args:
            ast (ArchitectureNode): Validated architecture AST.
            nodes_by_name (dict[str, NodeDefNode]): Node lookup table.

        Returns:
            list[LintFinding]: ARCH-006 WARNING findings.
        """
        findings: list[LintFinding] = []
        for flow in ast.flows:
            if flow.traffic_millions < self.HIGH_TRAFFIC_THRESHOLD:
                continue

            for step in self._iter_simple_steps(flow.items):
                if not isinstance(step, StepNode):
                    continue
                target_node = nodes_by_name.get(step.target)
                if target_node is None or not self._is_database_node(target_node):
                    continue

                edge_target = f"{step.source} -> {step.target}"
                findings.append(
                    LintFinding(
                        rule_id="ARCH-006",
                        severity=LintSeverity.WARNING,
                        message=(
                            f"High-traffic flow '{flow.name}' ({flow.traffic_millions}M/month) "
                            f"queries database '{step.target}' directly without caching."
                        ),
                        remediation=(
                            f"Add a cache layer via 'cached step {step.source} -> Cache -> {step.target}' "
                            "to protect database capacity."
                        ),
                        line=step.line,
                        column=step.column,
                        target=edge_target,
                    )
                )
        return findings

    def _is_database_node(self, node: NodeDefNode) -> bool:
        """
        Determine whether a NodeDefNode represents a database tier.

        Args:
            node (NodeDefNode): Node declaration from the AST.

        Returns:
            bool: True if catalog category is 'database' or custom service name indicates a database.
        """
        if node.provider is not None and node.service is not None:
            profile = self.catalog.get_service(node.provider, node.service)
            if profile is not None:
                return profile.category == "database"
            lowered = node.service.lower()
            return any(kw in lowered for kw in self.DATABASE_KEYWORDS)
        return False

    def _resolve_step_p95_latency(
        self,
        step: SimpleStep,
        nodes_by_name: dict[str, NodeDefNode],
        components_by_name: dict[str, ComponentDefNode],
        connections_by_key: dict[tuple[str, str], ConnectionDefNode]
    ) -> int:
        """
        Resolve worst-case single-attempt p95 latency for a step.

        Args:
            step (SimpleStep): Sync, async, or cached step node.
            nodes_by_name (dict[str, NodeDefNode]): Node lookup table.
            components_by_name (dict[str, ComponentDefNode]): Legacy component lookup table.
            connections_by_key (dict[tuple[str, str], ConnectionDefNode]): Connection lookup table.

        Returns:
            int: Worst-case single-attempt p95 latency in milliseconds.
        """
        def conn_ms(src: str, tgt: str) -> int:
            conn = connections_by_key.get((src, tgt))
            if conn is None:
                return 0
            if conn.latency is not None:
                return conn.latency
            if conn.network is not None:
                net = self.catalog.get_network(conn.network)
                if net is not None:
                    return net.latency_ms
            return 0

        def sym_p95(name: str) -> int:
            comp = components_by_name.get(name)
            if comp is not None:
                return comp.latency
            node = nodes_by_name.get(name)
            if node is None:
                return 0
            if node.latency_override is not None:
                return node.latency_override
            if node.provider is not None and node.service is not None:
                profile = self.catalog.get_service(node.provider, node.service)
                if profile is not None:
                    return profile.base_latency_p95
            return 0

        if isinstance(step, CachedStepNode):
            origin_src = step.source if (step.source, step.target) in connections_by_key else step.cache
            return (
                conn_ms(step.source, step.cache)
                + sym_p95(step.cache)
                + conn_ms(origin_src, step.target)
                + sym_p95(step.target)
            )
        return conn_ms(step.source, step.target) + sym_p95(step.target)

    @classmethod
    def _resolve_cache_hit(
        cls,
        step: CachedStepNode,
        nodes_by_name: dict[str, NodeDefNode]
    ) -> Decimal:
        """
        Resolve effective cache hit ratio for a CachedStepNode.

        Args:
            step (CachedStepNode): Cached step AST node.
            nodes_by_name (dict[str, NodeDefNode]): Node lookup table.

        Returns:
            Decimal: Effective hit ratio in [0, 1].
        """
        if step.cache_hit is not None:
            return step.cache_hit
        cache_node = nodes_by_name.get(step.cache)
        if cache_node is not None and cache_node.cache_hit is not None:
            return cache_node.cache_hit
        return cls.DEFAULT_CACHE_HIT

    @staticmethod
    def _resolve_initial_source(first_item: FlowItem) -> str | None:
        """
        Extract the initial entry node name from the first item in a flow.

        Args:
            first_item (FlowItem): First AST item in a flow.

        Returns:
            str | None: Entry symbol name or None if empty.
        """
        if isinstance(first_item, ParallelBlockNode):
            if first_item.branches and first_item.branches[0].steps:
                return first_item.branches[0].steps[0].source
            return None
        return first_item.source

    @staticmethod
    def _iter_simple_steps(items: list[FlowItem]) -> Iterator[SimpleStep]:
        """
        Yield every SimpleStep across top-level flow items and nested parallel branches.

        Args:
            items (list[FlowItem]): Flow items to traverse.

        Yields:
            SimpleStep: Individual sync, async, or cached step AST nodes.
        """
        for item in items:
            if isinstance(item, ParallelBlockNode):
                for branch in item.branches:
                    yield from branch.steps
            else:
                yield item