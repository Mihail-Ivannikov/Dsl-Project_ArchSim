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