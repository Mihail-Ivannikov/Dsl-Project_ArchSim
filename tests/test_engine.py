import pytest
from dataclasses import FrozenInstanceError
from decimal import Decimal
from sla_flow.ast_nodes import (
    ArchitectureNode,
    ComponentDefNode,
    ConnectionDefNode,
    ContractNode,
    FlowDefNode,
    NodeDefNode,
    StepNode
)
from sla_flow.engine import ExecutionEngine, Percentile, TraceItem, TraceItemType
from sla_flow.exceptions import SLAExecutionError, SLAFlowException
from sla_flow.lexer import Lexer
from sla_flow.parser import Parser
from sla_flow.semantic import SemanticAnalyzer


ECOMMERCE_CLOUD_SOURCE = """
node APIGateway {
    provider: "aws"
    service:  "api-gateway-http"
}
node BackendService {
    provider: "aws"
    service:  "ec2-t3.small"
    runtime:  "docker-nestjs"
}
node Cache {
    provider: "aws"
    service:  "elasticache-redis-cache.t3.micro"
}
node MainDB {
    provider: "aws"
    service:  "rds-postgres-db.t3.micro"
    storage:  50GB
}
node MediaStorage {
    provider: "aws"
    service:  "s3-standard"
    storage:  200GB
}

connection APIGateway -> BackendService   { network: "public-to-vpc" }
connection BackendService -> Cache        { network: "vpc-internal" }
connection BackendService -> MainDB       { network: "vpc-internal" }
connection BackendService -> MediaStorage { network: "aws-backbone" }

flow CheckoutProcess {
    contract SLA max 150ms
    contract Budget max 80$/month

    step APIGateway -> BackendService
    step BackendService -> Cache
    step BackendService -> MainDB
}
"""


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


def test_engine_v2_ecommerce_cloud_p95_and_p50(engine: ExecutionEngine) -> None:
    ast = compile_source(ECOMMERCE_CLOUD_SOURCE)

    res_p95 = engine.evaluate(ast, "CheckoutProcess")
    assert res_p95.evaluated_percentile == Percentile.P95
    assert res_p95.total_latency_p50 == 64
    assert res_p95.total_latency_p95 == 128
    assert res_p95.total_latency == 128
    assert res_p95.max_allowed == 150
    assert res_p95.is_sla_met is True
    assert res_p95.total_monthly_cost == Decimal("51.08")
    assert res_p95.max_budget == Decimal("80")
    assert res_p95.is_budget_met is True
    assert res_p95.is_compliant is True
    assert len(res_p95.cost_breakdown) == 5
    assert res_p95.bottleneck == TraceItem(
        name="MainDB",
        item_type=TraceItemType.COMPONENT,
        latency=45
    )

    res_p50 = engine.evaluate(ast, "CheckoutProcess", percentile=Percentile.P50)
    assert res_p50.evaluated_percentile == Percentile.P50
    assert res_p50.total_latency == 64
    assert res_p50.total_latency_p50 == 64
    assert res_p50.total_latency_p95 == 128
    assert res_p50.bottleneck == TraceItem(
        name="APIGateway -> BackendService",
        item_type=TraceItemType.CONNECTION,
        latency=25
    )


def test_engine_v2_overrides_and_uncataloged_defaults(engine: ExecutionEngine) -> None:
    source = """
    component Gateway { latency: 5ms }
    node DiscountedApp {
        provider: "aws"
        service:  "ec2-t3.small"
        cost:     10$/month
    }
    node StripeAPI {
        provider: "saas"
        service:  "stripe-payments"
        latency:  45ms
        cost:     25$/month
    }
    node ZeroLatencySaaS {
        cost:     15$/month
    }

    connection Gateway -> DiscountedApp { network: "public-to-vpc" }
    connection DiscountedApp -> StripeAPI { latency: 12ms }
    connection StripeAPI -> ZeroLatencySaaS { latency: 8ms }

    flow PaymentFlow {
        contract SLA max 200ms
        contract Budget max 60$/month
        step Gateway -> DiscountedApp
        step DiscountedApp -> StripeAPI
        step StripeAPI -> ZeroLatencySaaS
    }
    """
    ast = compile_source(source)
    result = engine.evaluate(ast, "PaymentFlow", percentile=Percentile.P95)

    # 5 (Gateway) + 25 (net) + 20 (ec2 p95) + 12 (net) + 45 (Stripe) + 8 (net) + 0 (ZeroLatencySaaS) = 115ms
    assert result.total_latency_p95 == 115
    # 5 + 25 + 8 (ec2 p50) + 12 + 45 + 8 + 0 = 103ms
    assert result.total_latency_p50 == 103
    assert result.total_monthly_cost == Decimal("50.00")
    assert result.is_compliant is True


def test_engine_v2_budget_only_and_split_contract_outcomes(engine: ExecutionEngine) -> None:
    source = """
    node Web {
        provider: "aws"
        service:  "ec2-t3.small"
    }
    node DB {
        provider: "aws"
        service:  "rds-postgres-db.t3.micro"
        storage:  50GB
    }
    connection Web -> DB { network: "vpc-internal" }

    // Total cost = 15.18 + 18.89 = 34.07; p95 latency = 20 + 1 + 45 = 66ms
    flow ExactBudgetOnly {
        contract Budget max 34.07$/month
        step Web -> DB
    }

    flow SlaPassBudgetFail {
        contract SLA max 100ms
        contract Budget max 30$/month
        step Web -> DB
    }

    flow SlaFailBudgetPass {
        contract SLA max 50ms
        contract Budget max 40$/month
        step Web -> DB
    }
    """
    ast = compile_source(source)
    results = engine.evaluate_all(ast, percentile=Percentile.P95)

    assert len(results) == 3

    r_budget = results[0]
    assert r_budget.max_allowed is None
    assert r_budget.is_sla_met is None
    assert r_budget.is_budget_met is True
    assert r_budget.is_compliant is True

    r_sla_pass_budget_fail = results[1]
    assert r_sla_pass_budget_fail.is_sla_met is True
    assert r_sla_pass_budget_fail.is_budget_met is False
    assert r_sla_pass_budget_fail.is_compliant is False

    r_sla_fail_budget_pass = results[2]
    assert r_sla_fail_budget_pass.is_sla_met is False
    assert r_sla_fail_budget_pass.is_budget_met is True
    assert r_sla_fail_budget_pass.is_compliant is False


def test_engine_v2_evaluate_all_empty_flows_returns_empty(engine: ExecutionEngine) -> None:
    ast = compile_source('node Web { provider: "aws" service: "ec2-t3.small" }')
    assert engine.evaluate_all(ast) == []


def test_engine_v2_unvalidated_network_and_node_guards(engine: ExecutionEngine) -> None:
    bad_network_ast = ArchitectureNode(
        line=1, column=1,
        components=[],
        nodes=[
            NodeDefNode(line=1, column=1, name="A", cost_override=Decimal("10"), latency_override=5),
            NodeDefNode(line=2, column=1, name="B", cost_override=Decimal("10"), latency_override=5),
        ],
        connections=[ConnectionDefNode(line=3, column=1, source="A", target="B", network="missing-net")],
        flows=[
            FlowDefNode(
                line=4, column=1, name="F1",
                contract=ContractNode(line=5, column=5, max_latency=50),
                steps=[StepNode(line=6, column=5, source="A", target="B")]
            )
        ]
    )
    with pytest.raises(SLAExecutionError) as exc_net:
        engine.evaluate(bad_network_ast, "F1")
    assert "Network profile 'missing-net' not found in catalog" in str(exc_net.value)

    no_conn_attr_ast = ArchitectureNode(
        line=1, column=1,
        components=[],
        nodes=[
            NodeDefNode(line=1, column=1, name="A", cost_override=Decimal("10"), latency_override=5),
            NodeDefNode(line=2, column=1, name="B", cost_override=Decimal("10"), latency_override=5),
        ],
        connections=[ConnectionDefNode(line=3, column=1, source="A", target="B")],
        flows=[
            FlowDefNode(
                line=4, column=1, name="F1",
                contract=ContractNode(line=5, column=5, max_latency=50),
                steps=[StepNode(line=6, column=5, source="A", target="B")]
            )
        ]
    )
    with pytest.raises(SLAExecutionError) as exc_conn:
        engine.evaluate(no_conn_attr_ast, "F1")
    assert "neither latency nor network profile" in str(exc_conn.value)



def test_engine_v3_parallel_critical_path_bottleneck_isolation(engine: ExecutionEngine) -> None:
    source = """
    component Gateway     { latency: 10ms }
    component SlowSibling { latency: 28ms }
    component FastA       { latency: 15ms }
    component FastB       { latency: 15ms }
    component FastC       { latency: 20ms }

    connection Gateway -> SlowSibling { latency: 2ms }
    connection Gateway -> FastA       { latency: 5ms }
    connection FastA -> FastB         { latency: 5ms }
    connection FastB -> FastC         { latency: 5ms }

    flow FanOut {
        contract SLA max 100ms
        parallel {
            branch {
                step Gateway -> SlowSibling
            }
            branch {
                step Gateway -> FastA
                step FastA -> FastB
                step FastB -> FastC
            }
        }
    }
    """
    ast = compile_source(source)
    result = engine.evaluate(ast, "FanOut")

    # Branch 1 = 30ms (contains 28ms SlowSibling); Branch 2 = 65ms (max item FastC = 20ms)
    assert result.total_latency == 75
    assert sum(t.latency for t in result.trace) == result.total_latency
    assert result.bottleneck == TraceItem(name="FastC", item_type=TraceItemType.COMPONENT, latency=20)
    assert "SlowSibling" in result.active_nodes
    assert "Gateway -> SlowSibling" in result.active_edges


def test_engine_v3_cached_step_trace_sum_and_cold_miss(engine: ExecutionEngine) -> None:
    source = """
    component App   { latency: 10ms }
    component Redis { latency: 4ms }
    component DB    { latency: 40ms }

    connection App -> Redis { latency: 1ms }
    connection App -> DB    { latency: 5ms }

    flow CachedLookup {
        contract SLA max 50ms
        cached step App -> Redis -> DB { cache_hit: 0.85 }
    }
    """
    ast = compile_source(source)
    result = engine.evaluate(ast, "CachedLookup")

    # 10 (App) + 5 (hit: 1+4) + round(0.15 * 45 = 6.75 -> 7) = 22ms
    assert result.total_latency == 22
    assert sum(t.latency for t in result.trace) == 22
    # Cold miss (h=0): 10 + 5 + 45 = 60ms
    assert result.cold_miss_latency_p95 == 60
    assert result.is_sla_met is True


def test_engine_v3_pure_async_flow_non_empty_trace_and_isolation(engine: ExecutionEngine) -> None:
    source = """
    node API {
        cost: 10$/month
        latency: 10ms
        availability: 99.9%
    }
    node Worker {
        cost: 10$/month
        latency: 500ms
        availability: 90%
    }
    connection API -> Worker { latency: 5ms }

    flow FireAndForget {
        contract SLA max 50ms
        contract Availability min 99.5%
        async step API -> Worker
    }
    """
    ast = compile_source(source)
    result = engine.evaluate(ast, "FireAndForget")

    assert result.total_latency == 10
    assert result.async_lag_ms == 505
    assert result.is_sla_met is True
    assert result.trace == [TraceItem(name="API", item_type=TraceItemType.COMPONENT, latency=10)]
    assert result.bottleneck == TraceItem(name="API", item_type=TraceItemType.COMPONENT, latency=10)
    assert result.availability_pct == Decimal("99.9000")
    assert result.is_availability_met is True
    assert result.is_compliant is True
    assert "API -> Worker" in result.async_edges


def test_engine_v3_composite_availability_and_replica_redundancy(engine: ExecutionEngine) -> None:
    source_spof = """
    node Web {
        provider: "aws"
        service:  "ec2-t3.small"
        replicas: 2
    }
    node DB {
        provider: "aws"
        service:  "rds-postgres-db.t3.micro"
        replicas: 1
    }
    connection Web -> DB { network: "vpc-internal" }

    flow Read {
        contract Availability min 99.99%
        step Web -> DB
    }
    """
    res_spof = engine.evaluate(compile_source(source_spof), "Read")
    assert res_spof.availability_pct == Decimal("99.4975")
    assert res_spof.downtime_minutes_per_month == Decimal("217.07")
    assert res_spof.is_availability_met is False
    assert res_spof.is_compliant is False

    source_ha = source_spof.replace("replicas: 1", "replicas: 2")
    res_ha = engine.evaluate(compile_source(source_ha), "Read")
    assert res_ha.availability_pct == Decimal("99.9950")
    assert res_ha.downtime_minutes_per_month == Decimal("2.16")
    assert res_ha.is_availability_met is True
    assert res_ha.is_compliant is True