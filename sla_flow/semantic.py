from decimal import Decimal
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
from sla_flow.exceptions import SLAErrorCollection, SLASemanticError


class SemanticAnalyzer:
    def __init__(self, catalog: CloudCatalog | None = None) -> None:
        self.catalog = catalog if catalog is not None else CloudCatalog.default()
        self.symbols: dict[str, ComponentDefNode | NodeDefNode] = {}
        self.connections: dict[tuple[str, str], ConnectionDefNode] = {}
        self.flows: dict[str, FlowDefNode] = {}
        self.errors: list[SLASemanticError] = []

    @property
    def components(self) -> dict[str, ComponentDefNode]:
        """
        Return registered legacy components for v1 backward compatibility.

        Returns:
            dict[str, ComponentDefNode]: Mapping of component names to ComponentDefNode instances.
        """
        return {
            name: symbol
            for name, symbol in self.symbols.items()
            if isinstance(symbol, ComponentDefNode)
        }

    def analyze(self, ast: ArchitectureNode) -> ArchitectureNode:
        """
        Analyze the Abstract Syntax Tree for domain logic, catalog validity, and referential integrity.

        Args:
            ast (ArchitectureNode): The parsed architecture syntax tree.

        Returns:
            ArchitectureNode: The unmodified AST if all validations pass.

        Raises:
            SLAErrorCollection: If one or more semantic violations are found.
        """
        self.symbols = {}
        self.connections = {}
        self.flows = {}
        self.errors = []

        self._register_components(ast.components)
        self._register_nodes(ast.nodes)
        self._register_connections(ast.connections)
        self._register_and_validate_flows(ast.flows)

        if self.errors:
            raise SLAErrorCollection(self.errors)

        return ast

    def _register_components(self, components: list[ComponentDefNode]) -> None:
        """
        Register legacy components in the unified symbol table and validate latency bounds.

        Args:
            components (list[ComponentDefNode]): Component declarations from the AST.
        """
        for comp in components:
            if comp.latency < 0:
                self.errors.append(SLASemanticError(
                    f"Component '{comp.name}' latency cannot be negative ({comp.latency}ms).",
                    comp.line, comp.column
                ))

            if comp.name in self.symbols:
                existing = self.symbols[comp.name]
                if isinstance(existing, ComponentDefNode):
                    msg = f"Duplicate component declaration: '{comp.name}'."
                else:
                    msg = f"Duplicate symbol declaration: '{comp.name}' conflicts with existing node."
                self.errors.append(SLASemanticError(msg, comp.line, comp.column))
            else:
                self.symbols[comp.name] = comp

    def _register_nodes(self, nodes: list[NodeDefNode]) -> None:
        """
        Register cloud/custom nodes in the unified symbol table and validate catalog and domain rules.

        Args:
            nodes (list[NodeDefNode]): Node declarations from the AST.
        """
        for node in nodes:
            if node.storage_gb < 0:
                self.errors.append(SLASemanticError(
                    f"Node '{node.name}' storage cannot be negative ({node.storage_gb}GB).",
                    node.line, node.column
                ))

            if node.latency_override is not None and node.latency_override < 0:
                self.errors.append(SLASemanticError(
                    f"Node '{node.name}' latency cannot be negative ({node.latency_override}ms).",
                    node.line, node.column
                ))

            if node.port is not None and (node.port < 1 or node.port > 65535):
                self.errors.append(SLASemanticError(
                    f"Node '{node.name}' port must be between 1 and 65535 (got {node.port}).",
                    node.line, node.column
                ))

            if node.replicas < 1:
                self.errors.append(SLASemanticError(
                    f"Node '{node.name}' replicas must be at least 1 (got {node.replicas}).",
                    node.line, node.column
                ))

            if node.availability_override is not None:
                avail = node.availability_override
                if not avail.is_finite() or avail <= Decimal("0") or avail > Decimal("100"):
                    self.errors.append(SLASemanticError(
                        f"Node '{node.name}' availability must be in (0, 100] (got {avail}%).",
                        node.line, node.column
                    ))

            if node.cache_hit is not None:
                hit = node.cache_hit
                if not hit.is_finite() or hit < Decimal("0") or hit > Decimal("1"):
                    self.errors.append(SLASemanticError(
                        f"Node '{node.name}' cache_hit must be between 0 and 1 (got {hit}).",
                        node.line, node.column
                    ))

            if node.cost_override is not None:
                if not node.cost_override.is_finite() or node.cost_override < Decimal("0"):
                    self.errors.append(SLASemanticError(
                        f"Node '{node.name}' cost cannot be negative or non-finite ({node.cost_override}).",
                        node.line, node.column
                    ))

            if node.provider is not None and not node.provider.strip():
                self.errors.append(SLASemanticError(
                    f"Node '{node.name}' provider cannot be empty.",
                    node.line, node.column
                ))

            if node.service is not None and not node.service.strip():
                self.errors.append(SLASemanticError(
                    f"Node '{node.name}' service cannot be empty.",
                    node.line, node.column
                ))

            if node.cost_override is None:
                if node.provider is None or node.service is None:
                    self.errors.append(SLASemanticError(
                        f"Node '{node.name}' must specify both 'provider' and 'service', or an explicit 'cost'.",
                        node.line, node.column
                    ))
                elif node.provider.strip() and node.service.strip():
                    if not self.catalog.has_provider(node.provider):
                        self.errors.append(SLASemanticError(
                            f"Unknown cloud provider '{node.provider}' in node '{node.name}'.",
                            node.line, node.column
                        ))
                    elif self.catalog.get_service(node.provider, node.service) is None:
                        self.errors.append(SLASemanticError(
                            f"Unknown service '{node.service}' for provider '{node.provider}' in node '{node.name}'.",
                            node.line, node.column
                        ))

            if node.name in self.symbols:
                existing = self.symbols[node.name]
                if isinstance(existing, NodeDefNode):
                    msg = f"Duplicate node declaration: '{node.name}'."
                else:
                    msg = f"Duplicate symbol declaration: '{node.name}' conflicts with existing component."
                self.errors.append(SLASemanticError(msg, node.line, node.column))
            else:
                self.symbols[node.name] = node

    def _register_connections(self, connections: list[ConnectionDefNode]) -> None:
        """
        Register connections, validate latencies or network profiles, and check endpoint existence.

        Args:
            connections (list[ConnectionDefNode]): Connection declarations from the AST.
        """
        for conn in connections:
            if conn.latency is None and conn.network is None:
                self.errors.append(SLASemanticError(
                    f"Connection '{conn.source} -> {conn.target}' must specify either 'latency' or 'network'.",
                    conn.line, conn.column
                ))
            elif conn.latency is not None and conn.network is not None:
                self.errors.append(SLASemanticError(
                    f"Connection '{conn.source} -> {conn.target}' cannot specify both 'latency' and 'network'.",
                    conn.line, conn.column
                ))
            elif conn.latency is not None:
                if conn.latency < 0:
                    self.errors.append(SLASemanticError(
                        f"Connection '{conn.source} -> {conn.target}' latency cannot be negative ({conn.latency}ms).",
                        conn.line, conn.column
                    ))
            elif conn.network is not None:
                if not conn.network.strip() or self.catalog.get_network(conn.network) is None:
                    self.errors.append(SLASemanticError(
                        f"Unknown network profile '{conn.network}' in connection '{conn.source} -> {conn.target}'.",
                        conn.line, conn.column
                    ))

            if conn.source not in self.symbols:
                self.errors.append(SLASemanticError(
                    f"Connection references undeclared source component '{conn.source}'.",
                    conn.line, conn.column
                ))

            if conn.target not in self.symbols:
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
        Register flows, validate SLA/Budget/Availability contracts, traffic, and flow item integrity.

        Args:
            flows (list[FlowDefNode]): Flow declarations from the AST.
        """
        for flow in flows:
            if flow.name in self.flows:
                self.errors.append(SLASemanticError(
                    f"Duplicate flow declaration: '{flow.name}'.",
                    flow.line, flow.column
                ))
            else:
                self.flows[flow.name] = flow

            if (
                flow.sla_contract is None
                and flow.budget_contract is None
                and flow.availability_contract is None
            ):
                self.errors.append(SLASemanticError(
                    f"Flow '{flow.name}' must declare at least one contract (SLA, Budget, or Availability).",
                    flow.line, flow.column
                ))

            if flow.sla_contract is not None and flow.sla_contract.max_latency <= 0:
                self.errors.append(SLASemanticError(
                    f"Flow '{flow.name}' SLA max latency must be greater than zero.",
                    flow.sla_contract.line, flow.sla_contract.column
                ))

            if flow.budget_contract is not None:
                budget = flow.budget_contract
                if not budget.max_monthly_cost.is_finite() or budget.max_monthly_cost <= Decimal("0"):
                    self.errors.append(SLASemanticError(
                        f"Flow '{flow.name}' Budget max monthly cost must be greater than zero.",
                        budget.line, budget.column
                    ))

            if flow.availability_contract is not None:
                avail_contract = flow.availability_contract
                pct = avail_contract.min_availability_pct
                if not pct.is_finite() or pct <= Decimal("0") or pct > Decimal("100"):
                    self.errors.append(SLASemanticError(
                        f"Flow '{flow.name}' Availability min must be in (0, 100] (got {pct}%).",
                        avail_contract.line, avail_contract.column
                    ))

            if not flow.traffic_millions.is_finite() or flow.traffic_millions < Decimal("0"):
                self.errors.append(SLASemanticError(
                    f"Flow '{flow.name}' traffic cannot be negative or non-finite ({flow.traffic_millions}).",
                    flow.line, flow.column
                ))

            for item in flow.items:
                self._validate_flow_item(item)

    def _validate_flow_item(self, item: FlowItem) -> None:
        """
        Validate a single flow item (sync step, async step, cached step, or parallel block).

        Args:
            item (FlowItem): Executable AST item inside a flow.
        """
        if isinstance(item, ParallelBlockNode):
            if len(item.branches) < 2:
                self.errors.append(SLASemanticError(
                    "Parallel block must contain at least 2 concurrent branches.",
                    item.line, item.column
                ))
            for branch in item.branches:
                if not branch.steps:
                    self.errors.append(SLASemanticError(
                        "Parallel branch must contain at least one step.",
                        branch.line, branch.column
                    ))
                for step in branch.steps:
                    self._validate_simple_step(step)
            return

        self._validate_simple_step(item)

    def _validate_simple_step(self, step: SimpleStep) -> None:
        """
        Validate endpoints, connection existence (with cascading suppression), and step options.

        Args:
            step (SimpleStep): Sync, async, or cached step AST node.
        """
        if step.timeout_ms is not None and step.timeout_ms <= 0:
            self.errors.append(SLASemanticError(
                f"Step timeout must be greater than zero (got {step.timeout_ms}ms).",
                step.line, step.column
            ))

        if step.retries < 0:
            self.errors.append(SLASemanticError(
                f"Step retries cannot be negative (got {step.retries}).",
                step.line, step.column
            ))

        if step.payload_kb < 0:
            self.errors.append(SLASemanticError(
                f"Step payload cannot be negative (got {step.payload_kb}KB).",
                step.line, step.column
            ))

        if isinstance(step, CachedStepNode):
            if step.cache_hit is not None:
                hit = step.cache_hit
                if not hit.is_finite() or hit < Decimal("0") or hit > Decimal("1"):
                    self.errors.append(SLASemanticError(
                        f"Cached step cache_hit must be between 0 and 1 (got {hit}).",
                        step.line, step.column
                    ))

            source_exists = step.source in self.symbols
            cache_exists = step.cache in self.symbols
            target_exists = step.target in self.symbols

            if not source_exists:
                self.errors.append(SLASemanticError(
                    f"Step references undeclared source component '{step.source}'.",
                    step.line, step.column
                ))
            if not cache_exists:
                self.errors.append(SLASemanticError(
                    f"Cached step references undeclared cache component '{step.cache}'.",
                    step.line, step.column
                ))
            if not target_exists:
                self.errors.append(SLASemanticError(
                    f"Step references undeclared target component '{step.target}'.",
                    step.line, step.column
                ))

            if source_exists and cache_exists and (step.source, step.cache) not in self.connections:
                self.errors.append(SLASemanticError(
                    f"Flow step relies on undeclared connection '{step.source} -> {step.cache}'.",
                    step.line, step.column
                ))

            if source_exists and cache_exists and target_exists:
                has_cache_aside = (step.source, step.target) in self.connections
                has_read_through = (step.cache, step.target) in self.connections
                if not has_cache_aside and not has_read_through:
                    self.errors.append(SLASemanticError(
                        f"Cached step relies on undeclared origin connection "
                        f"'{step.source} -> {step.target}' or '{step.cache} -> {step.target}'.",
                        step.line, step.column
                    ))
            return

        source_exists = step.source in self.symbols
        target_exists = step.target in self.symbols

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