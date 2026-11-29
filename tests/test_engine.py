import pytest
from dataclasses import FrozenInstanceError
from sla_flow.lexer import Lexer
from sla_flow.parser import Parser
from sla_flow.semantic import SemanticAnalyzer
from sla_flow.engine import ExecutionEngine, TraceItem, TraceItemType
from sla_flow.ast_nodes import (
    ArchitectureNode,
    ComponentDefNode,
    ConnectionDefNode,
    FlowDefNode,
    ContractNode,
    StepNode
)
from sla_flow.exceptions import SLAExecutionError, SLAFlowException


@pytest.fixture
def engine() -> ExecutionEngine:
    return ExecutionEngine()


def compile_source(source: str) -> ArchitectureNode:
    tokens = Lexer().tokenize(source)
    ast = Parser().parse(tokens)
    return SemanticAnalyzer().analyze(ast)


def test_engine_canonical_checkout_flow(engine: ExecutionEngine) -> None:
    source = """
    component APIGateway { latency: 15ms }
    component Auth { latency: 35ms }
    component OrderService { latency: 40ms }
    component PostgresDB { latency: 10ms }

    connection APIGateway -> Auth { latency: 10ms }
    connection APIGateway -> OrderService { latency: 12ms }
    connection OrderService -> PostgresDB { latency: 5ms }

    flow CheckoutProcess {
        contract SLA max 150ms
        step APIGateway -> Auth
        step APIGateway -> OrderService
        step OrderService -> PostgresDB
    }
    """
    ast = compile_source(source)
    result = engine.evaluate(ast, "CheckoutProcess")

    assert result.flow_name == "CheckoutProcess"
    assert result.total_latency == 127
    assert result.max_allowed == 150
    assert result.is_sla_met is True
    assert result.bottleneck == TraceItem(
        name="OrderService",
        item_type=TraceItemType.COMPONENT,
        latency=40
    )
    assert result.trace == [
        TraceItem(name="APIGateway", item_type=TraceItemType.COMPONENT, latency=15),
        TraceItem(name="APIGateway -> Auth", item_type=TraceItemType.CONNECTION, latency=10),
        TraceItem(name="Auth", item_type=TraceItemType.COMPONENT, latency=35),
        TraceItem(name="APIGateway -> OrderService", item_type=TraceItemType.CONNECTION, latency=12),
        TraceItem(name="OrderService", item_type=TraceItemType.COMPONENT, latency=40),
        TraceItem(name="OrderService -> PostgresDB", item_type=TraceItemType.CONNECTION, latency=5),
        TraceItem(name="PostgresDB", item_type=TraceItemType.COMPONENT, latency=10),
    ]


def test_engine_single_step_flow(engine: ExecutionEngine) -> None:
    source = """
    component Client { latency: 10ms }
    component Server { latency: 25ms }
    connection Client -> Server { latency: 5ms }
    flow Ping {
        contract SLA max 50ms
        step Client -> Server
    }
    """
    ast = compile_source(source)
    result = engine.evaluate(ast, "Ping")

    assert result.total_latency == 40
    assert result.is_sla_met is True
    assert len(result.trace) == 3
    assert result.bottleneck == TraceItem(name="Server", item_type=TraceItemType.COMPONENT, latency=25)


def test_engine_zero_latency_elements(engine: ExecutionEngine) -> None:
    source = """
    component A { latency: 0ms }
    component B { latency: 0ms }
    connection A -> B { latency: 0ms }
    flow Instant {
        contract SLA max 1ms
        step A -> B
    }
    """
    ast = compile_source(source)
    result = engine.evaluate(ast, "Instant")

    assert result.total_latency == 0
    assert result.is_sla_met is True
    assert result.bottleneck == TraceItem(name="A", item_type=TraceItemType.COMPONENT, latency=0)


def test_engine_exact_sla_boundary(engine: ExecutionEngine) -> None:
    source = """
    component Web { latency: 40ms }
    component DB { latency: 50ms }
    connection Web -> DB { latency: 10ms }
    flow ExactMatch {
        contract SLA max 100ms
        step Web -> DB
    }
    """
    ast = compile_source(source)
    result = engine.evaluate(ast, "ExactMatch")

    assert result.total_latency == 100
    assert result.max_allowed == 100
    assert result.is_sla_met is True


def test_engine_sla_violation(engine: ExecutionEngine) -> None:
    source = """
    component Web { latency: 40ms }
    component DB { latency: 51ms }
    connection Web -> DB { latency: 10ms }
    flow SlowQuery {
        contract SLA max 100ms
        step Web -> DB
    }
    """
    ast = compile_source(source)
    result = engine.evaluate(ast, "SlowQuery")

    assert result.total_latency == 101
    assert result.max_allowed == 100
    assert result.is_sla_met is False


def test_engine_connection_as_bottleneck(engine: ExecutionEngine) -> None:
    source = """
    component ServiceA { latency: 5ms }
    component ServiceB { latency: 10ms }
    connection ServiceA -> ServiceB { latency: 80ms }
    flow CrossRegion {
        contract SLA max 200ms
        step ServiceA -> ServiceB
    }
    """
    ast = compile_source(source)
    result = engine.evaluate(ast, "CrossRegion")

    assert result.total_latency == 95
    assert result.bottleneck == TraceItem(
        name="ServiceA -> ServiceB",
        item_type=TraceItemType.CONNECTION,
        latency=80
    )


def test_engine_evaluate_all_multiple_flows(engine: ExecutionEngine) -> None:
    source = """
    component Web { latency: 10ms }
    component Cache { latency: 2ms }
    component DB { latency: 50ms }
    connection Web -> Cache { latency: 1ms }
    connection Web -> DB { latency: 5ms }

    flow FastRead {
        contract SLA max 20ms
        step Web -> Cache
    }

    flow SlowRead {
        contract SLA max 50ms
        step Web -> DB
    }
    """
    ast = compile_source(source)
    results = engine.evaluate_all(ast)

    assert len(results) == 2
    assert results[0].flow_name == "FastRead"
    assert results[0].total_latency == 13
    assert results[0].is_sla_met is True

    assert results[1].flow_name == "SlowRead"
    assert results[1].total_latency == 65
    assert results[1].is_sla_met is False


def test_engine_non_existent_flow_raises_error(engine: ExecutionEngine) -> None:
    ast = compile_source("component Web { latency: 10ms }")

    with pytest.raises(SLAExecutionError) as exc_info:
        engine.evaluate(ast, "MissingFlow")

    assert isinstance(exc_info.value, SLAFlowException)
    assert "Flow 'MissingFlow' not found" in str(exc_info.value)


def test_engine_empty_steps_raises_error(engine: ExecutionEngine) -> None:
    ast = ArchitectureNode(
        line=1, column=1,
        components=[ComponentDefNode(line=1, column=1, name="Web", latency=10)],
        connections=[],
        flows=[
            FlowDefNode(
                line=2, column=1, name="EmptyFlow",
                contract=ContractNode(line=3, column=5, max_latency=50),
                steps=[]
            )
        ]
    )

    with pytest.raises(SLAExecutionError) as exc_info:
        engine.evaluate(ast, "EmptyFlow")

    assert "contains no steps" in str(exc_info.value)


def test_engine_unvalidated_ast_missing_symbols_raises_error(engine: ExecutionEngine) -> None:
    ast = ArchitectureNode(
        line=1, column=1,
        components=[ComponentDefNode(line=1, column=1, name="Web", latency=10)],
        connections=[],
        flows=[
            FlowDefNode(
                line=2, column=1, name="BrokenFlow",
                contract=ContractNode(line=3, column=5, max_latency=50),
                steps=[StepNode(line=4, column=5, source="Web", target="GhostDB")]
            )
        ]
    )

    with pytest.raises(SLAExecutionError) as exc_info:
        engine.evaluate(ast, "BrokenFlow")

    assert "not found in execution context" in str(exc_info.value)


def test_engine_result_immutability(engine: ExecutionEngine) -> None:
    source = """
    component A { latency: 10ms }
    component B { latency: 20ms }
    connection A -> B { latency: 5ms }
    flow F1 {
        contract SLA max 50ms
        step A -> B
    }
    """
    ast = compile_source(source)
    result = engine.evaluate(ast, "F1")

    with pytest.raises(FrozenInstanceError):
        result.total_latency = 999  # type: ignore

    with pytest.raises(FrozenInstanceError):
        result.bottleneck.latency = 999  # type: ignore


def test_engine_reentrancy(engine: ExecutionEngine) -> None:
    ast1 = compile_source("""
    component A { latency: 10ms }
    component B { latency: 20ms }
    connection A -> B { latency: 5ms }
    flow FlowOne {
        contract SLA max 50ms
        step A -> B
    }
    """)
    ast2 = compile_source("""
    component C { latency: 5ms }
    component D { latency: 15ms }
    connection C -> D { latency: 2ms }
    flow FlowTwo {
        contract SLA max 50ms
        step C -> D
    }
    """)

    res1 = engine.evaluate(ast1, "FlowOne")
    res2 = engine.evaluate(ast2, "FlowTwo")

    assert res1.total_latency == 35
    assert res2.total_latency == 22

    with pytest.raises(SLAExecutionError):
        engine.evaluate(ast2, "FlowOne")