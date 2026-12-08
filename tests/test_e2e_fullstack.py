import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
import httpx
import pytest


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def live_api_server() -> Iterator[str]:
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        deadline = time.monotonic() + 10.0
        ready = False
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                stderr = proc.stderr.read() if proc.stderr else ""
                raise RuntimeError(f"Uvicorn exited prematurely: {stderr}")
            try:
                res = httpx.get(f"{base_url}/api/health", timeout=1.0)
                if res.status_code == 200:
                    ready = True
                    break
            except httpx.HTTPError:
                time.sleep(0.15)

        if not ready:
            raise RuntimeError("Timed out waiting for live Uvicorn server to become healthy.")

        yield base_url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def test_e2e_live_server_health_and_catalog(live_api_server: str) -> None:
    health_res = httpx.get(f"{live_api_server}/api/health", timeout=5.0)
    assert health_res.status_code == 200
    assert health_res.json() == {"status": "ok", "version": "2.0.0"}

    catalog_res = httpx.get(f"{live_api_server}/api/catalog", timeout=5.0)
    assert catalog_res.status_code == 200
    catalog = catalog_res.json()
    assert len(catalog["providers"]["aws"]) == 12
    assert len(catalog["providers"]["azure"]) == 10
    assert len(catalog["providers"]["gcp"]) == 7
    assert len(catalog["networks"]) == 6
    assert catalog["providers"]["aws"]["alb"]["availability_pct"] == 99.99
    assert catalog["networks"]["cdn-edge"]["egress_cost_per_gb"] == 0.085


def test_e2e_live_server_analyze_ecommerce_cloud_p95_and_p50(live_api_server: str) -> None:
    source = (PROJECT_ROOT / "examples" / "ecommerce-cloud.slaf").read_text(encoding="utf-8")

    res_p95 = httpx.post(
        f"{live_api_server}/api/analyze",
        json={"source": source, "percentile": "p95"},
        timeout=5.0,
    )
    assert res_p95.status_code == 200
    data_p95 = res_p95.json()
    assert data_p95["is_compliant"] is True
    assert data_p95["cost"]["total_monthly_cost"] == 51.08
    assert data_p95["flows"][0]["total_latency"] == 128
    assert data_p95["flows"][0]["bottleneck"]["name"] == "MainDB"
    assert len(data_p95["graph"]["nodes"]) == 5
    assert len(data_p95["graph"]["edges"]) == 4

    res_p50 = httpx.post(
        f"{live_api_server}/api/analyze",
        json={"source": source, "percentile": "p50"},
        timeout=5.0,
    )
    assert res_p50.status_code == 200
    data_p50 = res_p50.json()
    assert data_p50["flows"][0]["total_latency"] == 64
    assert data_p50["flows"][0]["bottleneck"]["name"] == "APIGateway -> BackendService"


def test_e2e_live_server_analyze_v1_checkout(live_api_server: str) -> None:
    source = (PROJECT_ROOT / "examples" / "checkout.slaf").read_text(encoding="utf-8")

    res = httpx.post(
        f"{live_api_server}/api/analyze",
        json={"source": source},
        timeout=5.0,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["is_compliant"] is True
    assert data["cost"]["total_monthly_cost"] == 0.0
    assert data["flows"][0]["total_latency"] == 127
    assert data["flows"][0]["bottleneck"]["name"] == "OrderService"


def test_e2e_live_server_invalid_dsl_returns_422_diagnostics(live_api_server: str) -> None:
    bad_source = 'node Bad { provider: "gcp" service: "unknown" }'

    res = httpx.post(
        f"{live_api_server}/api/analyze",
        json={"source": bad_source},
        timeout=5.0,
    )
    assert res.status_code == 422
    payload = res.json()
    assert len(payload["diagnostics"]) == 1
    assert payload["diagnostics"][0]["stage"] == "semantic"
    assert payload["diagnostics"][0]["line"] == 1
    assert payload["diagnostics"][0]["column"] == 1


def test_e2e_live_server_v3_analyze_multicloud_full_stack(live_api_server: str) -> None:
    source = (PROJECT_ROOT / "examples" / "multicloud-v3.slaf").read_text(encoding="utf-8")

    res_p95 = httpx.post(
        f"{live_api_server}/api/analyze",
        json={"source": source, "percentile": "p95"},
        timeout=5.0,
    )
    assert res_p95.status_code == 200
    data = res_p95.json()

    assert data["is_compliant"] is True
    assert data["findings"] == []
    assert data["cost"]["total_monthly_cost"] == 107.28
    assert data["cost"]["total_request_cost"] == 16.0
    assert data["cost"]["total_egress_cost"] == 14.52

    flow = data["flows"][0]
    assert flow["flow_name"] == "OrderCheckout"
    assert flow["total_latency"] == 94
    assert flow["total_latency_p50"] == 57
    assert flow["cold_miss_latency_p95"] == 137
    assert flow["async_lag_ms"] == 124
    assert flow["is_sla_met"] is True
    assert flow["is_budget_met"] is True
    assert flow["is_availability_met"] is True

    nodes_by_id = {n["id"]: n["data"] for n in data["graph"]["nodes"]}
    edges_by_id = {e["id"]: e["data"] for e in data["graph"]["edges"]}
    assert nodes_by_id["OrderAPI"]["replicas"] == 2
    assert nodes_by_id["OrderAPI"]["port"] == 8080
    assert edges_by_id["EventQueue->AsyncWorker"]["is_async"] is True
    assert edges_by_id["OrderAPI->RedisCache"]["is_cached"] is True

    res_p50 = httpx.post(
        f"{live_api_server}/api/analyze",
        json={"source": source, "percentile": "p50"},
        timeout=5.0,
    )
    assert res_p50.status_code == 200
    assert res_p50.json()["flows"][0]["total_latency"] == 57


def test_e2e_live_server_compare_endpoint(live_api_server: str) -> None:
    baseline = (PROJECT_ROOT / "examples" / "ecommerce-cloud.slaf").read_text(encoding="utf-8")
    candidate = (
        baseline
        .replace('service:  "ec2-t3.small"', 'service:  "ec2-t3.small"\n    replicas: 2')
        .replace(
            'service:  "elasticache-redis-cache.t3.micro"',
            'service:  "elasticache-redis-cache.t3.micro"\n    replicas: 2'
        )
        .replace(
            'service:  "rds-postgres-db.t3.micro"',
            'service:  "rds-postgres-db.t3.small"\n    replicas: 2'
        )
        .replace("max 80$/month", "max 150$/month")
    )

    res = httpx.post(
        f"{live_api_server}/api/compare",
        json={
            "baseline_source": baseline,
            "candidate_source": candidate,
            "percentile": "p95",
        },
        timeout=5.0,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["is_regression"] is False
    assert data["delta_critical_findings"] == -3
    assert data["flows"][0]["delta_latency"] == -17
    assert data["flows"][0]["bottleneck_shifted"] is True

    bad_res = httpx.post(
        f"{live_api_server}/api/compare",
        json={"baseline_source": baseline, "candidate_source": "node Bad { nope: 1 }"},
        timeout=5.0,
    )
    assert bad_res.status_code == 422
    assert "Candidate error" in bad_res.json()["detail"]


def test_e2e_live_server_export_all_five_formats(live_api_server: str) -> None:
    source = (PROJECT_ROOT / "examples" / "multicloud-v3.slaf").read_text(encoding="utf-8")
    expectations = [
        ("adr", "architecture-decision-record.md", "text/markdown", "-.->|"),
        ("compose", "docker-compose.generated.yml", "application/x-yaml", "order-api:"),
        ("prometheus", "prometheus-rules.yml", "application/x-yaml", "> 0.096"),
        ("terraform", "main.tf", "text/plain", 'provider "google"'),
        ("k8s", "k8s-manifests.yml", "application/x-yaml", "STARTER SKELETON / SCAFFOLDING ONLY"),
    ]

    for fmt, expected_filename, expected_ct, snippet in expectations:
        res = httpx.post(
            f"{live_api_server}/api/export",
            json={"source": source, "format": fmt, "percentile": "p95"},
            timeout=5.0,
        )
        assert res.status_code == 200
        payload = res.json()
        assert payload["format"] == fmt
        assert payload["filename"] == expected_filename
        assert payload["content_type"] == expected_ct
        assert snippet in payload["content"]


def test_container_artifacts_and_compose_invariants() -> None:
    root_ignore = (PROJECT_ROOT / ".dockerignore").read_text(encoding="utf-8")
    frontend_ignore = (PROJECT_ROOT / "frontend" / ".dockerignore").read_text(encoding="utf-8")
    api_dockerfile = (PROJECT_ROOT / "Dockerfile.api").read_text(encoding="utf-8")
    web_dockerfile = (PROJECT_ROOT / "frontend" / "Dockerfile.web").read_text(encoding="utf-8")
    nginx_conf = (PROJECT_ROOT / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    compose_yml = (PROJECT_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    verify_script = (PROJECT_ROOT / "scripts" / "verify_docker.sh").read_text(encoding="utf-8")
    pr_workflow = (PROJECT_ROOT / ".github" / "workflows" / "archsim-check.yml").read_text(encoding="utf-8")

    assert ".venv" in root_ignore
    assert "node_modules" in frontend_ignore
    assert "dist" in frontend_ignore

    assert "python:3.12-slim" in api_dockerfile
    assert "USER appuser" in api_dockerfile
    assert "EXPOSE 8000" in api_dockerfile
    assert "urllib.request.urlopen" in api_dockerfile

    assert "node:20-alpine" in web_dockerfile
    assert "nginx:1.27-alpine" in web_dockerfile
    assert "npm run build" in web_dockerfile
    assert "EXPOSE 3000" in web_dockerfile

    assert "listen 3000;" in nginx_conf
    assert "proxy_pass http://backend:8000/api/;" in nginx_conf
    assert "try_files $uri $uri/ /index.html;" in nginx_conf

    assert "condition: service_healthy" in compose_yml
    assert "127.0.0.1:8000/api/health" in compose_yml
    assert "127.0.0.1:3000/" in compose_yml

    assert "/api/compare" in verify_script
    assert "/api/export" in verify_script
    assert "sla_flow analyze" in pr_workflow
    assert (PROJECT_ROOT / "examples" / "multicloud-v3.slaf").exists()