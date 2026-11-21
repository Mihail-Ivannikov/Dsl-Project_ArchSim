import pytest
from dataclasses import FrozenInstanceError
from sla_flow.ast_nodes import (
    ComponentDefNode,
    ConnectionDefNode,
    StepNode,
    ContractNode,
    FlowDefNode,
    ArchitectureNode
)


def test_component_def_node_instantiation():
    node = ComponentDefNode(line=1, column=5, name="APIGateway", latency=15)
    
    assert node.line == 1
    assert node.column == 5
    assert node.name == "APIGateway"
    assert node.latency == 15


def test_node_immutability():
    node = ComponentDefNode(line=1, column=5, name="Auth", latency=30)
    
    with pytest.raises(FrozenInstanceError):
        node.latency = 40  # type: ignore


def test_kw_only_enforcement():
    with pytest.raises(TypeError):
        ComponentDefNode(1, 5, "DB", 10)  # type: ignore


def test_architecture_node_structure():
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
    assert arch.flows[0].contract.max_latency == 100
    assert len(arch.flows[0].steps) == 1
    assert arch.flows[0].steps[0].source == "Web"
