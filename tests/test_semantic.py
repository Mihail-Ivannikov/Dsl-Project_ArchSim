import pytest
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
from sla_flow.catalog import CloudCatalog
from sla_flow.exceptions import SLAErrorCollection
from sla_flow.lexer import Lexer
from sla_flow.parser import Parser
from sla_flow.semantic import SemanticAnalyzer


def parse_source(source: str) -> ArchitectureNode:
    tokens = Lexer().tokenize(source)
    return Parser().parse(tokens)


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
    assert set(analyzer.components.keys()) == {"Web", "DB"}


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


def test_semantic_v2_ecommerce_cloud_passes() -> None:
    source = """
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
    ast = parse_source(source)
    analyzer = SemanticAnalyzer()
    validated = analyzer.analyze(ast)

    assert validated is ast
    assert len(analyzer.symbols) == 5
    assert analyzer.components == {}


def test_semantic_mixed_component_and_node_topology() -> None:
    source = """
    component LegacyGateway { latency: 10ms }
    node ModernDB {
        provider: "aws"
        service:  "rds-postgres-db.t3.micro"
        storage:  20GB
    }
    connection LegacyGateway -> ModernDB { network: "public-to-vpc" }
    flow HybridFlow {
        contract SLA max 200ms
        contract Budget max 50$/month
        step LegacyGateway -> ModernDB
    }
    """
    ast = parse_source(source)
    analyzer = SemanticAnalyzer()
    analyzer.analyze(ast)

    assert set(analyzer.components.keys()) == {"LegacyGateway"}
    assert set(analyzer.symbols.keys()) == {"LegacyGateway", "ModernDB"}


def test_semantic_rejects_node_duplicates_and_cross_type_collisions() -> None:
    ast = ArchitectureNode(
        line=1, column=1,
        components=[ComponentDefNode(line=1, column=1, name="Edge", latency=5)],
        nodes=[
            NodeDefNode(line=2, column=1, name="Edge", cost_override=Decimal("10")),
            NodeDefNode(line=3, column=1, name="DB", provider="aws", service="s3-standard"),
            NodeDefNode(line=4, column=1, name="DB", provider="aws", service="s3-standard"),
        ],
        connections=[],
        flows=[]
    )

    with pytest.raises(SLAErrorCollection) as exc_info:
        SemanticAnalyzer().analyze(ast)

    errors = exc_info.value.errors
    assert len(errors) == 2
    assert "conflicts with existing component" in errors[0].message
    assert "Duplicate node declaration: 'DB'" in errors[1].message

    ast_reverse = ArchitectureNode(
        line=1, column=1,
        components=[ComponentDefNode(line=1, column=1, name="App", latency=5)],
        nodes=[NodeDefNode(line=2, column=1, name="App", cost_override=Decimal("10"))],
        connections=[],
        flows=[]
    )
    with pytest.raises(SLAErrorCollection) as exc_rev:
        SemanticAnalyzer().analyze(ast_reverse)
    assert "conflicts with existing component" in exc_rev.value.errors[0].message


def test_semantic_distinguishes_unknown_provider_from_unknown_service() -> None:
    source = """
    node OracleApp {
        provider: "oracle"
        service:  "cloud-compute"
    }
    node AWSBad {
        provider: "aws"
        service:  "ec2-t99.omega"
    }
    """
    ast = parse_source(source)

    with pytest.raises(SLAErrorCollection) as exc_info:
        SemanticAnalyzer().analyze(ast)

    errors = exc_info.value.errors
    assert len(errors) == 2
    assert "Unknown cloud provider 'oracle' in node 'OracleApp'" in errors[0].message
    assert "Unknown service 'ec2-t99.omega' for provider 'aws' in node 'AWSBad'" in errors[1].message

def test_semantic_custom_cost_skips_catalog_lookup() -> None:
    source = """
    node StripeAPI {
        provider: "saas"
        service:  "stripe-payments"
        latency:  45ms
        cost:     25$/month
    }
    node OnPremServer {
        cost:     0$/month
        latency:  3ms
    }
    connection OnPremServer -> StripeAPI { network: "public-to-vpc" }
    flow Pay {
        contract SLA max 100ms
        contract Budget max 50$/month
        step OnPremServer -> StripeAPI
    }
    """
    ast = parse_source(source)
    validated = SemanticAnalyzer().analyze(ast)
    assert validated is ast


def test_semantic_node_completeness_and_empty_strings() -> None:
    source = """
    node ProviderOnly { provider: "aws" }
    node ServiceOnly  { service:  "ec2-t3.small" }
    node StorageOnly  { storage:  50GB }
    node EmptyStrings { provider: "" service: "" }
    """
    ast = parse_source(source)

    with pytest.raises(SLAErrorCollection) as exc_info:
        SemanticAnalyzer().analyze(ast)

    errors = exc_info.value.errors
    assert len(errors) == 5
    assert "must specify both 'provider' and 'service', or an explicit 'cost'" in errors[0].message
    assert "must specify both 'provider' and 'service', or an explicit 'cost'" in errors[1].message
    assert "must specify both 'provider' and 'service', or an explicit 'cost'" in errors[2].message
    assert "provider cannot be empty" in errors[3].message
    assert "service cannot be empty" in errors[4].message


def test_semantic_connection_network_and_manual_exclusivity_guards() -> None:
    ast = ArchitectureNode(
        line=1, column=1,
        components=[],
        nodes=[
            NodeDefNode(line=1, column=1, name="A", cost_override=Decimal("10")),
            NodeDefNode(line=2, column=1, name="B", cost_override=Decimal("10")),
        ],
        connections=[
            ConnectionDefNode(line=3, column=1, source="A", target="B", network="satellite-wan"),
            ConnectionDefNode(line=4, column=1, source="B", target="A", latency=None, network=None),
            ConnectionDefNode(line=5, column=1, source="A", target="A", latency=5, network="vpc-internal"),
        ],
        flows=[]
    )

    with pytest.raises(SLAErrorCollection) as exc_info:
        SemanticAnalyzer().analyze(ast)

    errors = exc_info.value.errors
    assert len(errors) == 3
    assert "Unknown network profile 'satellite-wan'" in errors[0].message
    assert "must specify either 'latency' or 'network'" in errors[1].message
    assert "cannot specify both 'latency' and 'network'" in errors[2].message


def test_semantic_v2_numeric_domains_and_contract_guards() -> None:
    ast = ArchitectureNode(
        line=1, column=1,
        components=[],
        nodes=[
            NodeDefNode(
                line=1, column=1, name="BadNode",
                storage_gb=-10,
                latency_override=-1,
                cost_override=Decimal("-5.00")
            ),
            NodeDefNode(
                line=2, column=1, name="NaNNode",
                cost_override=Decimal("NaN")
            ),
        ],
        connections=[],
        flows=[
            FlowDefNode(
                line=3, column=1, name="ZeroBudget",
                budget_contract=BudgetContractNode(line=4, column=5, max_monthly_cost=Decimal("0")),
                steps=[]
            ),
            FlowDefNode(
                line=5, column=1, name="NaNBudget",
                budget_contract=BudgetContractNode(line=6, column=5, max_monthly_cost=Decimal("NaN")),
                steps=[]
            ),
            FlowDefNode(
                line=7, column=1, name="NoContracts",
                steps=[]
            ),
        ]
    )

    with pytest.raises(SLAErrorCollection) as exc_info:
        SemanticAnalyzer().analyze(ast)

    errors = exc_info.value.errors
    assert len(errors) == 7
    assert "storage cannot be negative" in errors[0].message
    assert "latency cannot be negative" in errors[1].message
    assert "cost cannot be negative or non-finite" in errors[2].message
    assert "cost cannot be negative or non-finite" in errors[3].message
    assert "Budget max monthly cost must be greater than zero" in errors[4].message
    assert errors[4].line == 4
    assert "Budget max monthly cost must be greater than zero" in errors[5].message
    assert "must declare at least one contract" in errors[6].message

def test_semantic_v2_cascading_suppression_for_nodes() -> None:
    source = """
    node Web { cost: 10$/month }
    flow Broken {
        contract Budget max 50$/month
        step Web -> MissingDB
    }
    """
    ast = parse_source(source)

    with pytest.raises(SLAErrorCollection) as exc_info:
        SemanticAnalyzer().analyze(ast)

    errors = exc_info.value.errors
    assert len(errors) == 1
    assert "undeclared target component 'MissingDB'" in errors[0].message


def test_semantic_injected_custom_catalog() -> None:
    custom_catalog = CloudCatalog.from_dict({
        "providers": {
            "custom-cloud": {
                "tiny-vm": {
                    "category": "compute",
                    "icon": "custom-vm",
                    "monthly_base_cost": 5.0,
                    "storage_cost_per_gb": 0.0,
                    "base_latency_p50": 4,
                    "base_latency_p95": 10,
                    "specs": "1 vCPU",
                }
            }
        },
        "networks": {
            "local-lan": {"latency_ms": 1, "description": "Local LAN"}
        },
    })

    source = """
    node App { provider: "custom-cloud" service: "tiny-vm" }
    node DB  { provider: "custom-cloud" service: "tiny-vm" }
    connection App -> DB { network: "local-lan" }
    flow Check {
        contract SLA max 50ms
        step App -> DB
    }
    """
    ast = parse_source(source)
    SemanticAnalyzer(catalog=custom_catalog).analyze(ast)

def test_semantic_v3_validates_replicas_cache_hit_availability_and_parallel() -> None:
    source = """
    node Web {
        provider: "aws"
        service:  "ec2-t3.small"
        replicas: 0
        availability: 105%
        cache_hit: 1.5
    }
    node Cache {
        provider: "aws"
        service:  "elasticache-redis-cache.t3.micro"
    }
    node DB {
        provider: "aws"
        service:  "rds-postgres-db.t3.micro"
    }
    connection Web -> Cache { network: "vpc-internal" }

    flow BrokenV3 {
        contract Availability min 0%
        parallel {
            branch {
                cached step Web -> Cache -> DB { cache_hit: 2.0 timeout: 0ms }
            }
        }
    }
    """
    ast = parse_source(source)

    with pytest.raises(SLAErrorCollection) as exc_info:
        SemanticAnalyzer().analyze(ast)

    messages = [e.message for e in exc_info.value.errors]
    assert any("replicas must be at least 1" in m for m in messages)
    assert any("availability must be in (0, 100]" in m for m in messages)
    assert any("cache_hit must be between 0 and 1" in m for m in messages)
    assert any("Availability min must be in (0, 100]" in m for m in messages)
    assert any("Parallel block must contain at least 2 concurrent branches" in m for m in messages)
    assert any("timeout must be greater than zero" in m for m in messages)
    assert any("undeclared origin connection 'Web -> DB' or 'Cache -> DB'" in m for m in messages)


def test_semantic_v3_read_through_cached_step_passes() -> None:
    source = """
    node App   { provider: "aws" service: "ec2-t3.small" }
    node Cache { provider: "aws" service: "elasticache-redis-cache.t3.micro" }
    node DB    { provider: "aws" service: "rds-postgres-db.t3.micro" }
    connection App -> Cache { network: "vpc-internal" }
    connection Cache -> DB  { network: "vpc-internal" }

    flow ReadThrough {
        contract SLA max 100ms
        cached step App -> Cache -> DB { cache_hit: 0.80 }
    }
    """
    ast = parse_source(source)
    assert SemanticAnalyzer().analyze(ast) is ast