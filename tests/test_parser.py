import pytest
from decimal import Decimal
from sla_flow.ast_nodes import ArchitectureNode
from sla_flow.lexer import Lexer
from sla_flow.parser import Parser
from sla_flow.exceptions import SLASyntaxError


def get_ast(source_text: str) -> ArchitectureNode:
    tokens = Lexer().tokenize(source_text)
    return Parser().parse(tokens)


def test_parser_valid_architecture() -> None:
    source = """
    component Web { latency: 20ms }
    connection Web -> DB { latency: 5ms }
    flow Checkout {
        contract SLA max 100ms
        step Web -> DB
    }
    """
    ast = get_ast(source)

    assert len(ast.components) == 1
    assert ast.components[0].name == "Web"
    assert ast.components[0].latency == 20
    assert ast.components[0].line == 2
    assert ast.components[0].column == 5

    assert len(ast.connections) == 1
    assert ast.connections[0].source == "Web"
    assert ast.connections[0].target == "DB"
    assert ast.connections[0].latency == 5
    assert ast.connections[0].network is None

    assert len(ast.flows) == 1
    assert ast.flows[0].name == "Checkout"
    assert ast.flows[0].contract is not None
    assert ast.flows[0].contract.max_latency == 100
    assert len(ast.flows[0].steps) == 1
    assert ast.flows[0].steps[0].source == "Web"
    assert ast.flows[0].steps[0].target == "DB"


def test_parser_empty_input() -> None:
    ast = get_ast("")
    assert ast.line == 1
    assert ast.column == 1
    assert len(ast.components) == 0
    assert len(ast.nodes) == 0


def test_parser_rejects_bad_attribute_lexeme() -> None:
    source = "component Web { banana: 20ms }"
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(source)
    assert "Expected 'latency'" in exc_info.value.message


def test_parser_rejects_bad_unit_lexeme() -> None:
    source = "component Web { latency: 20seconds }"
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(source)
    assert "Expected time unit 'ms'" in exc_info.value.message


def test_parser_rejects_missing_step() -> None:
    source = """
    flow Checkout {
        contract SLA max 100ms
    }
    """
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(source)
    assert "Flow must contain at least one step" in exc_info.value.message


def test_parser_rejects_missing_brace() -> None:
    source = "component Web { latency: 20ms"
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(source)
    assert "Expected '}'" in exc_info.value.message


def test_parser_rejects_unexpected_root_token() -> None:
    source = "step Web -> DB"
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(source)
    assert "Unexpected token" in exc_info.value.message
    assert "Expected 'component', 'node', 'connection', or 'flow'" in exc_info.value.message


def test_parser_v2_ecommerce_cloud_script() -> None:
    source = """
    // 1. Cloud Infrastructure & Compute Nodes
    node APIGateway {
        provider: "aws"
        service:  "api-gateway-http"
    }

    node BackendService {
        provider: "aws"
        service:  "ec2-t3.small"
        runtime:  "docker-nestjs"
    }

    node MainDB {
        provider: "aws"
        service:  "rds-postgres-db.t3.micro"
        storage:  50GB
    }

    // 2. Network Boundaries & Topology
    connection APIGateway -> BackendService { network: "public-to-vpc" }
    connection BackendService -> MainDB     { network: "vpc-internal" }

    // 3. Execution Flow with Dual Contracts
    flow CheckoutProcess {
        contract SLA max 150ms
        contract Budget max 80.50$/month // monthly ceiling

        step APIGateway -> BackendService
        step BackendService -> MainDB
    }
    """
    ast = get_ast(source)

    assert len(ast.nodes) == 3
    assert ast.nodes[0].name == "APIGateway"
    assert ast.nodes[0].provider == "aws"
    assert ast.nodes[0].service == "api-gateway-http"
    assert ast.nodes[0].storage_gb == 0
    assert ast.nodes[0].line == 3

    assert ast.nodes[1].runtime == "docker-nestjs"
    assert ast.nodes[2].storage_gb == 50

    assert len(ast.connections) == 2
    assert ast.connections[0].network == "public-to-vpc"
    assert ast.connections[0].latency is None

    assert len(ast.flows) == 1
    flow = ast.flows[0]
    assert flow.sla_contract is not None
    assert flow.sla_contract.max_latency == 150
    assert flow.budget_contract is not None
    assert flow.budget_contract.max_monthly_cost == Decimal("80.50")
    assert len(flow.steps) == 2


def test_parser_v2_custom_cost_and_latency_override_node() -> None:
    source = """
    node StripeAPI {
        provider: "saas"
        service:  "stripe-payments"
        latency:  45ms
        cost:     25$/month
    }
    """
    ast = get_ast(source)

    assert len(ast.nodes) == 1
    stripe = ast.nodes[0]
    assert stripe.provider == "saas"
    assert stripe.service == "stripe-payments"
    assert stripe.latency_override == 45
    assert stripe.cost_override == Decimal("25")


def test_parser_v2_budget_only_flow() -> None:
    source = """
    node Web { cost: 10$/month }
    node DB { cost: 20$/month }
    connection Web -> DB { latency: 2ms }
    flow CostAudit {
        contract Budget max 50$/month
        step Web -> DB
    }
    """
    ast = get_ast(source)
    flow = ast.flows[0]
    assert flow.sla_contract is None
    assert flow.contract is None
    assert flow.budget_contract is not None
    assert flow.budget_contract.max_monthly_cost == Decimal("50")


@pytest.mark.parametrize(
    "bad_source, expected_msg",
    [
        ("component Web { latency: 15.5ms }", "Expected integer value for latency"),
        ("node DB { storage: 12.5GB }", "Expected integer value for storage"),
        ("node Web { foobar: \"baz\" }", "Unknown node attribute 'foobar'"),
        ('node Web { provider: "aws" provider: "azure" }', "Duplicate node attribute 'provider'"),
        ("node Empty { }", "Node declaration must contain at least one attribute"),
        ("connection A -> B { bandwidth: 10ms }", "Expected 'latency' or 'network' attribute"),
        ("flow F { step A -> B }", "Flow must declare at least one contract"),
        (
            "flow F { contract SLA max 10ms contract SLA max 20ms step A -> B }",
            "Duplicate SLA contract in flow"
        ),
        (
            "flow F { contract Budget max 10$/month contract Budget max 20$/month step A -> B }",
            "Duplicate Budget contract in flow"
        ),
    ]
)
def test_parser_v2_syntax_rejections(bad_source: str, expected_msg: str) -> None:
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(bad_source)
    assert expected_msg in exc_info.value.message

def test_parser_v3_parallel_cached_async_and_availability() -> None:
    source = """
    node Web {
        provider: "aws"
        service:  "ec2-t3.small"
        replicas: 2
        availability: 99.95%
    }
    node Redis {
        provider: "aws"
        service:  "elasticache-redis-cache.t3.micro"
        cache_hit: 0.85
    }
    node DB {
        provider: "aws"
        service:  "rds-postgres-db.t3.micro"
        storage:  50GB
    }
    node Queue {
        provider: "aws"
        service:  "sqs-standard"
    }

    connection Web -> Redis { network: "vpc-internal" }
    connection Web -> DB    { network: "vpc-internal" }
    connection Web -> Queue { network: "queue-async-handoff" }

    flow OrderCheckout {
        contract SLA max 120ms
        contract Budget max 100$/month
        contract Availability min 99.5%
        traffic: 10M/month

        parallel {
            branch {
                cached step Web -> Redis -> DB { cache_hit: 0.90 payload: 16KB timeout: 80ms retries: 1 }
            }
            branch {
                async step Web -> Queue { payload: 8KB }
            }
        }
    }
    """
    ast = get_ast(source)

    assert ast.nodes[0].replicas == 2
    assert ast.nodes[0].availability_override == Decimal("99.95")
    assert ast.nodes[1].cache_hit == Decimal("0.85")

    flow = ast.flows[0]
    assert flow.availability_contract is not None
    assert flow.availability_contract.min_availability_pct == Decimal("99.5")
    assert flow.traffic_millions == Decimal("10")
    assert len(flow.items) == 1


@pytest.mark.parametrize(
    "bad_source, expected_msg",
    [
        ("flow F { contract Availability min 99.9 step A -> B }", "Expected '%'"),
        ("flow F { contract SLA max 10ms step A -> B { cache_hit: 0.8 } }", "only allowed on 'cached step'"),
        ("flow F { contract SLA max 10ms step A -> B { } }", "Step options block cannot be empty"),
        ("flow F { contract SLA max 10ms parallel { } }", "Parallel block must contain at least one branch"),
        ("flow F { contract SLA max 10ms parallel { branch { } } }", "Parallel branch must contain at least one step"),
        ("node W { replicas: 1.5 }", "Expected integer value for replicas"),
        (
            "flow F { contract Availability min 99% contract Availability min 99.9% step A -> B }",
            "Duplicate Availability contract"
        ),
    ]
)
def test_parser_v3_rejects_invalid_syntax(bad_source: str, expected_msg: str) -> None:
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(bad_source)
    assert expected_msg in exc_info.value.message