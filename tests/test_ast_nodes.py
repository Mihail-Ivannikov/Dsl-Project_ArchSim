import pytest
from dataclasses import FrozenInstanceError, asdict
from decimal import Decimal
from sla_flow.ast_nodes import (
    ArchitectureNode,
    BudgetContractNode,
    ComponentDefNode,
    ConnectionDefNode,
    ContractNode,
    FlowDefNode,
    NodeDefNode,
    StepNode
)


def test_component_def_node_instantiation() -> None:
    node = ComponentDefNode(line=1, column=5, name="APIGateway", latency=15)

    assert node.line == 1
    assert node.column == 5
    assert node.name == "APIGateway"
    assert node.latency == 15


def test_node_immutability() -> None:
    node = ComponentDefNode(line=1, column=5, name="Auth", latency=30)

    with pytest.raises(FrozenInstanceError):
        node.latency = 40  # type: ignore

    cloud_node = NodeDefNode(line=2, column=1, name="MainDB", provider="aws", service="rds-postgres-db.t3.micro")
    with pytest.raises(FrozenInstanceError):
        cloud_node.storage_gb = 100  # type: ignore


def test_kw_only_enforcement() -> None:
    with pytest.raises(TypeError):
        ComponentDefNode(1, 5, "DB", 10)  # type: ignore

    with pytest.raises(TypeError):
        FlowDefNode(1, 1, "Checkout", [])  # type: ignore


def test_architecture_node_structure() -> None:
    comp = ComponentDefNode(line=1, column=1, name="Web", latency=20)
    conn = ConnectionDefNode(line=2, column=1, source="Web", target="DB", latency=5)
    step = StepNode(line=5, column=5, source="Web", target="DB")
    contract = ContractNode(line=4, column=5, max_latency=100)
    flow = FlowDefNode(line=3, column=1, name="Checkout", contract=contract, steps=[step])

    arch = ArchitectureNode(
        line=0,
        column=0,
        components=[comp],
        connections=[conn],
        flows=[flow]
    )

    assert len(arch.components) == 1
    assert arch.components[0].name == "Web"
    assert len(arch.connections) == 1
    assert arch.connections[0].latency == 5
    assert arch.flows[0].contract is not None
    assert arch.flows[0].contract.max_latency == 100
    assert len(arch.flows[0].steps) == 1
    assert arch.flows[0].steps[0].source == "Web"
    assert arch.nodes == []


def test_v2_node_and_dual_contract_flow() -> None:
    cloud_node = NodeDefNode(
        line=1,
        column=1,
        name="StripeAPI",
        provider="saas",
        service="stripe-payments",
        runtime="external",
        storage_gb=0,
        latency_override=45,
        cost_override=Decimal("25.50")
    )
    sla = ContractNode(line=10, column=5, max_latency=150)
    budget = BudgetContractNode(line=11, column=5, max_monthly_cost=Decimal("80.00"))
    step = StepNode(line=12, column=5, source="Web", target="StripeAPI")

    flow = FlowDefNode(
        line=9,
        column=1,
        name="Checkout",
        sla_contract=sla,
        budget_contract=budget,
        steps=[step]
    )

    assert flow.sla_contract == sla
    assert flow.contract == sla
    assert flow.budget_contract == budget
    assert cloud_node.cost_override == Decimal("25.50")

    serialized = asdict(flow)
    assert serialized["sla_contract"]["max_latency"] == 150
    assert serialized["budget_contract"]["max_monthly_cost"] == Decimal("80.00")

    with pytest.raises(ValueError):
        FlowDefNode(
            line=1,
            column=1,
            name="Conflict",
            sla_contract=sla,
            contract=sla,
            steps=[step]
        )