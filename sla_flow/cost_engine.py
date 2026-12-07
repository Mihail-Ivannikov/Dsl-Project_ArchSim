from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from sla_flow.ast_nodes import (
    ArchitectureNode,
    AsyncStepNode,
    CachedStepNode,
    ComponentDefNode,
    FlowItem,
    NodeDefNode,
    ParallelBlockNode,
    SimpleStep
)
from sla_flow.catalog import CloudCatalog
from sla_flow.exceptions import SLAExecutionError


@dataclass(frozen=True)
class CostBreakdownItem:
    node_name: str
    provider: str
    service: str
    base_cost: Decimal
    storage_gb: int
    storage_cost: Decimal
    total_cost: Decimal
    is_override: bool
    replicas: int = 1
    request_cost: Decimal = Decimal("0.00")
    egress_cost: Decimal = Decimal("0.00")


@dataclass(frozen=True)
class CostResult:
    total_monthly_cost: Decimal
    items: list[CostBreakdownItem]
    most_expensive_node: CostBreakdownItem | None

    @property
    def total_request_cost(self) -> Decimal:
        """
        Compute the sum of traffic-based request fees across all BOM items.

        Returns:
            Decimal: Total monthly request cost quantized to cents.
        """
        return sum((item.request_cost for item in self.items), Decimal("0.00")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    @property
    def total_egress_cost(self) -> Decimal:
        """
        Compute the sum of network egress transfer fees across all BOM items.

        Returns:
            Decimal: Total monthly egress cost quantized to cents.
        """
        return sum((item.egress_cost for item in self.items), Decimal("0.00")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )


class CostEngine:
    CENT = Decimal("0.01")
    DEFAULT_CACHE_HIT = Decimal("0.80")

    def __init__(self, catalog: CloudCatalog | None = None) -> None:
        self.catalog = catalog if catalog is not None else CloudCatalog.default()

    def calculate(self, ast: ArchitectureNode) -> CostResult:
        """
        Calculate provisioned, replica-scaled, traffic request, and egress monthly costs.

        Args:
            ast (ArchitectureNode): The validated architecture AST.

        Returns:
            CostResult: Immutable total monthly cost, itemized BOM, and top cost driver.

        Raises:
            SLAExecutionError: If an unvalidated node cannot resolve catalog pricing.
        """
        request_millions_by_node, raw_egress_by_node = self._accumulate_traffic_costs(ast)
        items: list[CostBreakdownItem] = []

        for node in ast.nodes:
            items.append(
                self._calculate_node_cost(
                    node=node,
                    request_millions=request_millions_by_node.get(node.name, Decimal("0")),
                    raw_egress=raw_egress_by_node.get(node.name, Decimal("0"))
                )
            )

        for comp in ast.components:
            items.append(
                self._calculate_component_cost(
                    comp=comp,
                    raw_egress=raw_egress_by_node.get(comp.name, Decimal("0"))
                )
            )

        total_monthly_cost = self._quantize(
            sum((item.total_cost for item in items), Decimal("0.00"))
        )
        most_expensive_node = max(items, key=lambda item: item.total_cost) if items else None

        return CostResult(
            total_monthly_cost=total_monthly_cost,
            items=items,
            most_expensive_node=most_expensive_node
        )

    def _accumulate_traffic_costs(
        self,
        ast: ArchitectureNode
    ) -> tuple[dict[str, Decimal], dict[str, Decimal]]:
        """
        Accumulate monthly request volume (in millions) and raw egress USD per node across all flows.

        Args:
            ast (ArchitectureNode): Architecture AST containing nodes, connections, and flows.

        Returns:
            tuple[dict[str, Decimal], dict[str, Decimal]]: Per-node request millions and raw egress cost.
        """
        request_millions: dict[str, Decimal] = {}
        egress_usd: dict[str, Decimal] = {}

        nodes_by_name: dict[str, NodeDefNode] = {node.name: node for node in ast.nodes}
        connections = {(conn.source, conn.target): conn for conn in ast.connections}

        def add_requests(node_name: str, amount_m: Decimal) -> None:
            if amount_m > Decimal("0"):
                request_millions[node_name] = request_millions.get(node_name, Decimal("0")) + amount_m

        def add_egress(src: str, tgt: str, payload_kb: int, traffic_m: Decimal, scale: Decimal) -> None:
            if payload_kb <= 0 or traffic_m <= Decimal("0") or scale <= Decimal("0"):
                return
            conn = connections.get((src, tgt))
            if conn is None or conn.network is None:
                return
            net_profile = self.catalog.get_network(conn.network)
            if net_profile is None or net_profile.egress_cost_per_gb <= Decimal("0"):
                return
            # SI cloud billing: 1 GB = 1,000,000 KB -> payload_kb * traffic_millions * scale GB
            transfer_gb = Decimal(payload_kb) * traffic_m * scale
            egress_usd[src] = egress_usd.get(src, Decimal("0")) + (
                transfer_gb * net_profile.egress_cost_per_gb
            )

        def process_step(step: SimpleStep, traffic_m: Decimal) -> None:
            if isinstance(step, CachedStepNode):
                hit_ratio = self._resolve_cache_hit(step, nodes_by_name)
                miss_ratio = Decimal("1") - hit_ratio

                add_requests(step.cache, traffic_m)
                add_egress(step.source, step.cache, step.payload_kb, traffic_m, Decimal("1"))

                add_requests(step.target, traffic_m * miss_ratio)
                origin_src = step.source if (step.source, step.target) in connections else step.cache
                add_egress(origin_src, step.target, step.payload_kb, traffic_m, miss_ratio)
                return

            add_requests(step.target, traffic_m)
            add_egress(step.source, step.target, step.payload_kb, traffic_m, Decimal("1"))

        for flow in ast.flows:
            if flow.traffic_millions <= Decimal("0") or not flow.items:
                continue

            entry_source = self._resolve_initial_source(flow.items[0])
            if entry_source is not None:
                add_requests(entry_source, flow.traffic_millions)

            for item in flow.items:
                if isinstance(item, ParallelBlockNode):
                    for branch in item.branches:
                        for step in branch.steps:
                            process_step(step, flow.traffic_millions)
                else:
                    process_step(item, flow.traffic_millions)

        return request_millions, egress_usd

    def _calculate_node_cost(
        self,
        node: NodeDefNode,
        request_millions: Decimal,
        raw_egress: Decimal
    ) -> CostBreakdownItem:
        """
        Compute the quantized monthly cost breakdown item for a cloud or custom NodeDefNode.

        Args:
            node (NodeDefNode): Node declaration AST node.
            request_millions (Decimal): Monthly request volume hitting this node in millions.
            raw_egress (Decimal): Unrounded outbound network egress cost attributed to this node.

        Returns:
            CostBreakdownItem: Quantized monthly cost breakdown for the node.

        Raises:
            SLAExecutionError: If catalog lookup fails on a node without an explicit cost override.
        """
        replicas = node.replicas
        egress_cost = self._quantize(raw_egress)

        if node.cost_override is not None:
            base_cost = self._quantize(node.cost_override * Decimal(replicas))
            storage_cost = Decimal("0.00")
            request_cost = Decimal("0.00")
            total_cost = self._quantize(base_cost + egress_cost)
            provider = node.provider if node.provider is not None else "custom"
            service = node.service if node.service is not None else "custom"
            return CostBreakdownItem(
                node_name=node.name,
                provider=provider,
                service=service,
                base_cost=base_cost,
                storage_gb=node.storage_gb,
                storage_cost=storage_cost,
                total_cost=total_cost,
                is_override=True,
                replicas=replicas,
                request_cost=request_cost,
                egress_cost=egress_cost
            )

        if node.provider is None or node.service is None:
            raise SLAExecutionError(
                f"Node '{node.name}' lacks provider/service and explicit cost override."
            )

        profile = self.catalog.get_service(node.provider, node.service)
        if profile is None:
            raise SLAExecutionError(
                f"Service '{node.provider}.{node.service}' for node '{node.name}' not found in catalog."
            )

        base_cost = self._quantize(profile.monthly_base_cost * Decimal(replicas))
        storage_cost = self._quantize(
            Decimal(node.storage_gb) * profile.storage_cost_per_gb * Decimal(replicas)
        )
        request_cost = self._quantize(request_millions * profile.cost_per_million_requests)
        total_cost = self._quantize(base_cost + storage_cost + request_cost + egress_cost)

        return CostBreakdownItem(
            node_name=node.name,
            provider=node.provider,
            service=node.service,
            base_cost=base_cost,
            storage_gb=node.storage_gb,
            storage_cost=storage_cost,
            total_cost=total_cost,
            is_override=False,
            replicas=replicas,
            request_cost=request_cost,
            egress_cost=egress_cost
        )

    def _calculate_component_cost(
        self,
        comp: ComponentDefNode,
        raw_egress: Decimal
    ) -> CostBreakdownItem:
        """
        Build a BOM entry for a legacy v1 ComponentDefNode.

        Args:
            comp (ComponentDefNode): Legacy component AST node.
            raw_egress (Decimal): Outbound egress cost if connected to priced network profiles.

        Returns:
            CostBreakdownItem: Breakdown entry representing the local component.
        """
        egress_cost = self._quantize(raw_egress)
        return CostBreakdownItem(
            node_name=comp.name,
            provider="custom",
            service="component",
            base_cost=Decimal("0.00"),
            storage_gb=0,
            storage_cost=Decimal("0.00"),
            total_cost=egress_cost,
            is_override=True,
            replicas=1,
            request_cost=Decimal("0.00"),
            egress_cost=egress_cost
        )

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
            Decimal: Effective cache hit ratio in [0, 1].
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
        Extract the entry node name from the first executable item in a flow.

        Args:
            first_item (FlowItem): First flow item.

        Returns:
            str | None: Entry symbol name, or None if the block has no steps.
        """
        if isinstance(first_item, ParallelBlockNode):
            if first_item.branches and first_item.branches[0].steps:
                return first_item.branches[0].steps[0].source
            return None
        if isinstance(first_item, (AsyncStepNode, CachedStepNode)):
            return first_item.source
        return first_item.source

    @classmethod
    def _quantize(cls, value: Decimal) -> Decimal:
        """
        Round a Decimal value to exact USD cents using ROUND_HALF_UP.

        Args:
            value (Decimal): Monetary amount to quantize.

        Returns:
            Decimal: Amount quantized to two decimal places.
        """
        return value.quantize(cls.CENT, rounding=ROUND_HALF_UP)