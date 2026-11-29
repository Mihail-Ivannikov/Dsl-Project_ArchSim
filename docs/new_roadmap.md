# ArchSim (SLA-Flow v2) — Engineering Development Roadmap

## Baseline State

**Phases 1–6 (SLA-Flow v1)** are complete and verified by 57 passing `pytest` tests:
- Core primitives (`tokens.py`, `exceptions.py`, `ast_nodes.py`)
- Hand-written scanner (`lexer.py`) and LL(1) recursive-descent parser (`parser.py`)
- Multi-pass validator (`semantic.py`) and deterministic sequential engine (`engine.py`)
- Facade (`pipeline.py`), CLI (`cli.py`, `__main__.py`), and `examples/checkout.slaf`

All subsequent phases (Phases 7–14) build incrementally on top of this foundation without breaking existing v1 tests or introducing third-party runtime dependencies into the core `sla_flow/` package.

---

## Dependency Overview

```text
Phase 7 (Cloud Catalog)
   │
   ▼
Phase 8 (DSL v2: Tokens, AST, Lexer, Parser)
   │
   ▼
Phase 9 (Catalog-Aware Semantic Analyzer)
   │
   ▼
Phase 10 (Dual Engine: p50/p95 Latency + FinOps Cost & BOM)
   │
   ▼
Phase 11 (Pipeline v2, CLI v2 & Graph Serializer)
   │
   ▼
Phase 12 (FastAPI Backend Service)
   │
   ▼
Phase 13 (React + Monaco + React Flow Visual Studio)
   │
   ▼
Phase 14 (Docker Compose, E2E Integration & Final Documentation)
```

---

## Phase 7: Cloud Pricing & Latency Catalog

- **Objective:** Establish the deterministic offline cloud service and network profile catalog with strict typed loading and lookup interfaces.
- **Engineering Work:**
  - Author `sla_flow/data/catalog.json` containing realistic AWS services (`api-gateway-http`, `ec2-t3.small`, `ec2-t3.medium`, `elasticache-redis-cache.t3.micro`, `rds-postgres-db.t3.micro`, `rds-postgres-db.t3.small`, `s3-standard`, `lambda-standard`), Azure services (`vm-b1s`, `azure-sql-basic`, `azure-blob-standard`), and network profiles (`vpc-internal`, `aws-backbone`, `public-to-vpc`, `cross-region`).
  - Implement immutable dataclasses (`ServiceProfile`, `NetworkProfile`) and `CloudCatalog` class with `from_file()`, `default()`, `get_service(provider, service)`, `get_network(profile)`, and `to_dict()`.
  - Validate catalog integrity on load (non-negative costs and latencies, `base_latency_p95 >= base_latency_p50`).
- **Files:** `sla_flow/data/catalog.json`, `sla_flow/catalog.py`, `tests/test_catalog.py`.
- **Dependencies:** Phase 1 (`SLAFlowException`).
- **Deliverable:** Self-contained, standard-library `CloudCatalog` module loading verified pricing/latency profiles.
- **Acceptance Criteria:**
  - Default catalog loads via `importlib.resources` or package-relative `Path` regardless of working directory.
  - Known AWS/Azure services and networks resolve in $O(1)$ time.
  - Unknown providers/services/networks return `None` cleanly.
  - Malformed catalog JSON or invalid numeric bounds are rejected on load.

---

## Phase 8: DSL v2 Language Extension (Tokens, AST, Lexer & Parser)

- **Objective:** Extend the hand-written compiler front-end to parse v2 cloud nodes, explicit cost overrides, string literals, decimal budgets, network profiles, and dual contracts while keeping all 57 v1 tests passing without modification.
- **Engineering Work:**
  - **Tokens (`tokens.py`):** Add `NODE`, `BUDGET`, `MONTH`, `STRING`, `DOLLAR`, `SLASH`.
  - **AST (`ast_nodes.py`):**
    - Add `NodeDefNode(ASTNode)` (`name: str`, `provider: str | None = None`, `service: str | None = None`, `runtime: str | None = None`, `storage_gb: int = 0`, `latency_override: int | None = None`, `cost_override: Decimal | None = None`).
    - Add `BudgetContractNode(ASTNode)` (`max_monthly_cost: Decimal`).
    - Extend `ConnectionDefNode` with `latency: int | None = None` and `network: str | None = None`.
    - Extend `FlowDefNode` to support both `sla_contract: ContractNode | None` and `budget_contract: BudgetContractNode | None`. **Backward-compatibility invariant:** In `ast_nodes.py`, `FlowDefNode` must implement a backward-compatible `@property def contract(self) -> ContractNode` returning `self.sla_contract` (and accept `contract` cleanly where v1 callers construct it) so existing v1 tests pass without modification.
    - Extend `ArchitectureNode` with `nodes: list[NodeDefNode] = field(default_factory=list)` so existing v1 constructors omitting `nodes` remain valid.
  - **Lexer (`lexer.py`):**
    - Add `_scan_string()` (handling unterminated strings and newline guards), decimal number scanning (rejecting multiple dots such as `12.3.4`), `$` (`DOLLAR`), `/` (`SLASH`), and updated `KEYWORDS` map (`node`, `Budget`, `month`).
    - **Comment precedence invariant:** In `lexer.py`, character lookahead for comments (`char == '/' and _peek() == '/'`) must be evaluated with strict priority before single-character `SLASH` token emission to prevent breaking comment parsing.
  - **Parser (`parser.py`):**
    - Add `_parse_node()` with attribute dispatch for `provider`, `service`, `runtime`, `storage` (`NUMBER "GB"`), `latency` (`NUMBER "ms"`), and `cost` (`NUMBER "$" "/" "month"`), rejecting duplicate or unknown attribute keys within a block.
    - Extend `_parse_connection()` to accept either `latency: <N>ms` or `network: "<profile>"`.
    - Extend `_parse_flow()` to parse one or more contracts (`contract SLA max <N>ms` and/or `contract Budget max <N>$/month`) followed by one or more `step` statements.
- **Files:** `sla_flow/tokens.py`, `sla_flow/ast_nodes.py`, `sla_flow/lexer.py`, `sla_flow/parser.py`, `tests/test_tokens.py`, `tests/test_ast_nodes.py`, `tests/test_lexer.py`, `tests/test_parser.py`.
- **Dependencies:** Phases 1–3.
- **Deliverable:** Backward-compatible v2 front-end parsing both `examples/checkout.slaf` and `examples/ecommerce-cloud.slaf` as well as custom `cost`-overridden nodes.
- **Acceptance Criteria:**
  - All 57 existing v1 tests pass without modification.
  - Comments (`// ...`) and division/budget slashes (`$/month`) coexist with zero lexing ambiguity.
  - String literals, decimal numbers, `GB`, `node`, `cost`, `network`, and `Budget` contracts tokenize and parse with exact `(line, column)` coordinates.
  - Unterminated strings, malformed decimals, duplicate node attributes, unknown node attributes, and flows with zero contracts fail cleanly with precise errors.

---

## Phase 9: Catalog-Aware Semantic Analysis

- **Objective:** Validate v2 cloud references, uncataloged custom cost nodes, contract uniqueness, and domain constraints while preserving cascading error suppression.
- **Engineering Work:**
  - Inject `CloudCatalog` into `SemanticAnalyzer.__init__(catalog: CloudCatalog | None = None)` (defaulting to `CloudCatalog.default()`).
  - Unify symbol namespace across `component` and `node` declarations so a `node` and `component` cannot share the same identifier.
  - Enforce the node completeness rule: every `node` must specify either (`provider` AND `service`) OR an explicit `cost` (or both).
  - **Uncataloged node rule:** If a node specifies an explicit `cost: X$/month`, the `SemanticAnalyzer` skips the `catalog.providers` lookup for that node, allowing custom SaaS and on-premise components without throwing unknown-service errors.
  - For nodes without an explicit `cost`, validate that `(provider, service)` exists in `catalog.providers`.
  - Validate that every `connection` using `network` references a valid key in `catalog.networks`.
  - Validate numeric domain bounds: `storage_gb >= 0`, `latency_override >= 0`, `cost_override >= 0`, `sla_contract.max_latency > 0`, and `budget_contract.max_monthly_cost > 0`.
  - Reject duplicate `SLA` or duplicate `Budget` contracts within the same `flow`.
- **Files:** `sla_flow/semantic.py`, `tests/test_semantic.py`.
- **Dependencies:** Phase 7 (Cloud Catalog), Phase 8 (DSL v2 AST).
- **Deliverable:** Catalog-aware `SemanticAnalyzer` accumulating all structural, referential, and catalog errors cleanly.
- **Acceptance Criteria:**
  - Catalog-backed nodes with invalid provider or unknown service produce coordinate-accurate `SLASemanticError`s.
  - Custom nodes with explicit `cost: 25$/month` and uncataloged provider/service (e.g., `"saas"` / `"stripe-payments"`) pass semantic validation cleanly.
  - Nodes lacking both (`provider` + `service`) and `cost` are rejected.
  - Unknown network profiles, cross-type name collisions (`component Web` + `node Web`), duplicate contracts, and invalid domain values are accumulated and rejected.
  - Cascading error suppression and re-entrancy remain intact.

---

## Phase 10: Dual-Simulation Engine (p50/p95 Latency + FinOps Cost & BOM)

- **Objective:** Implement the FinOps cost engine alongside `p50`/`p95` latency simulation in the domain layer.
- **Engineering Work:**
  - **Cost Engine (`sla_flow/cost_engine.py`):**
    - Define frozen dataclasses `CostBreakdownItem(node_name, provider, service, base_cost, storage_gb, storage_cost, total_cost, is_override)` and `CostResult(total_monthly_cost, items, most_expensive_node)`.
    - Implement `CostEngine(catalog)` using `decimal.Decimal` arithmetic to compute total provisioned monthly cost across all architecture nodes: uses `cost_override` directly when specified, otherwise `monthly_base_cost + storage_gb * storage_cost_per_gb` from `CloudCatalog`.
  - **Performance Engine Update (`sla_flow/engine.py`):**
    - Add `Percentile(Enum)` (`P50 = "p50"`, `P95 = "p95"`).
    - Resolve node latency from `latency_override` (if provided), else `catalog.get_service(...)` (`base_latency_p50` / `base_latency_p95`), else `0ms` for uncataloged cost-only nodes. Resolve connection latency from explicit `latency` or `catalog.get_network(...)`.
    - Extend `ExecutionResult` with `total_latency_p50`, `total_latency_p95`, `evaluated_percentile`, `is_sla_met: bool | None`, `total_monthly_cost: Decimal`, `max_budget: Decimal | None`, `is_budget_met: bool | None`, `cost_breakdown: list[CostBreakdownItem]`, and `is_compliant: bool`.
    - Enforce the Budget scope contract: every flow's `Budget` contract validates against the architecture's Total Provisioned Monthly Cost.
- **Files:** `sla_flow/cost_engine.py`, `sla_flow/engine.py`, `tests/test_cost_engine.py`, `tests/test_engine.py`.
- **Dependencies:** Phase 7 (Cloud Catalog), Phase 9 (Semantic Analysis).
- **Deliverable:** Dual-evaluation domain engine reproducing `checkout.slaf` (`127ms`), `ecommerce-cloud.slaf` (`$51.08/month`, exact `p50`/`p95` totals, BOM, bottleneck), and custom SaaS/on-prem overrides.
- **Acceptance Criteria:**
  - `ecommerce-cloud.slaf` computes exact total monthly cost `$51.08` (`15.18 + 12.41 + 18.89 + 4.60`) with zero floating-point drift.
  - Nodes with explicit `cost` override use their declared monthly cost accurately in both BOM and total architecture cost.
  - `p50` and `p95` traces, SLA-only, Budget-only, and dual SLA+Budget contracts evaluate accurately.

---

## Phase 11: Pipeline v2, CLI v2 & Graph Topology Serializer

- **Objective:** Update the orchestration facade and CLI for dual-contract reporting and add a clean JSON/graph serialization layer for downstream API consumers.
- **Engineering Work:**
  - Update `SLAFlowPipeline` to accept `catalog`, optional `percentile: Percentile = Percentile.P95`, and return structured analysis bundles (`AnalysisBundle` containing validated `ast`, `results`, and `cost_result`).
  - Implement `sla_flow/graph.py` (`GraphSerializer`) converting the validated AST + `ExecutionResult` into React Flow compatible `nodes` (with provider, service, icon, specs, monthly cost, `p50`/`p95` latency, `is_bottleneck` flag) and `edges` (with network profile, latency, `is_active_in_flow`, `is_bottleneck` flag).
  - Update `ReportFormatter` and `cli.py`:
    - Add `--percentile p50|p95` flag (default `p95`) and `--json` output flag to `analyze`.
    - Display both SLA status (`p50`/`p95`) and Budget status + Bill of Materials (BOM) table in terminal output.
    - Preserve exit code contract: `0` (all declared contracts pass), `1` (SLA or Budget contract violated), `2` (compilation/runtime/I/O error).
  - Add canonical v2 example `examples/ecommerce-cloud.slaf`.
- **Files:** `sla_flow/graph.py`, `sla_flow/pipeline.py`, `sla_flow/cli.py`, `examples/ecommerce-cloud.slaf`, `tests/test_graph.py`, `tests/test_cli.py`.
- **Dependencies:** Phase 10 (Dual Engine).
- **Deliverable:** Upgraded CLI supporting dual contracts, `--percentile`, `--json`, and verified graph export.
- **Acceptance Criteria:**
  - `python -m sla_flow analyze examples/ecommerce-cloud.slaf` outputs latency trace, bottleneck, BOM table, budget verdict, and exits `0`.
  - Violating either SLA or Budget exits `1`.
  - `GraphSerializer` outputs deterministic JSON-serializable node/edge structures accurately flagging bottleneck and active flow paths.

---

## Phase 12: FastAPI Backend Service

- **Objective:** Expose the Python SLA-Flow v2 engine as a stateless HTTP JSON API without leaking web framework dependencies into `sla_flow/`.
- **Engineering Work:**
  - Create dedicated `api/` package with Pydantic request/response schemas (`AnalyzeRequest`, `AnalyzeResponse`, `DiagnosticItem`, `ErrorResponse`).
  - Implement `api/main.py` with FastAPI, CORS configuration for local frontend development, and three endpoints:
    - `POST /api/analyze`: Runs `SLAFlowPipeline` + `GraphSerializer`. Returns HTTP `200` with full simulation results + graph JSON on valid DSL (whether contracts pass or fail), or HTTP `422` with structured `diagnostics` array (`stage`, `line`, `column`, `message`) on lexical/syntax/semantic/execution errors.
    - `GET /api/catalog`: Returns `CloudCatalog.default().to_dict()`.
    - `GET /api/health`: Returns `{"status": "ok"}`.
  - Isolate API dependencies (`fastapi`, `uvicorn`, `httpx`) in `requirements-api.txt` so core `sla_flow/` stays dependency-free.
- **Files:** `api/__init__.py`, `api/schemas.py`, `api/main.py`, `requirements-api.txt`, `tests/test_api.py`.
- **Dependencies:** Phase 11 (Pipeline v2 & Graph Serializer).
- **Deliverable:** Fully tested FastAPI service using `fastapi.testclient.TestClient`.
- **Acceptance Criteria:**
  - `POST /api/analyze` returns accurate latency, cost, BOM, and React Flow graph JSON for `ecommerce-cloud.slaf` and `checkout.slaf`.
  - Invalid DSL returns HTTP `422` with exact 1-based `(line, column)` diagnostics for every accumulated lexical/semantic error.
  - `GET /api/catalog` and `GET /api/health` return HTTP `200` with expected schemas.

---

## Phase 13: Interactive Visual Studio Frontend (React + Monaco + React Flow)

- **Objective:** Build the three-panel interactive web studio for live `.slaf` editing, cloud topology visualization, and FinOps/SLA decision analysis.
- **Engineering Work:**
  - Scaffold `frontend/` with Vite, React 18, TypeScript, and TailwindCSS.
  - **Left Panel (`DslEditor`):** Integrate `@monaco-editor/react` with custom `.slaf` Monarch tokenizer syntax highlighting, preset template switcher (`checkout.slaf`, `ecommerce-cloud.slaf`), and inline red squiggly markers synced to API `diagnostics`.
  - **Center Panel (`ArchitectureCanvas`):** Integrate `reactflow` + `dagre` auto-layout (`LR`/`TB`). Build custom cloud node components displaying provider icon (AWS/Azure/Docker/Custom SVG set), node name, service label, monthly cost badge, and `p95` latency badge. Animate edges belonging to the selected flow and highlight the bottleneck node/edge with pulsing red styling.
  - **Right Panel (`MetricsDashboard`):** Implement flow selector dropdown, `p50`/`p95` toggle, SLA Latency Gauge, Monthly Budget Gauge, step-by-step Execution Trace list, and Cloud Bill of Materials (BOM) table.
  - Implement typed API client (`src/api/client.ts`) with debounced analysis calls (300ms) and clean loading/error states.
- **Files:** `frontend/package.json`, `frontend/vite.config.ts`, `frontend/src/types/analysis.ts`, `frontend/src/api/client.ts`, `frontend/src/components/DslEditor.tsx`, `frontend/src/components/ArchitectureCanvas.tsx`, `frontend/src/components/CloudNode.tsx`, `frontend/src/components/MetricsDashboard.tsx`, `frontend/src/App.tsx`.
- **Dependencies:** Phase 12 (FastAPI Backend Service).
- **Deliverable:** Production-buildable TypeScript React SPA rendering live DSL simulations.
- **Acceptance Criteria:**
  - `npm run build` compiles with zero TypeScript errors.
  - Editing latency, storage GB, custom cost, or service tier in Monaco updates canvas badges, gauges, BOM, and bottleneck pulse automatically.
  - Syntax/semantic errors underline the exact failing line and column in Monaco without crashing the canvas.

---

## Phase 14: Containerization (Docker Compose), E2E Verification & Documentation

- **Objective:** Package backend and frontend into a single-command reproducible runtime and finalize technical documentation and demonstration scripts.
- **Engineering Work:**
  - Author `Dockerfile.api` (slim Python 3.12 image running Uvicorn on port `8000`).
  - Author `frontend/Dockerfile.web` (Node 20 build stage + Nginx serving static bundle on port `3000` with reverse proxy `/api/` → `http://backend:8000/api/`).
  - Author `docker-compose.yml` wiring `backend` (with healthcheck) and `frontend` (`depends_on` healthy backend).
  - Write end-to-end smoke test verifying container health, `/api/catalog`, and `/api/analyze` over HTTP.
  - Update `README.md`, `docs/architecture.md`, and `docs/implementation_details.md` to document v2 capabilities, CLI usage, API contracts, and `docker compose up` instructions.
- **Files:** `Dockerfile.api`, `frontend/Dockerfile.web`, `frontend/nginx.conf`, `docker-compose.yml`, `README.md`, updated `docs/`.
- **Dependencies:** Phase 12 & Phase 13.
- **Deliverable:** One-command working full-stack studio (`docker compose up`) with green backend test suite and frontend production build.
- **Acceptance Criteria:**
  - `docker compose up --build` starts both services cleanly with zero manual setup.
  - Visiting `http://localhost:3000` loads the studio, renders `ecommerce-cloud.slaf`, displays `PASS` for both SLA and `$51.08 / $80.00` Budget, and updates live on edits.
  - Full `pytest` suite passes across core engine, CLI, and FastAPI endpoints.

---

## v2 Scope Boundary

### Included in v2 MVP
- Offline AWS & Azure pricing/latency catalog (`catalog.json`).
- Backward-compatible DSL v2 (`node`, `provider`, `service`, `runtime`, `storage`, `cost`, `network`, `Budget`).
- Custom on-premise and third-party SaaS nodes via explicit `cost: X$/month` overrides.
- Dual-simulation engine (`p50`/`p95` latency + architecture-wide monthly cost + BOM).
- CLI v2 (`--percentile`, `--json`) + FastAPI REST API + React Flow/Monaco Web Studio.
- Single-command `docker compose up` packaging.

### Explicitly Postponed (Out of Scope for v2)
- Live cloud billing API polling (AWS Price List API / Azure Retail Prices API).
- Traffic-volume simulation (`requests_per_second`, data egress tiers, auto-scaling groups).
- Concurrent/parallel flow blocks (`async { ... }`) and stochastic Monte Carlo simulation.
- Generating Terraform / Docker Compose infrastructure manifests from `.slaf` files.
- Multi-user authentication, database persistence, or saved project workspaces.

---

## Key Architectural Decisions & Risk Controls

1. **Zero Core Dependency Pollution:** FastAPI, Pydantic, and Uvicorn remain strictly inside `api/` and `requirements-api.txt`. The `sla_flow/` package stays 100% Python standard library.
2. **Exact Monetary Arithmetic:** All financial calculations use Python's `decimal.Decimal` internally to eliminate floating-point artifacts (e.g., `$51.080000000000005`).
3. **Full v1 Backward Compatibility:** Existing `.slaf` files, `FlowDefNode.contract` property access, and all 57 v1 `pytest` tests remain intact and passing throughout Phases 7–14.
4. **Lexer Comment Precedence:** Lookahead for `//` comments strictly precedes single-character `/` (`SLASH`) tokenization so `$/month` never interferes with comments.
5. **Decoupled Graph Serialization:** Layout coordinates are computed client-side via Dagre in React Flow, while the Python backend produces pure semantic graph topology (`nodes`, `edges`, badges, bottleneck flags) without coupling to UI pixel math.