import pytest
from sla_flow.ast_nodes import (
    ArchitectureNode,
    ComponentDefNode,
    ConnectionDefNode,
    FlowDefNode,
    ContractNode,
    StepNode
)
from sla_flow.semantic import SemanticAnalyzer
from sla_flow.exceptions import SLAErrorCollection


def test_semantic_valid_architecture() -> None:
    ast = ArchitectureNode(
        line=1, column=1,
        components=[
            ComponentDefNode(line=1, column=1, name="Web", latency=10),
            ComponentDefNode(line=2, column=1, name="DB", latency=5)
        ],
        connections=[
            ConnectionDefNode(line=3, column=1, source="Web", target="DB", latency=2)
        ],
        flows=[
            FlowDefNode(
                line=4, column=1, name="Checkout",
                contract=ContractNode(line=5, column=5, max_latency=100),
                steps=[StepNode(line=6, column=5, source="Web", target="DB")]
            )
        ]
    )

    analyzer = SemanticAnalyzer()
    validated_ast = analyzer.analyze(ast)

    assert validated_ast is ast


def test_semantic_rejects_duplicates() -> None:
    ast = ArchitectureNode(
        line=1, column=1,
        components=[
            ComponentDefNode(line=1, column=1, name="Web", latency=10),
            ComponentDefNode(line=2, column=1, name="Web", latency=15)
        ],
        connections=[
            ConnectionDefNode(line=3, column=1, source="Web", target="Web", latency=2),
            ConnectionDefNode(line=4, column=1, source="Web", target="Web", latency=5)
        ],
        flows=[
            FlowDefNode(line=5, column=1, name="Flow1", contract=ContractNode(line=6, column=1, max_latency=50), steps=[]),
            FlowDefNode(line=7, column=1, name="Flow1", contract=ContractNode(line=8, column=1, max_latency=50), steps=[])
        ]
    )

    analyzer = SemanticAnalyzer()
    with pytest.raises(SLAErrorCollection) as exc_info:
        analyzer.analyze(ast)

    errors = exc_info.value.errors
    assert len(errors) == 3
    assert "Duplicate component" in errors[0].message
    assert "Duplicate connection" in errors[1].message
    assert "Duplicate flow" in errors[2].message


def test_semantic_rejects_invalid_domains() -> None:
    ast = ArchitectureNode(
        line=1, column=1,
        components=[ComponentDefNode(line=1, column=1, name="Web", latency=-5)],
        connections=[ConnectionDefNode(line=2, column=1, source="Web", target="Web", latency=-2)],
        flows=[
            FlowDefNode(
                line=3, column=1, name="F1",
                contract=ContractNode(line=4, column=1, max_latency=0),
                steps=[]
            )
        ]
    )

    analyzer = SemanticAnalyzer()
    with pytest.raises(SLAErrorCollection) as exc_info:
        analyzer.analyze(ast)

    errors = exc_info.value.errors
    assert len(errors) == 3
    assert "cannot be negative" in errors[0].message
    assert "cannot be negative" in errors[1].message
    assert "greater than zero" in errors[2].message


def test_semantic_rejects_undeclared_connection_endpoints_and_step_connection() -> None:
    ast = ArchitectureNode(
        line=1, column=1,
        components=[
            ComponentDefNode(line=1, column=1, name="Web", latency=10),
            ComponentDefNode(line=2, column=1, name="DB", latency=5)
        ],
        connections=[
            ConnectionDefNode(line=3, column=1, source="Ghost", target="Phantom", latency=2)
        ],
        flows=[
            FlowDefNode(
                line=4, column=1, name="Checkout",
                contract=ContractNode(line=5, column=5, max_latency=100),
                steps=[StepNode(line=6, column=5, source="Web", target="DB")]
            )
        ]
    )

    analyzer = SemanticAnalyzer()
    with pytest.raises(SLAErrorCollection) as exc_info:
        analyzer.analyze(ast)

    errors = exc_info.value.errors
    assert len(errors) == 3
    assert "undeclared source component 'Ghost'" in errors[0].message
    assert "undeclared target component 'Phantom'" in errors[1].message
    assert "undeclared connection 'Web -> DB'" in errors[2].message


def test_semantic_cascading_suppression() -> None:
    ast = ArchitectureNode(
        line=1, column=1,
        components=[],
        connections=[],
        flows=[
            FlowDefNode(
                line=1, column=1, name="F1",
                contract=ContractNode(line=2, column=1, max_latency=100),
                steps=[StepNode(line=3, column=1, source="Ghost", target="Phantom")]
            )
        ]
    )

    analyzer = SemanticAnalyzer()
    with pytest.raises(SLAErrorCollection) as exc_info:
        analyzer.analyze(ast)

    errors = exc_info.value.errors
    assert len(errors) == 2
    assert "undeclared source component 'Ghost'" in errors[0].message
    assert "undeclared target component 'Phantom'" in errors[1].message


def test_semantic_reentrancy() -> None:
    analyzer = SemanticAnalyzer()

    ast1 = ArchitectureNode(line=1, column=1, components=[], connections=[], flows=[])
    ast2 = ArchitectureNode(
        line=1, column=1,
        components=[ComponentDefNode(line=1, column=1, name="Web", latency=-1)],
        connections=[], flows=[]
    )

    analyzer.analyze(ast1)
    assert len(analyzer.errors) == 0

    with pytest.raises(SLAErrorCollection) as exc_info:
        analyzer.analyze(ast2)

    assert len(exc_info.value.errors) == 1