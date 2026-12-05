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
    assert "aws" in catalog["providers"]
    assert "azure" in catalog["providers"]
    assert "vpc-internal" in catalog["networks"]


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


def test_container_artifacts_and_compose_invariants() -> None:
    root_ignore = (PROJECT_ROOT / ".dockerignore").read_text(encoding="utf-8")
    frontend_ignore = (PROJECT_ROOT / "frontend" / ".dockerignore").read_text(encoding="utf-8")
    api_dockerfile = (PROJECT_ROOT / "Dockerfile.api").read_text(encoding="utf-8")
    web_dockerfile = (PROJECT_ROOT / "frontend" / "Dockerfile.web").read_text(encoding="utf-8")
    nginx_conf = (PROJECT_ROOT / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    compose_yml = (PROJECT_ROOT / "docker-compose.yml").read_text(encoding="utf-8")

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
