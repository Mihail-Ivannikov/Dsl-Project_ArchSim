from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class ASTNode:
    line: int
    column: int


@dataclass(frozen=True, kw_only=True)
class ComponentDefNode(ASTNode):
    name: str
    latency: int


@dataclass(frozen=True, kw_only=True)
class ConnectionDefNode(ASTNode):
    source: str
    target: str
    latency: int


@dataclass(frozen=True, kw_only=True)
class StepNode(ASTNode):
    source: str
    target: str


@dataclass(frozen=True, kw_only=True)
class ContractNode(ASTNode):
    max_latency: int


@dataclass(frozen=True, kw_only=True)
class FlowDefNode(ASTNode):
    name: str
    contract: ContractNode
    steps: list[StepNode]


@dataclass(frozen=True, kw_only=True)
class ArchitectureNode(ASTNode):
    components: list[ComponentDefNode]
    connections: list[ConnectionDefNode]
    flows: list[FlowDefNode]
