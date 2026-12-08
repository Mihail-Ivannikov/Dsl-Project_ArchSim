import pytest
from fastapi.testclient import TestClient
from api.main import create_app
from sla_flow.catalog import CloudCatalog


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

V1_CHECKOUT_SOURCE = """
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


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "2.0.0"}


def test_catalog_endpoint(client: TestClient) -> None:
    response = client.get("/api/catalog")

    assert response.status_code == 200
    data = response.json()
    assert "aws" in data["providers"]
    assert "azure" in data["providers"]
    assert "gcp" in data["providers"]
    assert data["providers"]["aws"]["ec2-t3.small"]["monthly_base_cost"] == 15.18
    assert data["providers"]["aws"]["ec2-t3.small"]["availability_pct"] == 99.5
    assert data["providers"]["gcp"]["cloud-load-balancer"]["availability_pct"] == 99.99
    assert data["networks"]["vpc-internal"]["latency_ms"] == 1
    assert data["networks"]["cdn-edge"]["egress_cost_per_gb"] == 0.085

def test_analyze_ecommerce_cloud_p95_and_p50(client: TestClient) -> None:
    res_p95 = client.post("/api/analyze", json={"source": ECOMMERCE_CLOUD_SOURCE})
    assert res_p95.status_code == 200
    data_p95 = res_p95.json()

    assert data_p95["percentile"] == "p95"
    assert data_p95["is_compliant"] is True
    assert data_p95["active_flow"] == "CheckoutProcess"
    assert data_p95["cost"]["total_monthly_cost"] == 51.08
    assert data_p95["cost"]["most_expensive_node"]["node_name"] == "MainDB"
    assert len(data_p95["cost"]["items"]) == 5

    flow_p95 = data_p95["flows"][0]
    assert flow_p95["total_latency"] == 128
    assert flow_p95["total_latency_p50"] == 64
    assert flow_p95["total_latency_p95"] == 128
    assert flow_p95["is_sla_met"] is True
    assert flow_p95["is_budget_met"] is True
    assert flow_p95["bottleneck"]["name"] == "MainDB"

    assert len(data_p95["graph"]["nodes"]) == 5
    assert len(data_p95["graph"]["edges"]) == 4

    res_p50 = client.post(
        "/api/analyze",
        json={"source": ECOMMERCE_CLOUD_SOURCE, "percentile": "p50"}
    )
    assert res_p50.status_code == 200
    data_p50 = res_p50.json()
    assert data_p50["percentile"] == "p50"
    assert data_p50["flows"][0]["total_latency"] == 64
    assert data_p50["flows"][0]["bottleneck"]["name"] == "APIGateway -> BackendService"
    assert data_p50["flows"][0]["bottleneck"]["item_type"] == "connection"


def test_analyze_v1_checkout_backward_compatibility(client: TestClient) -> None:
    response = client.post("/api/analyze", json={"source": V1_CHECKOUT_SOURCE})

    assert response.status_code == 200
    data = response.json()
    assert data["is_compliant"] is True
    assert data["cost"]["total_monthly_cost"] == 0.0
    assert data["flows"][0]["total_latency"] == 127
    assert data["flows"][0]["bottleneck"]["name"] == "OrderService"


def test_analyze_contract_violations_return_200_with_compliant_false(client: TestClient) -> None:
    over_budget_and_sla = ECOMMERCE_CLOUD_SOURCE.replace("max 150ms", "max 100ms").replace(
        "max 80$/month", "max 40$/month"
    )
    response = client.post("/api/analyze", json={"source": over_budget_and_sla})

    assert response.status_code == 200
    data = response.json()
    assert data["is_compliant"] is False
    assert data["flows"][0]["is_sla_met"] is False
    assert data["flows"][0]["is_budget_met"] is False

    nodes_by_id = {n["id"]: n for n in data["graph"]["nodes"]}
    assert nodes_by_id["MainDB"]["data"]["is_bottleneck"] is True


def test_analyze_empty_source_returns_200(client: TestClient) -> None:
    response = client.post("/api/analyze", json={"source": ""})

    assert response.status_code == 200
    data = response.json()
    assert data["is_compliant"] is True
    assert data["active_flow"] is None
    assert data["flows"] == []
    assert data["cost"]["total_monthly_cost"] == 0.0
    assert data["graph"] == {"nodes": [], "edges": []}


def test_analyze_flow_filter_selects_target_flow(client: TestClient) -> None:
    multi_flow = """
    node Web { provider: "aws" service: "ec2-t3.small" }
    node Cache { provider: "aws" service: "elasticache-redis-cache.t3.micro" }
    node DB { provider: "aws" service: "rds-postgres-db.t3.micro" storage: 20GB }

    connection Web -> Cache { network: "vpc-internal" }
    connection Web -> DB { network: "vpc-internal" }

    flow FastRead {
        contract SLA max 50ms
        step Web -> Cache
    }

    flow SlowRead {
        contract SLA max 50ms
        step Web -> DB
    }
    """
    response = client.post("/api/analyze", json={"source": multi_flow, "flow": "FastRead"})

    assert response.status_code == 200
    data = response.json()
    assert data["active_flow"] == "FastRead"
    assert len(data["flows"]) == 1
    assert data["flows"][0]["flow_name"] == "FastRead"
    assert data["is_compliant"] is True


def test_analyze_lexical_error_accumulation_returns_422(client: TestClient) -> None:
    response = client.post("/api/analyze", json={"source": "component A # B @"})

    assert response.status_code == 422
    data = response.json()
    assert len(data["diagnostics"]) == 2
    assert data["diagnostics"][0]["stage"] == "lexical"
    assert data["diagnostics"][0]["line"] == 1
    assert data["diagnostics"][0]["column"] == 13
    assert data["diagnostics"][1]["stage"] == "lexical"
    assert data["diagnostics"][1]["column"] == 17


def test_analyze_syntax_error_returns_422(client: TestClient) -> None:
    response = client.post("/api/analyze", json={"source": "component Web { banana: 10ms }"})

    assert response.status_code == 422
    data = response.json()
    assert len(data["diagnostics"]) == 1
    assert data["diagnostics"][0]["stage"] == "syntax"
    assert data["diagnostics"][0]["line"] == 1
    assert data["diagnostics"][0]["column"] == 17


def test_analyze_semantic_error_accumulation_returns_422(client: TestClient) -> None:
    bad_semantic = """
    node App { provider: "oracle" service: "cloud-compute" }
    connection App -> MissingDB { network: "bad-net" }
    """
    response = client.post("/api/analyze", json={"source": bad_semantic})

    assert response.status_code == 422
    data = response.json()
    assert len(data["diagnostics"]) == 3
    assert all(d["stage"] == "semantic" for d in data["diagnostics"])
    assert all(d["line"] is not None and d["column"] is not None for d in data["diagnostics"])

def test_analyze_non_existent_flow_returns_422_execution_error(client: TestClient) -> None:
    response = client.post(
        "/api/analyze",
        json={"source": ECOMMERCE_CLOUD_SOURCE, "flow": "NonExistentFlow"}
    )

    assert response.status_code == 422
    data = response.json()
    assert len(data["diagnostics"]) == 1
    assert data["diagnostics"][0]["stage"] == "execution"
    assert data["diagnostics"][0]["line"] is None
    assert data["diagnostics"][0]["column"] is None
    assert "NonExistentFlow" in data["diagnostics"][0]["message"]


def test_analyze_invalid_percentile_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/analyze",
        json={"source": ECOMMERCE_CLOUD_SOURCE, "percentile": "p99"}
    )

    assert response.status_code == 422


@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://localhost:5173"])
def test_cors_preflight_headers(client: TestClient, origin: str) -> None:
    response = client.options(
        "/api/analyze",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
        }
    )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == origin


def test_custom_catalog_injection() -> None:
    custom_catalog = CloudCatalog.from_dict({
        "providers": {
            "internal": {
                "edge-box": {
                    "category": "compute",
                    "icon": "server",
                    "monthly_base_cost": 99.0,
                    "storage_cost_per_gb": 0.0,
                    "base_latency_p50": 5,
                    "base_latency_p95": 12,
                    "specs": "Bare Metal",
                }
            }
        },
        "networks": {
            "fiber": {"latency_ms": 2, "description": "Private Fiber"}
        }
    })
    custom_client = TestClient(create_app(catalog=custom_catalog))

    cat_res = custom_client.get("/api/catalog")
    assert cat_res.status_code == 200
    assert "internal" in cat_res.json()["providers"]

    source = """
    node BoxA { provider: "internal" service: "edge-box" }
    node BoxB { provider: "internal" service: "edge-box" }
    connection BoxA -> BoxB { network: "fiber" }
    flow Check {
        contract SLA max 50ms
        contract Budget max 250$/month
        step BoxA -> BoxB
    }
    """
    ana_res = custom_client.post("/api/analyze", json={"source": source})
    assert ana_res.status_code == 200
    data = ana_res.json()
    assert data["cost"]["total_monthly_cost"] == 198.0
    assert data["flows"][0]["total_latency"] == 26
    assert data["is_compliant"] is True



def test_analyze_v3_parallel_cached_async_availability_and_traffic(client: TestClient) -> None:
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
        replicas: 2
    }
    node DB {
        provider: "aws"
        service:  "rds-postgres-db.t3.micro"
        replicas: 2
        storage:  50GB
    }
    node Queue {
        provider: "aws"
        service:  "sqs-standard"
    }

    connection GW -> App    { network: "public-to-vpc" }
    connection App -> Cache { network: "vpc-internal" }
    connection App -> DB    { network: "vpc-internal" }
    connection App -> Queue { network: "queue-async-handoff" }

    flow CheckoutV3 {
        contract SLA max 120ms
        contract Budget max 150$/month
        contract Availability min 99.9%
        traffic: 10M/month

        step GW -> App { payload: 10KB }
        parallel {
            branch {
                cached step App -> Cache -> DB { cache_hit: 0.85 }
            }
            branch {
                async step App -> Queue { payload: 4KB }
            }
        }
    }
    """
    res = client.post("/api/analyze", json={"source": source, "percentile": "p95"})
    assert res.status_code == 200
    data = res.json()

    assert data["is_compliant"] is True
    assert data["cost"]["total_request_cost"] > 0
    assert data["cost"]["total_egress_cost"] > 0
    flow = data["flows"][0]
    assert flow["is_availability_met"] is True
    assert flow["async_lag_ms"] == 19
    assert flow["cold_miss_latency_p95"] > flow["total_latency"]

def test_compare_endpoint_returns_200_and_422_on_error(client: TestClient) -> None:
    candidate_source = ECOMMERCE_CLOUD_SOURCE.replace(
        'service:  "rds-postgres-db.t3.micro"',
        'service:  "rds-postgres-db.t3.small"'
    )

    res = client.post(
        "/api/compare",
        json={
            "baseline_source": ECOMMERCE_CLOUD_SOURCE,
            "candidate_source": candidate_source,
            "percentile": "p95",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["percentile"] == "p95"
    assert data["delta_total_cost"] == 13.14
    assert data["flows"][0]["delta_latency"] == -17
    assert data["flows"][0]["bottleneck_shifted"] is True
    assert data["flows"][0]["candidate_bottleneck"]["name"] == "APIGateway"

    err_res = client.post(
        "/api/compare",
        json={
            "baseline_source": ECOMMERCE_CLOUD_SOURCE,
            "candidate_source": "node Bad { unknown: 1 }",
        },
    )
    assert err_res.status_code == 422
    assert "Candidate error" in err_res.json()["detail"]

@pytest.mark.parametrize(
    "fmt, expected_filename, expected_snippet",
    [
        ("adr", "architecture-decision-record.md", "flowchart LR"),
        ("compose", "docker-compose.generated.yml", "backend-service:"),
        ("prometheus", "prometheus-rules.yml", "> 0.12"),
        ("terraform", "main.tf", "STARTER SKELETON / SCAFFOLDING ONLY"),
        ("k8s", "k8s-manifests.yml", "kind: Deployment"),
    ]
)
def test_export_endpoint_all_formats(
    client: TestClient,
    fmt: str,
    expected_filename: str,
    expected_snippet: str
) -> None:
    res = client.post(
        "/api/export",
        json={"source": ECOMMERCE_CLOUD_SOURCE, "format": fmt, "percentile": "p95"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["format"] == fmt
    assert data["filename"] == expected_filename
    assert expected_snippet in data["content"]


def test_export_endpoint_rejects_invalid_format_and_dsl(client: TestClient) -> None:
    bad_fmt = client.post(
        "/api/export",
        json={"source": ECOMMERCE_CLOUD_SOURCE, "format": "ansible"},
    )
    assert bad_fmt.status_code == 422

    bad_dsl = client.post(
        "/api/export",
        json={"source": "node Bad { unknown: 1 }", "format": "adr"},
    )
    assert bad_dsl.status_code == 422
    assert len(bad_dsl.json()["diagnostics"]) == 1