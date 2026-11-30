from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from sla_flow.ast_nodes import ArchitectureNode, ComponentDefNode, NodeDefNode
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


@dataclass(frozen=True)
class CostResult:
    total_monthly_cost: Decimal
    items: list[CostBreakdownItem]
    most_expensive_node: CostBreakdownItem | None


class CostEngine:
    CENT = Decimal("0.01")

    def __init__(self, catalog: CloudCatalog | None = None) -> None:
        self.catalog = catalog if catalog is not None else CloudCatalog.default()

    def calculate(self, ast: ArchitectureNode) -> CostResult:
        """
        Calculate the provisioned monthly cost and Bill of Materials for the architecture AST.

        Args:
            ast (ArchitectureNode): The validated architecture AST.

        Returns:
            CostResult: Immutable total monthly cost, itemized BOM, and top cost driver.

        Raises:
            SLAExecutionError: If an unvalidated node cannot resolve catalog pricing.
        """
        items: list[CostBreakdownItem] = []

        for node in ast.nodes:
            items.append(self._calculate_node_cost(node))

        for comp in ast.components:
            items.append(self._calculate_component_cost(comp))

        total_monthly_cost = self._quantize(
            sum((item.total_cost for item in items), Decimal("0.00"))
        )
        most_expensive_node = max(items, key=lambda item: item.total_cost) if items else None

        return CostResult(
            total_monthly_cost=total_monthly_cost,
            items=items,
            most_expensive_node=most_expensive_node
        )

    def _calculate_node_cost(self, node: NodeDefNode) -> CostBreakdownItem:
        """
        Compute the monthly cost breakdown item for a cloud or custom NodeDefNode.

        Args:
            node (NodeDefNode): Node declaration AST node.

        Returns:
            CostBreakdownItem: Quantized monthly cost breakdown for the node.

        Raises:
            SLAExecutionError: If catalog lookup fails on a node without an explicit cost override.
        """
        if node.cost_override is not None:
            base_cost = self._quantize(node.cost_override)
            storage_cost = Decimal("0.00")
            total_cost = base_cost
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
                is_override=True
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

        base_cost = self._quantize(profile.monthly_base_cost)
        storage_cost = self._quantize(Decimal(node.storage_gb) * profile.storage_cost_per_gb)
        total_cost = self._quantize(base_cost + storage_cost)

        return CostBreakdownItem(
            node_name=node.name,
            provider=node.provider,
            service=node.service,
            base_cost=base_cost,
            storage_gb=node.storage_gb,
            storage_cost=storage_cost,
            total_cost=total_cost,
            is_override=False
        )

    @staticmethod
    def _calculate_component_cost(comp: ComponentDefNode) -> CostBreakdownItem:
        """
        Build a zero-cost BOM entry for a legacy v1 ComponentDefNode.

        Args:
            comp (ComponentDefNode): Legacy component AST node.

        Returns:
            CostBreakdownItem: Zero-cost breakdown entry representing the local component.
        """
        return CostBreakdownItem(
            node_name=comp.name,
            provider="custom",
            service="component",
            base_cost=Decimal("0.00"),
            storage_gb=0,
            storage_cost=Decimal("0.00"),
            total_cost=Decimal("0.00"),
            is_override=True
        )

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