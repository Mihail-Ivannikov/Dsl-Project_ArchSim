from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from sla_flow.ast_nodes import (
    ArchitectureNode,
    ComponentDefNode,
    ConnectionDefNode,
    NodeDefNode
)
from sla_flow.catalog import CloudCatalog, ServiceProfile
from sla_flow.cost_engine import CostBreakdownItem, CostResult
from sla_flow.engine import ExecutionResult, TraceItemType
from sla_flow.exceptions import SLAExecutionError


class GraphSerializer:
    DEFAULT_AVAILABILITY_PCT = Decimal("99.9")

    def __init__(self, catalog: CloudCatalog | None = None) -> None:
        self.catalog = catalog if catalog is not None else CloudCatalog.default()

    def serialize(
        self,
        ast: ArchitectureNode,
        cost_result: CostResult,
        active_result: ExecutionResult | None = None
    ) -> dict[str, Any]:
        """
        Convert a validated architecture AST, cost result, and optional active flow trace into React Flow JSON.

        Args:
            ast (ArchitectureNode): Validated architecture syntax tree.
            cost_result (CostResult): Computed monthly cost breakdown across all units.
            active_result (ExecutionResult | None): Optional active flow evaluation for path and bottleneck flags.

        Returns:
            dict[str, Any]: JSON-serializable dictionary with 'nodes' and 'edges' lists.

        Raises:
            SLAExecutionError: If an unvalidated connection cannot resolve its network latency.
        """
        cost_map = {item.node_name: item for item in cost_result.items}

        active_nodes: set[str] = set()
        active_edges: set[str] = set()
        async_edges: set[str] = set()
        cached_edges: set[str] = set()
        bottleneck_node: str | None = None
        bottleneck_edge: str | None = None

        if active_result is not None:
            if active_result.active_nodes:
                active_nodes = set(active_result.active_nodes)
            else:
                active_nodes = {
                    self._strip_miss_suffix(item.name)
                    for item in active_result.trace
                    if item.item_type == TraceItemType.COMPONENT
                }

            if active_result.active_edges:
                active_edges = set(active_result.active_edges)
            else:
                active_edges = {
                    self._strip_miss_suffix(item.name)
                    for item in active_result.trace
                    if item.item_type == TraceItemType.CONNECTION
                }

            async_edges = set(active_result.async_edges)
            cached_edges = set(active_result.cached_edges)

            clean_bottleneck = self._strip_miss_suffix(active_result.bottleneck.name)
            if active_result.bottleneck.item_type == TraceItemType.COMPONENT:
                bottleneck_node = clean_bottleneck
            else:
                bottleneck_edge = clean_bottleneck

        nodes: list[dict[str, Any]] = []
        for node in ast.nodes:
            nodes.append(
                self._serialize_cloud_node(
                    node=node,
                    cost_item=cost_map.get(node.name),
                    active_nodes=active_nodes,
                    bottleneck_node=bottleneck_node
                )
            )

        for comp in ast.components:
            nodes.append(
                self._serialize_component_node(
                    comp=comp,
                    cost_item=cost_map.get(comp.name),
                    active_nodes=active_nodes,
                    bottleneck_node=bottleneck_node
                )
            )

        edges = [
            self._serialize_edge(conn, active_edges, async_edges, cached_edges, bottleneck_edge)
            for conn in ast.connections
        ]

        return {
            "nodes": nodes,
            "edges": edges,
        }

    def _serialize_cloud_node(
        self,
        node: NodeDefNode,
        cost_item: CostBreakdownItem | None,
        active_nodes: set[str],
        bottleneck_node: str | None
    ) -> dict[str, Any]:
        """
        Serialize a cloud or custom NodeDefNode into a React Flow node dictionary.

        Args:
            node (NodeDefNode): Node declaration from the AST.
            cost_item (CostBreakdownItem | None): Matching BOM entry for the node.
            active_nodes (set[str]): Node names traversed in the active flow.
            bottleneck_node (str | None): Name of the bottleneck node, if applicable.

        Returns:
            dict[str, Any]: React Flow-compatible node dictionary.
        """
        profile: ServiceProfile | None = None
        if node.provider is not None and node.service is not None:
            profile = self.catalog.get_service(node.provider, node.service)

        provider = node.provider if node.provider is not None else "custom"
        service = node.service if node.service is not None else "custom"
        category = profile.category if profile is not None else "custom"

        if profile is not None:
            icon = profile.icon
            specs = profile.specs
        else:
            if node.runtime is not None and "docker" in node.runtime.lower():
                icon = "docker"
            else:
                icon = "custom-node"
            specs = f"{node.storage_gb}GB storage" if node.storage_gb > 0 else "Custom node"

        if node.latency_override is not None:
            latency_p50 = node.latency_override
            latency_p95 = node.latency_override
        elif profile is not None:
            latency_p50 = profile.base_latency_p50
            latency_p95 = profile.base_latency_p95
        else:
            latency_p50 = 0
            latency_p95 = 0

        base_avail = (
            node.availability_override
            if node.availability_override is not None
            else (profile.availability_pct if profile is not None else self.DEFAULT_AVAILABILITY_PCT)
        )
        a_n = base_avail / Decimal("100")
        eff_avail = ((Decimal("1") - (Decimal("1") - a_n) ** node.replicas) * Decimal("100")).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )

        monthly_cost = float(cost_item.total_cost) if cost_item is not None else 0.0
        is_cost_override = (
            cost_item.is_override if cost_item is not None else (node.cost_override is not None)
        )

        return {
            "id": node.name,
            "type": "cloudNode",
            "position": {"x": 0, "y": 0},
            "data": {
                "label": node.name,
                "kind": "node",
                "provider": provider,
                "service": service,
                "category": category,
                "icon": icon,
                "runtime": node.runtime,
                "port": node.port,
                "replicas": node.replicas,
                "availability_pct": float(eff_avail),
                "specs": specs,
                "storage_gb": node.storage_gb,
                "monthly_cost": monthly_cost,
                "is_cost_override": is_cost_override,
                "latency_p50": latency_p50,
                "latency_p95": latency_p95,
                "is_active_in_flow": node.name in active_nodes,
                "is_bottleneck": node.name == bottleneck_node,
            },
        }

    @staticmethod
    def _serialize_component_node(
        comp: ComponentDefNode,
        cost_item: CostBreakdownItem | None,
        active_nodes: set[str],
        bottleneck_node: str | None
    ) -> dict[str, Any]:
        """
        Serialize a legacy v1 ComponentDefNode into a React Flow node dictionary.

        Args:
            comp (ComponentDefNode): Component declaration from the AST.
            cost_item (CostBreakdownItem | None): Matching BOM entry for the component.
            active_nodes (set[str]): Node names traversed in the active flow.
            bottleneck_node (str | None): Name of the bottleneck node, if applicable.

        Returns:
            dict[str, Any]: React Flow-compatible node dictionary.
        """
        monthly_cost = float(cost_item.total_cost) if cost_item is not None else 0.0

        return {
            "id": comp.name,
            "type": "cloudNode",
            "position": {"x": 0, "y": 0},
            "data": {
                "label": comp.name,
                "kind": "component",
                "provider": "custom",
                "service": "component",
                "category": "component",
                "icon": "legacy-component",
                "runtime": None,
                "port": None,
                "replicas": 1,
                "availability_pct": 99.9,
                "specs": "Legacy component",
                "storage_gb": 0,
                "monthly_cost": monthly_cost,
                "is_cost_override": True,
                "latency_p50": comp.latency,
                "latency_p95": comp.latency,
                "is_active_in_flow": comp.name in active_nodes,
                "is_bottleneck": comp.name == bottleneck_node,
            },
        }

    def _serialize_edge(
        self,
        conn: ConnectionDefNode,
        active_edges: set[str],
        async_edges: set[str],
        cached_edges: set[str],
        bottleneck_edge: str | None
    ) -> dict[str, Any]:
        """
        Serialize a ConnectionDefNode into a React Flow edge dictionary.

        Args:
            conn (ConnectionDefNode): Connection declaration from the AST.
            active_edges (set[str]): Edge labels traversed in the active flow.
            async_edges (set[str]): Edge labels traversed asynchronously.
            cached_edges (set[str]): Edge labels participating in cached steps.
            bottleneck_edge (str | None): Label of the bottleneck connection, if applicable.

        Returns:
            dict[str, Any]: React Flow-compatible edge dictionary.
        """
        latency_ms = self._resolve_connection_latency(conn)
        edge_key = f"{conn.source} -> {conn.target}"
        is_active = edge_key in active_edges

        return {
            "id": f"{conn.source}->{conn.target}",
            "source": conn.source,
            "target": conn.target,
            "type": "smoothstep",
            "animated": is_active,
            "data": {
                "network": conn.network,
                "latency_ms": latency_ms,
                "is_active_in_flow": is_active,
                "is_bottleneck": edge_key == bottleneck_edge,
                "is_async": edge_key in async_edges,
                "is_cached": edge_key in cached_edges,
            },
        }

    def _resolve_connection_latency(self, conn: ConnectionDefNode) -> int:
        """
        Resolve explicit or catalog-backed network latency for a connection.

        Args:
            conn (ConnectionDefNode): Connection AST node.

        Returns:
            int: Connection latency in milliseconds.

        Raises:
            SLAExecutionError: If the network profile or latency is missing.
        """
        if conn.latency is not None:
            return conn.latency

        if conn.network is not None:
            net_profile = self.catalog.get_network(conn.network)
            if net_profile is None:
                raise SLAExecutionError(f"Network profile '{conn.network}' not found in catalog.")
            return net_profile.latency_ms

        raise SLAExecutionError(
            f"Connection '{conn.source} -> {conn.target}' has neither latency nor network profile."
        )

    @staticmethod
    def _strip_miss_suffix(label: str) -> str:
        """
        Remove the ' [miss]' suffix from cached fallback trace item labels.

        Args:
            label (str): Trace item label.

        Returns:
            str: Underlying node or edge label.
        """
        if label.endswith(" [miss]"):
            return label[:-7]
        return label