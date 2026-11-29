from sla_flow.ast_nodes import (
    ArchitectureNode,
    ComponentDefNode,
    ConnectionDefNode,
    FlowDefNode
)
from sla_flow.exceptions import SLASemanticError, SLAErrorCollection


class SemanticAnalyzer:
    def __init__(self) -> None:
        self.components: dict[str, ComponentDefNode] = {}
        self.connections: dict[tuple[str, str], ConnectionDefNode] = {}
        self.flows: dict[str, FlowDefNode] = {}
        self.errors: list[SLASemanticError] = []

    def analyze(self, ast: ArchitectureNode) -> ArchitectureNode:
        """
        Analyze the Abstract Syntax Tree for domain logic and referential integrity.
        
        Args:
            ast (ArchitectureNode): The parsed architecture syntax tree.
            
        Returns:
            ArchitectureNode: The unmodified AST, returned if all validations pass.
            
        Raises:
            SLAErrorCollection: Raised if one or more semantic violations are found.
        """
        self.components = {}
        self.connections = {}
        self.flows = {}
        self.errors = []

        self._register_components(ast.components)
        self._register_connections(ast.connections)
        self._register_and_validate_flows(ast.flows)

        if self.errors:
            raise SLAErrorCollection(self.errors)

        return ast

    def _register_components(self, components: list[ComponentDefNode]) -> None:
        """
        Register components in the symbol table and validate their properties.
        """
        for comp in components:
            if comp.latency < 0:
                self.errors.append(SLASemanticError(
                    f"Component '{comp.name}' latency cannot be negative ({comp.latency}ms).",
                    comp.line, comp.column
                ))

            if comp.name in self.components:
                self.errors.append(SLASemanticError(
                    f"Duplicate component declaration: '{comp.name}'.",
                    comp.line, comp.column
                ))
            else:
                self.components[comp.name] = comp

    def _register_connections(self, connections: list[ConnectionDefNode]) -> None:
        """
        Register connections, validate their properties, and check endpoint existence.
        """
        for conn in connections:
            if conn.latency < 0:
                self.errors.append(SLASemanticError(
                    f"Connection '{conn.source} -> {conn.target}' latency cannot be negative ({conn.latency}ms).",
                    conn.line, conn.column
                ))

            if conn.source not in self.components:
                self.errors.append(SLASemanticError(
                    f"Connection references undeclared source component '{conn.source}'.",
                    conn.line, conn.column
                ))
                
            if conn.target not in self.components:
                self.errors.append(SLASemanticError(
                    f"Connection references undeclared target component '{conn.target}'.",
                    conn.line, conn.column
                ))

            conn_key = (conn.source, conn.target)
            if conn_key in self.connections:
                self.errors.append(SLASemanticError(
                    f"Duplicate connection declaration: '{conn.source} -> {conn.target}'.",
                    conn.line, conn.column
                ))
            else:
                self.connections[conn_key] = conn

    def _register_and_validate_flows(self, flows: list[FlowDefNode]) -> None:
        """
        Register flows, validate SLA constraints, and ensure step referential integrity.
        """
        for flow in flows:
            if flow.name in self.flows:
                self.errors.append(SLASemanticError(
                    f"Duplicate flow declaration: '{flow.name}'.",
                    flow.line, flow.column
                ))
            else:
                self.flows[flow.name] = flow

            if flow.contract.max_latency <= 0:
                self.errors.append(SLASemanticError(
                    f"Flow '{flow.name}' SLA max latency must be greater than zero.",
                    flow.contract.line, flow.contract.column
                ))

            for step in flow.steps:
                source_exists = step.source in self.components
                target_exists = step.target in self.components

                if not source_exists:
                    self.errors.append(SLASemanticError(
                        f"Step references undeclared source component '{step.source}'.",
                        step.line, step.column
                    ))
                if not target_exists:
                    self.errors.append(SLASemanticError(
                        f"Step references undeclared target component '{step.target}'.",
                        step.line, step.column
                    ))

                if source_exists and target_exists:
                    conn_key = (step.source, step.target)
                    if conn_key not in self.connections:
                        self.errors.append(SLASemanticError(
                            f"Flow step relies on undeclared connection '{step.source} -> {step.target}'.",
                            step.line, step.column
                        ))