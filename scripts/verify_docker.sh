#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[1/7] Building and starting ArchSim containers..."
docker compose up --build -d

echo "[2/7] Waiting for http://127.0.0.1:3000/api/health via Nginx reverse proxy..."
for i in $(seq 1 30); do
    if curl -fsS http://127.0.0.1:3000/api/health >/dev/null 2>&1; then
        break
    fi
    if [ "$i" -eq 30 ]; then
        echo "ERROR: Stack did not become healthy within 60 seconds." >&2
        docker compose logs
        exit 1
    fi
    sleep 2
done

echo "[3/7] Verifying static frontend HTML on http://127.0.0.1:3000/..."
curl -fsS http://127.0.0.1:3000/ | grep -q "ArchSim"

echo "[4/7] Verifying GET /api/catalog (AWS + Azure + GCP + v3 metadata)..."
curl -fsS http://127.0.0.1:3000/api/catalog | python3 -c '
import json, sys
data = json.load(sys.stdin)
assert len(data["providers"]["aws"]) == 12
assert len(data["providers"]["azure"]) == 10
assert len(data["providers"]["gcp"]) == 7
assert len(data["networks"]) == 6
assert data["providers"]["aws"]["alb"]["availability_pct"] == 99.99
assert data["networks"]["cdn-edge"]["egress_cost_per_gb"] == 0.085
print("Catalog verified: 29 services (12 AWS, 10 Azure, 7 GCP), 6 networks.")
'

echo "[5/7] Verifying POST /api/analyze on v2 and v3 examples..."
python3 -c '
import json, pathlib, urllib.request

def post_json(url: str, body: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        assert resp.status == 200
        return json.loads(resp.read().decode("utf-8"))

v2_src = pathlib.Path("examples/ecommerce-cloud.slaf").read_text(encoding="utf-8")
v2_data = post_json("http://127.0.0.1:3000/api/analyze", {"source": v2_src, "percentile": "p95"})
assert v2_data["is_compliant"] is True
assert v2_data["cost"]["total_monthly_cost"] == 51.08
assert v2_data["flows"][0]["total_latency"] == 128
assert v2_data["flows"][0]["bottleneck"]["name"] == "MainDB"

v3_src = pathlib.Path("examples/multicloud-v3.slaf").read_text(encoding="utf-8")
v3_data = post_json("http://127.0.0.1:3000/api/analyze", {"source": v3_src, "percentile": "p95"})
assert v3_data["is_compliant"] is True
assert v3_data["findings"] == []
assert v3_data["cost"]["total_monthly_cost"] == 107.28
assert v3_data["flows"][0]["total_latency"] == 94
print("Analyze verified: ecommerce-cloud (128ms, $51.08/mo) + multicloud-v3 (94ms, $107.28/mo, 0 findings).")
'

echo "[6/7] Verifying POST /api/compare via Nginx proxy..."
python3 -c '
import json, pathlib, urllib.request

base = pathlib.Path("examples/ecommerce-cloud.slaf").read_text(encoding="utf-8")
cand = base.replace("rds-postgres-db.t3.micro", "rds-postgres-db.t3.small")
payload = json.dumps({
    "baseline_source": base,
    "candidate_source": cand,
    "percentile": "p95",
}).encode("utf-8")
req = urllib.request.Request(
    "http://127.0.0.1:3000/api/compare",
    data=payload,
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=10) as resp:
    assert resp.status == 200
    data = json.loads(resp.read().decode("utf-8"))
    assert data["delta_total_cost"] == 13.14
    assert data["flows"][0]["delta_latency"] == -17
    print("Compare verified: delta_latency=-17ms, delta_total_cost=+$13.14/mo.")
'

echo "[7/7] Verifying POST /api/export across all 5 formats via Nginx proxy..."
python3 -c '
import json, pathlib, urllib.request

src = pathlib.Path("examples/multicloud-v3.slaf").read_text(encoding="utf-8")
checks = [
    ("adr", "flowchart LR"),
    ("compose", "order-api:"),
    ("prometheus", "> 0.096"),
    ("terraform", "STARTER SKELETON / SCAFFOLDING ONLY"),
    ("k8s", "kind: Deployment"),
]
for fmt, expected in checks:
    payload = json.dumps({"source": src, "format": fmt, "percentile": "p95"}).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:3000/api/export",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        assert resp.status == 200
        data = json.loads(resp.read().decode("utf-8"))
        assert expected in data["content"]
print("Export verified: all 5 formats (adr, compose, prometheus, terraform, k8s) passed.")
'

echo "ALL 7 DOCKER E2E CHECKS PASSED."