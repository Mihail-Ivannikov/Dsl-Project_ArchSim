# ArchSim (SLA-Flow v2)

**ArchSim (SLA-Flow v2)** is an Architecture-as-Code (AaC) static modeling and performance/cost simulator driven by a custom Domain-Specific Language (`.slaf`).

Architects describe cloud infrastructure nodes, network boundaries, sequential execution flows, latency SLA limits, and monthly financial budgets. A hand-written Python 3.12+ compiler and dual simulation engine evaluates modeled latency (`p50` / `p95`), calculates monthly AWS/Azure/custom cloud costs (`$/month`), identifies bottlenecks, and renders an interactive visual architecture studio.

> **Scope Note:** ArchSim performs deterministic logical modeling using an offline pricing/latency catalog (`sla_flow/data/catalog.json`). It does not deploy cloud resources or collect live production telemetry.

---

## Core Capabilities

- **Hand-Written Compiler Front-End (`sla_flow/`):** Zero third-party runtime dependencies. Character-by-character lexer, LL(1) recursive-descent parser, immutable AST, and catalog-aware semantic analyzer.
- **Dual-Simulation Engine:**
  - **Performance Model:** Computes $C_{\text{initial}} + \sum (\text{Net}_i + C_{\text{target}_i})$ at both `p50` (median) and `p95` (tail) percentiles with node/edge bottleneck attribution.
  - **FinOps Cost Model:** Computes architecture-wide monthly compute, storage, and custom SaaS/on-premise costs using exact `Decimal` cent arithmetic and generates a Bill of Materials (BOM).
- **CLI, REST API & Visual Studio:**
  - Standalone Python CLI (`python -m sla_flow analyze ...`) with exit codes `0` (pass), `1` (SLA or Budget violation), `2` (error).
  - FastAPI backend (`api/`) serving `/api/analyze`, `/api/catalog`, and `/api/health`.
  - Interactive web studio (`frontend/`) built with React 18, TypeScript, Monaco Editor, React Flow, and Dagre auto-layout.

---

## Quickstart (Docker Compose)

Launch both the FastAPI backend and React visual studio with one command:

```bash
docker compose up --build
```

- **ArchSim Visual Studio:** `http://localhost:3000`
- **FastAPI OpenAPI Docs:** `http://localhost:8000/docs`

To run the automated live container smoke check:

```bash
./scripts/verify_docker.sh
```

---

## Standalone CLI Usage (Zero Runtime Dependencies)

```bash
# Analyze v2 cloud architecture (default p95 percentile)
python3 -m sla_flow analyze examples/ecommerce-cloud.slaf

# Evaluate at median (p50) latency
python3 -m sla_flow analyze examples/ecommerce-cloud.slaf --percentile p50

# Emit machine-readable JSON (latency, BOM, and React Flow graph)
python3 -m sla_flow analyze examples/ecommerce-cloud.slaf --json

# Analyze legacy v1 architecture
python3 -m sla_flow analyze examples/checkout.slaf --flow CheckoutProcess
```

### Exit Code Contract
| Code | Meaning |
| :---: | :--- |
| `0` | Architecture compiled cleanly and all evaluated SLA & Budget contracts passed |
| `1` | Architecture compiled cleanly, but one or more SLA or Budget contracts were violated |
| `2` | Lexical, syntax, semantic, catalog, execution, file I/O, or CLI argument error |

---

## Local Development & Testing

### Backend & Full Test Suite
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install pytest -r requirements-api.txt

# Run complete unit, integration, CLI, API, and live HTTP E2E test suite
pytest

# Run FastAPI development server
uvicorn api.main:app --reload --port 8000
```

### Frontend Development Server
```bash
cd frontend
npm install
npm run dev      # http://localhost:5173 (proxies /api -> http://localhost:8000)
npm run build    # Runs tsc --noEmit && vite build
```

---

## Documentation

- `docs/architecture.md` — System architecture, EBNF grammar, mathematical model, and error hierarchy.
- `docs/implementation_details.md` — Module-by-module class, function, and algorithm reference.
- `docs/new_concept.md` — ArchSim (SLA-Flow v2) FinOps, dual-contract, and studio specification.
- `docs/next_roadmap.md` — Engineering roadmap across Phases 7–14.
