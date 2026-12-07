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


@dataclass(frozen=True, kw_only=True)
class ContractNode(ASTNode):
    max_latency: int


@dataclass(frozen=True, kw_only=True)
class BudgetContractNode(ASTNode):
    max_monthly_cost: Decimal


@dataclass(frozen=True, kw_only=True)
class FlowDefNode(ASTNode):
    name: str
    steps: list[StepNode]
    sla_contract: ContractNode | None = None
    budget_contract: BudgetContractNode | None = None

    def __init__(
        self,
        *,
        line: int,
        column: int,
        name: str,
        steps: list[StepNode],
        sla_contract: ContractNode | None = None,
        budget_contract: BudgetContractNode | None = None,
        contract: ContractNode | None = None
    ) -> None:
        """
        Initialize an immutable FlowDefNode supporting both v2 and legacy v1 contract keywords.

        Args:
            line (int): 1-based source line number.
            column (int): 1-based source column number.
            name (str): Declared flow identifier.
            steps (list[StepNode]): Sequential flow steps.
            sla_contract (ContractNode | None): Optional latency SLA contract.
            budget_contract (BudgetContractNode | None): Optional monthly budget contract.
            contract (ContractNode | None): Legacy v1 alias for sla_contract.

        Raises:
            ValueError: If both sla_contract and legacy contract are provided simultaneously.
        """
        if sla_contract is not None and contract is not None:
            raise ValueError("Cannot specify both 'sla_contract' and legacy 'contract'.")

        resolved_sla = sla_contract if sla_contract is not None else contract

        object.__setattr__(self, "line", line)
        object.__setattr__(self, "column", column)
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "steps", steps)
        object.__setattr__(self, "sla_contract", resolved_sla)
        object.__setattr__(self, "budget_contract", budget_contract)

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