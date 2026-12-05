#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[1/5] Building and starting ArchSim containers..."
docker compose up --build -d

echo "[2/5] Waiting for http://127.0.0.1:3000/api/health via Nginx reverse proxy..."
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

echo "[3/5] Verifying static frontend HTML on http://127.0.0.1:3000/..."
curl -fsS http://127.0.0.1:3000/ | grep -q "ArchSim"

echo "[4/5] Verifying GET /api/catalog via Nginx proxy..."
curl -fsS http://127.0.0.1:3000/api/catalog | python3 -c '
import json, sys
data = json.load(sys.stdin)
assert "aws" in data["providers"]
assert "azure" in data["providers"]
assert "vpc-internal" in data["networks"]
print("Catalog verified:", len(data["providers"]["aws"]), "AWS services,", len(data["providers"]["azure"]), "Azure services.")
'

echo "[5/5] Verifying POST /api/analyze on examples/ecommerce-cloud.slaf..."
python3 -c '
import json, pathlib, urllib.request
source = pathlib.Path("examples/ecommerce-cloud.slaf").read_text(encoding="utf-8")
payload = json.dumps({"source": source, "percentile": "p95"}).encode("utf-8")
req = urllib.request.Request(
    "http://127.0.0.1:3000/api/analyze",
    data=payload,
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=10) as resp:
    assert resp.status == 200
    data = json.loads(resp.read().decode("utf-8"))
    assert data["is_compliant"] is True
    assert data["cost"]["total_monthly_cost"] == 51.08
    assert data["flows"][0]["total_latency"] == 128
    assert data["flows"][0]["bottleneck"]["name"] == "MainDB"
    assert len(data["graph"]["nodes"]) == 5
    print("Analysis verified: 128ms p95, $51.08/mo, bottleneck=MainDB.")
'

echo "ALL DOCKER E2E CHECKS PASSED."
