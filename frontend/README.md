# ArchSim (SLA-Flow v3)

**ArchSim (SLA-Flow v3)** is an Architecture-as-Code (AaC) static modeling, performance simulation, reliability analysis, FinOps cost estimation, and DevOps decision workbench powered by a custom Domain-Specific Language (`.slaf`).

Architects describe cloud infrastructure nodes (AWS, Azure, GCP, or custom SaaS/on-premise), network boundaries, sequential/parallel/cached/async execution flows, and SLA/Budget/Availability contracts. A hand-written Python 3.12+ compiler and simulation engine evaluates latency (`p50`/`p95` and cold-miss worst-case), composite availability, monthly cloud costs (`$/month`), static audit risks (`ARCH-001`–`ARCH-006`), what-if scenario diffs, and DevOps export artifacts—via CLI, HTTP API, or an interactive bi-directional visual studio.

> **Scope Note:** ArchSim performs deterministic logical modeling using an offline pricing, latency, and availability catalog (`sla_flow/data/catalog.json`). It does not deploy cloud infrastructure or collect live production telemetry.

---

## Core Capabilities

- **Hand-Written Compiler (`sla_flow/`):** Zero third-party runtime dependencies. Character-by-character lexer, LL(1) recursive-descent parser, immutable AST, and catalog-aware semantic analyzer.
- **Multi-Cloud Catalog (`catalog.json`):** 29 services (12 AWS, 10 Azure, 7 GCP across 9 categories) and 6 network topologies with exact `Decimal` pricing, egress rates, and availability SLAs.
- **Non-Linear Execution & FinOps Engine:**
  - `parallel { branch { ... } }` critical-path latency (`max`) with strict critical-path bottleneck isolation.
  - `cached step A -> B -> C` effective vs. cold-miss (`h = 0`) latency modeling.
  - `async step A -> B` queue decoupling (`async_lag_ms`, excluded from synchronous SLA & availability).
  - Replica redundancy availability ($1 - (1 - a_n)^r$), composite serial availability ($\prod A_n$), and monthly downtime minutes.
  - Exact `Decimal` monthly BOM: replica-scaled compute/storage, per-million request fees, and SI network egress (`payload_kb * traffic_millions * egress_cost_per_gb`).
- **Automated DevOps Linter (`ARCH-001`–`ARCH-006`):** Detects orphaned paid resources, SPOFs, exposed sensitive ports over WAN, retry storms/nested timeout inversions, multi-hop cross-region calls, and high-traffic uncached databases.
- **What-If Scenario Comparator:** Quantitative baseline vs. candidate deltas across latency, cost, availability, bottlenecks, findings, and BOM items.
- **DevOps Artifact Exporters:** Compiles `.slaf` models into Markdown ADRs (with Mermaid diagrams), Docker Compose scaffolds, Prometheus SLO alerting rules, Terraform starter skeletons, and Kubernetes Deployment/Service manifests.
- **Interactive Visual Studio (`frontend/`):** React 18, TypeScript, Monaco Editor (custom `.slaf` syntax & catalog autocomplete), React Flow + Dagre auto-layout, bi-directional drag-and-drop/wiring/inspector (`slafPatcher.ts`), Pin-as-Baseline live diffing, and 5-format Export Modal.

---

## Quickstart (Docker Compose)

```bash
docker compose up --build
```

- **ArchSim Visual Studio:** `http://localhost:3000`
- **FastAPI OpenAPI Docs:** `http://localhost:8000/docs`

Run the automated 7-step containerized smoke check (testing SPA delivery and Nginx `/api/` reverse proxying):

```bash
./scripts/verify_docker.sh
```

---

## Standalone CLI Usage (Zero Runtime Dependencies)

```bash
# Analyze v3 multi-cloud HA architecture with --strict CI gate
python3 -m sla_flow analyze examples/multicloud-v3.slaf --strict

# Analyze v2 AWS architecture at p50 or emit machine-readable JSON
python3 -m sla_flow analyze examples/ecommerce-cloud.slaf --percentile p50
python3 -m sla_flow analyze examples/ecommerce-cloud.slaf --json

# Compare baseline vs. candidate architecture
python3 -m sla_flow compare examples/ecommerce-cloud.slaf examples/multicloud-v3.slaf

# Export DevOps artifacts (adr | compose | prometheus | terraform | k8s)
python3 -m sla_flow export examples/multicloud-v3.slaf --format adr -o adr.md
python3 -m sla_flow export examples/multicloud-v3.slaf --format prometheus
python3 -m sla_flow export examples/multicloud-v3.slaf --format terraform -o main.tf
```

### Exit Code Contract
| Code | Meaning |
| :---: | :--- |
| `0` | Valid compilation, all declared contracts passed, zero regressions (and no `CRITICAL` findings under `--strict`) |
| `1` | Valid compilation, but one or more SLA, Budget, or Availability contracts failed (or regression detected in `compare`) |
| `2` | Lexical, syntax, semantic, catalog, execution, file I/O, CLI argument error, or `CRITICAL` linter findings under `--strict` |

---

## REST API Endpoints (`api/`)

| Method & Path | Description |
| :--- | :--- |
| `GET /api/health` | Service liveness check (`status: "ok"`) |
| `GET /api/catalog` | Returns all 29 AWS/Azure/GCP services and 6 network profiles |
| `POST /api/analyze` | Compiles `.slaf`, runs simulation + linter + React Flow graph serialization (`200` / `422`) |
| `POST /api/compare` | Evaluates baseline vs. candidate `.slaf` deltas and regression status (`200` / `422`) |
| `POST /api/export` | Compiles `.slaf` into `adr`, `compose`, `prometheus`, `terraform`, or `k8s` (`200` / `422`) |

---

## Local Development & Automated Testing

```bash
# Python environment & full test suite (233 tests across compiler, engines, linter, comparator, exporters, CLI, API & live TCP E2E)
python3 -m venv .venv
source .venv/bin/activate
pip install pytest -r requirements-api.txt
pytest

# Run FastAPI dev server
uvicorn api.main:app --reload --port 8000

# Frontend dev server, typecheck, build & source-patcher tests
cd frontend
npm install
npx tsc -b && npm run build
npm run dev
```

---

## Documentation

- `docs/architecture.md` — Complete system architecture, v3 EBNF grammar, mathematical models, linter rules, and deployment topology.
- `docs/implementation_details.md` — Module-by-module class, method, and algorithm technical reference.