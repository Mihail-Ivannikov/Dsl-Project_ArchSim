from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True, kw_only=True)
class ASTNode:
    line: int
    column: int


@dataclass(frozen=True, kw_only=True)
class ComponentDefNode(ASTNode):
    name: str
    latency: int


@dataclass(frozen=True, kw_only=True)
class NodeDefNode(ASTNode):
    name: str
    provider: str | None = None
    service: str | None = None
    runtime: str | None = None
    port: int | None = None
    storage_gb: int = 0
    latency_override: int | None = None
    cost_override: Decimal | None = None
    replicas: int = 1
    availability_override: Decimal | None = None
    cache_hit: Decimal | None = None


@dataclass(frozen=True, kw_only=True)
class ConnectionDefNode(ASTNode):
    source: str
    target: str
    latency: int | None = None
    network: str | None = None


@dataclass(frozen=True, kw_only=True)
class StepNode(ASTNode):
    source: str
    target: str
    timeout_ms: int | None = None
    retries: int = 0
    payload_kb: int = 0


@dataclass(frozen=True, kw_only=True)
class AsyncStepNode(ASTNode):
    source: str
    target: str
    timeout_ms: int | None = None
    retries: int = 0
    payload_kb: int = 0


@dataclass(frozen=True, kw_only=True)
class CachedStepNode(ASTNode):
    source: str
    cache: str
    target: str
    cache_hit: Decimal | None = None
    timeout_ms: int | None = None
    retries: int = 0
    payload_kb: int = 0


SimpleStep = StepNode | AsyncStepNode | CachedStepNode


@dataclass(frozen=True, kw_only=True)
class ParallelBranchNode(ASTNode):
    steps: list[SimpleStep]


@dataclass(frozen=True, kw_only=True)
class ParallelBlockNode(ASTNode):
    branches: list[ParallelBranchNode]


FlowItem = StepNode | AsyncStepNode | CachedStepNode | ParallelBlockNode


@dataclass(frozen=True, kw_only=True)
class ContractNode(ASTNode):
    max_latency: int


@dataclass(frozen=True, kw_only=True)
class BudgetContractNode(ASTNode):
    max_monthly_cost: Decimal


@dataclass(frozen=True, kw_only=True)
class AvailabilityContractNode(ASTNode):
    min_availability_pct: Decimal


@dataclass(frozen=True, kw_only=True)
class FlowDefNode(ASTNode):
    name: str
    steps: list[StepNode]
    sla_contract: ContractNode | None = None
    budget_contract: BudgetContractNode | None = None
    availability_contract: AvailabilityContractNode | None = None
    traffic_millions: Decimal = Decimal("0")
    items: list[FlowItem] = field(default_factory=list)

    def __init__(
        self,
        *,
        line: int,
        column: int,
        name: str,
        steps: list[StepNode] | None = None,
        items: list[FlowItem] | None = None,
        sla_contract: ContractNode | None = None,
        budget_contract: BudgetContractNode | None = None,
        availability_contract: AvailabilityContractNode | None = None,
        traffic_millions: Decimal = Decimal("0"),
        contract: ContractNode | None = None
    ) -> None:
        """
        Initialize an immutable FlowDefNode supporting v3 items/contracts and legacy v1/v2 keywords.

        Args:
            line (int): 1-based source line number.
            column (int): 1-based source column number.
            name (str): Declared flow identifier.
            steps (list[StepNode] | None): Legacy sequential StepNode list.
            items (list[FlowItem] | None): Ordered v3 flow items (sync, async, cached, parallel).
            sla_contract (ContractNode | None): Optional latency SLA contract.
            budget_contract (BudgetContractNode | None): Optional monthly budget contract.
            availability_contract (AvailabilityContractNode | None): Optional availability contract.
            traffic_millions (Decimal): Monthly traffic volume in millions of requests.
            contract (ContractNode | None): Legacy v1 alias for sla_contract.

        Raises:
            ValueError: If both sla_contract and legacy contract are provided simultaneously.
        """
        if sla_contract is not None and contract is not None:
            raise ValueError("Cannot specify both 'sla_contract' and legacy 'contract'.")

        resolved_sla = sla_contract if sla_contract is not None else contract

        if items is not None:
            resolved_items: list[FlowItem] = list(items)
            resolved_steps: list[StepNode] = (
                list(steps)
                if steps is not None
                else [item for item in resolved_items if isinstance(item, StepNode)]
            )
        elif steps is not None:
            resolved_steps = list(steps)
            resolved_items = list(steps)
        else:
            resolved_steps = []
            resolved_items = []

        object.__setattr__(self, "line", line)
        object.__setattr__(self, "column", column)
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "steps", resolved_steps)
        object.__setattr__(self, "sla_contract", resolved_sla)
        object.__setattr__(self, "budget_contract", budget_contract)
        object.__setattr__(self, "availability_contract", availability_contract)
        object.__setattr__(self, "traffic_millions", traffic_millions)
        object.__setattr__(self, "items", resolved_items)

    @property
    def contract(self) -> ContractNode | None:
        """
        Return the SLA latency contract for v1 backward compatibility.

        Returns:
            ContractNode | None: The SLA contract node, or None if not declared.
        """
        return self.sla_contract


@dataclass(frozen=True, kw_only=True)
class ArchitectureNode(ASTNode):
    components: list[ComponentDefNode]
    connections: list[ConnectionDefNode]
    flows: list[FlowDefNode]
    nodes: list[NodeDefNode] = field(default_factory=list)