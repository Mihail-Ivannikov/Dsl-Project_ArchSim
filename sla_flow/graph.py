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
        bottleneck_node: str | None = None
        bottleneck_edge: str | None = None

        if active_result is not None:
            active_nodes = {
                item.name
                for item in active_result.trace
                if item.item_type == TraceItemType.COMPONENT
            }
            active_edges = {
                item.name.strip()
                for item in active_result.trace
                if item.item_type == TraceItemType.CONNECTION
            }

            if active_result.bottleneck.item_type == TraceItemType.COMPONENT:
                bottleneck_node = active_result.bottleneck.name.strip()
            else:
                bottleneck_edge = active_result.bottleneck.name.strip()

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
            self._serialize_edge(conn, active_edges, bottleneck_edge)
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

        if cost_item is not None:
            monthly_cost = float(cost_item.total_cost)
            is_cost_override = cost_item.is_override
        elif node.cost_override is not None:
            monthly_cost = float(node.cost_override)
            is_cost_override = True
        else:
            monthly_cost = 0.0
            is_cost_override = False

        node_name_clean = node.name.strip()

        return {
            "id": node_name_clean,
            "type": "cloudNode",
            "position": {"x": 0, "y": 0},
            "data": {
                "label": node_name_clean,
                "kind": "node",
                "provider": provider,
                "service": service,
                "category": category,
                "icon": icon,
                "runtime": node.runtime,
                "port": getattr(node, "port", None),
                "specs": specs,
                "storage_gb": node.storage_gb,
                "monthly_cost": monthly_cost,
                "is_cost_override": is_cost_override,
                "latency_p50": latency_p50,
                "latency_p95": latency_p95,
                "is_active_in_flow": node_name_clean in active_nodes,
                "is_bottleneck": node_name_clean == bottleneck_node,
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
        comp_name_clean = comp.name.strip()

        return {
            "id": comp_name_clean,
            "type": "cloudNode",
            "position": {"x": 0, "y": 0},
            "data": {
                "label": comp_name_clean,
                "kind": "component",
                "provider": "custom",
                "service": "component",
                "category": "component",
                "icon": "legacy-component",
                "runtime": None,
                "port": None,
                "specs": "Legacy component",
                "storage_gb": 0,
                "monthly_cost": monthly_cost,
                "is_cost_override": True,
                "latency_p50": comp.latency,
                "latency_p95": comp.latency,
                "is_active_in_flow": comp_name_clean in active_nodes,
                "is_bottleneck": comp_name_clean == bottleneck_node,
            },
        }

    def _serialize_edge(
        self,
        conn: ConnectionDefNode,
        active_edges: set[str],
        bottleneck_edge: str | None
    ) -> dict[str, Any]:
        """
        Serialize a ConnectionDefNode into a React Flow edge dictionary.

        Args:
            conn (ConnectionDefNode): Connection declaration from the AST.
            active_edges (set[str]): Edge labels traversed in the active flow.
            bottleneck_edge (str | None): Label of the bottleneck connection, if applicable.

        Returns:
            dict[str, Any]: React Flow-compatible edge dictionary.
        """
        latency_ms = self._resolve_connection_latency(conn)
        src = conn.source.strip()
        tgt = conn.target.strip()
        edge_key = f"{src} -> {tgt}"
        is_active = edge_key in active_edges

        return {
            "id": f"{src}->{tgt}",
            "source": src,
            "target": tgt,
            "type": "smoothstep",
            "animated": is_active,
            "data": {
                "network": conn.network,
                "latency_ms": latency_ms,
                "is_active_in_flow": is_active,
                "is_bottleneck": edge_key == bottleneck_edge,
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