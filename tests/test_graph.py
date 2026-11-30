import json
import pytest
from decimal import Decimal
from sla_flow.ast_nodes import (
    ArchitectureNode,
    ComponentDefNode,
    ConnectionDefNode,
    NodeDefNode
)
from sla_flow.cost_engine import CostEngine, CostResult
from sla_flow.engine import Percentile
from sla_flow.exceptions import SLAExecutionError
from sla_flow.graph import GraphSerializer
from sla_flow.pipeline import SLAFlowPipeline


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


def test_graph_serializer_ecommerce_p95_highlights_main_db() -> None:
    bundle = SLAFlowPipeline().analyze_source(ECOMMERCE_CLOUD_SOURCE, percentile=Percentile.P95)
    payload = GraphSerializer().serialize(bundle.ast, bundle.cost_result, active_result=bundle.results[0])

    encoded = json.dumps(payload)
    decoded = json.loads(encoded)

    assert len(decoded["nodes"]) == 5
    assert len(decoded["edges"]) == 4

    nodes_by_id = {node["id"]: node for node in decoded["nodes"]}
    edges_by_id = {edge["id"]: edge for edge in decoded["edges"]}

    main_db = nodes_by_id["MainDB"]
    assert main_db["type"] == "cloudNode"
    assert main_db["data"]["icon"] == "aws-rds"
    assert main_db["data"]["category"] == "database"
    assert main_db["data"]["monthly_cost"] == 18.89
    assert main_db["data"]["latency_p50"] == 12
    assert main_db["data"]["latency_p95"] == 45
    assert main_db["data"]["is_active_in_flow"] is True
    assert main_db["data"]["is_bottleneck"] is True

    media = nodes_by_id["MediaStorage"]
    assert media["data"]["monthly_cost"] == 4.60
    assert media["data"]["latency_p95"] == 60
    assert media["data"]["is_active_in_flow"] is False
    assert media["data"]["is_bottleneck"] is False

    backend = nodes_by_id["BackendService"]
    assert backend["data"]["runtime"] == "docker-nestjs"
    assert backend["data"]["is_active_in_flow"] is True

    edge_ingress = edges_by_id["APIGateway->BackendService"]
    assert edge_ingress["animated"] is True
    assert edge_ingress["data"]["network"] == "public-to-vpc"
    assert edge_ingress["data"]["latency_ms"] == 25
    assert edge_ingress["data"]["is_active_in_flow"] is True
    assert edge_ingress["data"]["is_bottleneck"] is False

    edge_s3 = edges_by_id["BackendService->MediaStorage"]
    assert edge_s3["animated"] is False
    assert edge_s3["data"]["latency_ms"] == 5
    assert edge_s3["data"]["is_active_in_flow"] is False
    assert edge_s3["data"]["is_bottleneck"] is False


def test_graph_serializer_ecommerce_p50_highlights_network_edge_bottleneck() -> None:
    bundle = SLAFlowPipeline().analyze_source(ECOMMERCE_CLOUD_SOURCE, percentile=Percentile.P50)
    payload = GraphSerializer().serialize(bundle.ast, bundle.cost_result, active_result=bundle.results[0])

    nodes_by_id = {node["id"]: node for node in payload["nodes"]}
    edges_by_id = {edge["id"]: edge for edge in payload["edges"]}

    assert nodes_by_id["MainDB"]["data"]["is_bottleneck"] is False
    assert edges_by_id["APIGateway->BackendService"]["data"]["is_bottleneck"] is True


def test_graph_serializer_zero_flows_has_no_active_or_bottleneck_flags() -> None:
    source = """
    node Web { provider: "aws" service: "ec2-t3.small" }
    node DB  { provider: "aws" service: "rds-postgres-db.t3.micro" storage: 20GB }
    connection Web -> DB { network: "vpc-internal" }
    """
    bundle = SLAFlowPipeline().analyze_source(source)
    payload = GraphSerializer().serialize(bundle.ast, bundle.cost_result, active_result=None)

    assert len(payload["nodes"]) == 2
    assert len(payload["edges"]) == 1
    assert all(n["data"]["is_active_in_flow"] is False for n in payload["nodes"])
    assert all(n["data"]["is_bottleneck"] is False for n in payload["nodes"])
    assert payload["edges"][0]["animated"] is False
    assert payload["edges"][0]["data"]["is_active_in_flow"] is False


def test_graph_serializer_hybrid_components_docker_and_custom_nodes() -> None:
    source = """
    component LegacyProxy { latency: 10ms }
    node DockerWorker {
        runtime: "docker-python"
        latency: 25ms
        cost:    12$/month
    }
    node SaaS {
        provider: "saas"
        service:  "stripe"
        storage:  5GB
        cost:     30$/month
    }
    connection LegacyProxy -> DockerWorker { latency: 3ms }
    flow Sync {
        contract SLA max 100ms
        step LegacyProxy -> DockerWorker
    }
    """
    bundle = SLAFlowPipeline().analyze_source(source)
    payload = GraphSerializer().serialize(bundle.ast, bundle.cost_result, active_result=bundle.results[0])

    nodes_by_id = {n["id"]: n for n in payload["nodes"]}

    proxy = nodes_by_id["LegacyProxy"]
    assert proxy["data"]["kind"] == "component"
    assert proxy["data"]["icon"] == "legacy-component"
    assert proxy["data"]["monthly_cost"] == 0.0
    assert proxy["data"]["latency_p50"] == 10
    assert proxy["data"]["latency_p95"] == 10
    assert proxy["data"]["is_active_in_flow"] is True

    worker = nodes_by_id["DockerWorker"]
    assert worker["data"]["icon"] == "docker"
    assert worker["data"]["monthly_cost"] == 12.0
    assert worker["data"]["is_cost_override"] is True
    assert worker["data"]["is_bottleneck"] is True

    saas = nodes_by_id["SaaS"]
    assert saas["data"]["icon"] == "custom-node"
    assert saas["data"]["specs"] == "5GB storage"
    assert saas["data"]["latency_p50"] == 0
    assert saas["data"]["latency_p95"] == 0


def test_graph_serializer_unvalidated_network_raises_execution_error() -> None:
    ast = ArchitectureNode(
        line=1, column=1,
        components=[ComponentDefNode(line=1, column=1, name="A", latency=5)],
        nodes=[NodeDefNode(line=2, column=1, name="B", cost_override=Decimal("10"))],
        connections=[ConnectionDefNode(line=3, column=1, source="A", target="B", network="unknown-net")],
        flows=[]
    )
    cost_result = CostEngine().calculate(ast)

    with pytest.raises(SLAExecutionError) as exc_info:
        GraphSerializer().serialize(ast, cost_result, active_result=None)

    assert "Network profile 'unknown-net' not found" in str(exc_info.value)