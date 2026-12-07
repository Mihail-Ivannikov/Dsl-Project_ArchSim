import pytest
from dataclasses import FrozenInstanceError
from decimal import Decimal
from sla_flow.ast_nodes import ArchitectureNode, NodeDefNode
from sla_flow.catalog import CloudCatalog
from sla_flow.cost_engine import CostBreakdownItem, CostEngine, CostResult
from sla_flow.exceptions import SLAExecutionError
from sla_flow.lexer import Lexer
from sla_flow.parser import Parser
from sla_flow.semantic import SemanticAnalyzer


def compile_source(source: str) -> ArchitectureNode:
    tokens = Lexer().tokenize(source)
    ast = Parser().parse(tokens)
    return SemanticAnalyzer().analyze(ast)


def test_cost_engine_empty_architecture() -> None:
    ast = ArchitectureNode(line=1, column=1, components=[], connections=[], flows=[], nodes=[])
    result = CostEngine().calculate(ast)

    assert result.total_monthly_cost == Decimal("0.00")
    assert result.items == []
    assert result.most_expensive_node is None


def test_cost_engine_canonical_ecommerce_cloud() -> None:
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
    """
    ast = compile_source(source)
    result = CostEngine().calculate(ast)

    assert result.total_monthly_cost == Decimal("51.08")
    assert len(result.items) == 5
    assert result.most_expensive_node is not None
    assert result.most_expensive_node.node_name == "MainDB"
    assert result.most_expensive_node.total_cost == Decimal("18.89")

    by_name = {item.node_name: item for item in result.items}
    assert by_name["APIGateway"].total_cost == Decimal("0.00")
    assert by_name["BackendService"].total_cost == Decimal("15.18")
    assert by_name["Cache"].total_cost == Decimal("12.41")
    assert by_name["MainDB"].base_cost == Decimal("13.14")
    assert by_name["MainDB"].storage_cost == Decimal("5.75")
    assert by_name["MainDB"].total_cost == Decimal("18.89")
    assert by_name["MediaStorage"].base_cost == Decimal("0.00")
    assert by_name["MediaStorage"].storage_cost == Decimal("4.60")
    assert by_name["MediaStorage"].total_cost == Decimal("4.60")
    assert all(not item.is_override for item in result.items)


def test_cost_engine_custom_overrides_and_enterprise_discount() -> None:
    source = """
    node OnPremBox {
        cost: 0$/month
        latency: 3ms
    }
    node StripeAPI {
        provider: "saas"
        service:  "stripe-payments"
        storage:  10GB
        cost:     25.50$/month
    }
    node DiscountedEC2 {
        provider: "aws"
        service:  "ec2-t3.small"
        cost:     10$/month
    }
    """
    ast = compile_source(source)
    result = CostEngine().calculate(ast)

    assert result.total_monthly_cost == Decimal("35.50")
    by_name = {item.node_name: item for item in result.items}

    assert by_name["OnPremBox"].provider == "custom"
    assert by_name["OnPremBox"].service == "custom"
    assert by_name["OnPremBox"].total_cost == Decimal("0.00")
    assert by_name["OnPremBox"].is_override is True

    assert by_name["StripeAPI"].provider == "saas"
    assert by_name["StripeAPI"].service == "stripe-payments"
    assert by_name["StripeAPI"].storage_cost == Decimal("0.00")
    assert by_name["StripeAPI"].total_cost == Decimal("25.50")
    assert by_name["StripeAPI"].is_override is True

    assert by_name["DiscountedEC2"].total_cost == Decimal("10.00")
    assert by_name["DiscountedEC2"].is_override is True


def test_cost_engine_hybrid_legacy_component_and_cloud_node() -> None:
    source = """
    component LegacyGateway { latency: 10ms }
    node AppServer {
        provider: "aws"
        service:  "ec2-t3.small"
    }
    """
    ast = compile_source(source)
    result = CostEngine().calculate(ast)

    assert result.total_monthly_cost == Decimal("15.18")
    assert len(result.items) == 2

    by_name = {item.node_name: item for item in result.items}
    assert by_name["LegacyGateway"] == CostBreakdownItem(
        node_name="LegacyGateway",
        provider="custom",
        service="component",
        base_cost=Decimal("0.00"),
        storage_gb=0,
        storage_cost=Decimal("0.00"),
        total_cost=Decimal("0.00"),
        is_override=True
    )


def test_cost_engine_bom_sum_matches_total_after_quantization() -> None:
    source = """
    node BucketA {
        provider: "aws"
        service:  "s3-standard"
        storage:  1GB
    }
    node BucketB {
        provider: "aws"
        service:  "s3-standard"
        storage:  1GB
    }
    """
    ast = compile_source(source)
    result = CostEngine().calculate(ast)

    assert result.items[0].storage_cost == Decimal("0.02")
    assert result.items[1].storage_cost == Decimal("0.02")
    assert sum((i.total_cost for i in result.items), Decimal("0.00")) == result.total_monthly_cost
    assert result.total_monthly_cost == Decimal("0.04")


def test_cost_engine_immutability() -> None:
    ast = compile_source('node Web { provider: "aws" service: "ec2-t3.small" }')
    result = CostEngine().calculate(ast)

    assert isinstance(result, CostResult)
    with pytest.raises(FrozenInstanceError):
        result.total_monthly_cost = Decimal("0.00")  # type: ignore

    with pytest.raises(FrozenInstanceError):
        result.items[0].total_cost = Decimal("0.00")  # type: ignore


def test_cost_engine_unvalidated_ast_errors() -> None:
    missing_service_ast = ArchitectureNode(
        line=1, column=1,
        components=[],
        nodes=[NodeDefNode(line=1, column=1, name="Bad", provider="aws", service="nonexistent")],
        connections=[],
        flows=[]
    )
    with pytest.raises(SLAExecutionError) as exc_svc:
        CostEngine().calculate(missing_service_ast)
    assert "not found in catalog" in str(exc_svc.value)

    incomplete_ast = ArchitectureNode(
        line=1, column=1,
        components=[],
        nodes=[NodeDefNode(line=1, column=1, name="Incomplete")],
        connections=[],
        flows=[]
    )
    with pytest.raises(SLAExecutionError) as exc_inc:
        CostEngine().calculate(incomplete_ast)
    assert "lacks provider/service and explicit cost override" in str(exc_inc.value)


def test_cost_engine_injected_custom_catalog() -> None:
    custom_catalog = CloudCatalog.from_dict({
        "providers": {
            "private": {
                "blade": {
                    "category": "compute",
                    "icon": "server",
                    "monthly_base_cost": 42.50,
                    "storage_cost_per_gb": 0.10,
                    "base_latency_p50": 5,
                    "base_latency_p95": 10,
                    "specs": "4 vCPU",
                }
            }
        },
        "networks": {}
    })
    ast = ArchitectureNode(
        line=1, column=1,
        components=[],
        nodes=[NodeDefNode(line=1, column=1, name="Node1", provider="private", service="blade", storage_gb=15)],
        connections=[],
        flows=[]
    )
    result = CostEngine(catalog=custom_catalog).calculate(ast)
    assert result.total_monthly_cost == Decimal("44.00")


def test_cost_engine_v3_replicas_traffic_requests_and_si_egress() -> None:
    source = """
    node GW {
        provider: "aws"
        service:  "api-gateway-http"
    }
    node App {
        provider: "aws"
        service:  "ec2-t3.small"
        replicas: 2
    }
    node Cache {
        provider: "aws"
        service:  "elasticache-redis-cache.t3.micro"
    }
    node Fn {
        provider: "aws"
        service:  "lambda-standard"
    }

    connection GW -> App    { network: "public-to-vpc" }
    connection App -> Cache { network: "vpc-internal" }
    connection App -> Fn    { network: "aws-backbone" }

    flow Checkout {
        contract SLA max 200ms
        contract Budget max 100$/month
        traffic: 10M/month

        step GW -> App { payload: 10KB }
        cached step App -> Cache -> Fn { cache_hit: 0.80 payload: 50KB }
    }
    """
    ast = compile_source(source)
    result = CostEngine().calculate(ast)

    by_name = {item.node_name: item for item in result.items}

    # GW: $0 base + 10M*$1.00 ($10.00 req) + 10KB*10M=100GB*$0.09 ($9.00 egress) = $19.00
    assert by_name["GW"].request_cost == Decimal("10.00")
    assert by_name["GW"].egress_cost == Decimal("9.00")
    assert by_name["GW"].total_cost == Decimal("19.00")

    # App: 2 * $15.18 ($30.36) + 50KB*10M*0.20=100GB*$0.01 ($1.00 egress) = $31.36
    assert by_name["App"].replicas == 2
    assert by_name["App"].base_cost == Decimal("30.36")
    assert by_name["App"].egress_cost == Decimal("1.00")
    assert by_name["App"].total_cost == Decimal("31.36")

    # Cache: $12.41
    assert by_name["Cache"].total_cost == Decimal("12.41")

    # Fn: (1 - 0.80) * 10M = 2M * $0.20 = $0.40
    assert by_name["Fn"].request_cost == Decimal("0.40")
    assert by_name["Fn"].total_cost == Decimal("0.40")

    assert result.total_request_cost == Decimal("10.40")
    assert result.total_egress_cost == Decimal("10.00")
    assert result.total_monthly_cost == Decimal("63.17")
    assert sum((i.total_cost for i in result.items), Decimal("0.00")) == result.total_monthly_cost