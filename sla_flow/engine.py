from enum import Enum
from dataclasses import dataclass
from sla_flow.ast_nodes import (
    ArchitectureNode,
    ComponentDefNode,
    ConnectionDefNode,
    FlowDefNode
)
from sla_flow.exceptions import SLAExecutionError


class TraceItemType(Enum):
    COMPONENT = "component"
    CONNECTION = "connection"


@dataclass(frozen=True)
class TraceItem:
    name: str
    item_type: TraceItemType
    latency: int


@dataclass(frozen=True)
class ExecutionResult:
    flow_name: str
    total_latency: int
    max_allowed: int
    is_sla_met: bool
    bottleneck: TraceItem
    trace: list[TraceItem]


class ExecutionEngine:
    def __init__(self) -> None:
        self.components: dict[str, ComponentDefNode] = {}
        self.connections: dict[tuple[str, str], ConnectionDefNode] = {}
        self.flows: dict[str, FlowDefNode] = {}

    def evaluate(self, ast: ArchitectureNode, flow_name: str) -> ExecutionResult:
        """
        Evaluate a single named flow within the validated architecture AST.

        Args:
            ast (ArchitectureNode): The validated architecture AST.
            flow_name (str): The name of the flow to simulate.

        Returns:
            ExecutionResult: Immutable simulation metrics, SLA status, bottleneck, and trace.

        Raises:
            SLAExecutionError: If the target flow does not exist or cannot be executed.
        """
        self._build_context(ast)
        return self._execute_flow(flow_name)

    def evaluate_all(self, ast: ArchitectureNode) -> list[ExecutionResult]:
        """
        Evaluate all flows declared in the validated architecture AST in declaration order.

        Args:
            ast (ArchitectureNode): The validated architecture AST.

        Returns:
            list[ExecutionResult]: Ordered list of execution results for every flow.

        Raises:
            SLAExecutionError: If any flow cannot be executed.
        """
        self._build_context(ast)
        return [self._execute_flow(flow.name) for flow in ast.flows]

    def _build_context(self, ast: ArchitectureNode) -> None:
        """
        Reset internal state and index AST declarations into O(1) lookup tables.

        Args:
            ast (ArchitectureNode): The architecture AST to index.
        """
        self.components = {comp.name: comp for comp in ast.components}
        self.connections = {(conn.source, conn.target): conn for conn in ast.connections}
        self.flows = {flow.name: flow for flow in ast.flows}

    def _execute_flow(self, flow_name: str) -> ExecutionResult:
        """
        Execute the sequential latency accumulation formula for a resolved flow.

        Args:
            flow_name (str): The name of the flow to execute.

        Returns:
            ExecutionResult: Computed latency, SLA compliance, bottleneck, and execution trace.

        Raises:
            SLAExecutionError: If the flow is missing, has no steps, or references missing symbols.
        """
        if flow_name not in self.flows:
            raise SLAExecutionError(f"Flow '{flow_name}' not found in architecture.")

        flow = self.flows[flow_name]
        if not flow.steps:
            raise SLAExecutionError(f"Flow '{flow_name}' contains no steps to execute.")

        initial_comp_name = flow.steps[0].source
        initial_latency = self._get_component_latency(initial_comp_name)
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

            target_latency = self._get_component_latency(step.target)
            total_latency += target_latency
            trace.append(TraceItem(
                name=step.target,
                item_type=TraceItemType.COMPONENT,
                latency=target_latency
            ))

        max_allowed = flow.contract.max_latency
        is_sla_met = total_latency <= max_allowed
        bottleneck = max(trace, key=lambda item: item.latency)

        return ExecutionResult(
            flow_name=flow.name,
            total_latency=total_latency,
            max_allowed=max_allowed,
            is_sla_met=is_sla_met,
            bottleneck=bottleneck,
            trace=trace
        )

    def _get_component_latency(self, component_name: str) -> int:
        """
        Retrieve the processing latency of a registered component.

        Args:
            component_name (str): The name of the component.

        Returns:
            int: Component processing latency in milliseconds.

        Raises:
            SLAExecutionError: If the component is not registered in the context.
        """
        if component_name not in self.components:
            raise SLAExecutionError(f"Component '{component_name}' not found in execution context.")
        return self.components[component_name].latency

    def _get_connection_latency(self, source: str, target: str) -> int:
        """
        Retrieve the network latency of a registered connection.

        Args:
            source (str): Source component name.
            target (str): Target component name.

        Returns:
            int: Connection network latency in milliseconds.

        Raises:
            SLAExecutionError: If the connection is not registered in the context.
        """
        conn_key = (source, target)
        if conn_key not in self.connections:
            raise SLAExecutionError(f"Connection '{source} -> {target}' not found in execution context.")
        return self.connections[conn_key].latency