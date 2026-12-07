# ArchSim (SLA-Flow v3) — Complete Engineering Development Roadmap

## 1. Executive Overview

This roadmap defines the complete, authoritative lifecycle of **ArchSim (SLA-Flow v3)**, an Architecture-as-Code (AaC) modeling, performance simulation, FinOps cost estimation, and DevOps decision workbench.

The roadmap is structured into 22 sequential phases across three development tiers:

1. **Foundations & Core Compiler (Phases 1–6):** Hand-written lexical analyzer, LL(1) recursive-descent parser, immutable AST schema, semantic analyzer, sequential latency engine, and CLI facade. *(Complete — 57 passing tests)*
2. **Cloud FinOps & Full-Stack Studio (Phases 7–14):** Offline AWS/Azure catalog, v2 DSL grammar, dual-simulation engine (`p50`/`p95` + `Decimal` cost), graph topology serialization, FastAPI backend, React/Monaco/React Flow visual studio, and Docker Compose orchestration. *(Complete — 163 passing tests)*
3. **DevOps & System Architect Decision Workbench (Phases 15–22):** Studio UX stabilization, bi-directional visual modeling with anchored source patching, multi-cloud catalog expansion, non-linear flow mathematics (parallel critical-path, caching, async queues, traffic volume, composite availability), automated architecture linter (SPOF, sensitive ports, timeout inversions), what-if scenario comparator, and DevOps artifact exporters (ADR Markdown/Mermaid, Docker Compose, Prometheus SLO rules, Terraform/K8s starter skeletons). *(Phases 15–22)*

---

## 2. Complete Phase Dependency Graph

```text
=============================================================================
 TIER 1: CORE COMPILER & LATENCY ENGINE (COMPLETED)
=============================================================================
Phase 1 (Grammar & Core Primitives)
   │
   ▼
Phase 2 (Lexical Analysis / Lexer)
   │
   ▼
Phase 3 (Syntactic Analysis / LL(1) Parser)
   │
   ▼
Phase 4 (Semantic Analysis & Symbol Table)
   │
   ▼
Phase 5 (Execution Engine & Sequential Latency Math)
   │
   ▼
Phase 6 (CLI & Pipeline Facade)

=============================================================================
 TIER 2: CLOUD FINOPS & FULL-STACK STUDIO (COMPLETED)
=============================================================================
Phase 7 (Offline Cloud Pricing & Latency Catalog)
   │
   ▼
Phase 8 (DSL v2: Node Declarations, Dual Contracts, String Literals)
   │
   ▼
Phase 9 (Catalog-Aware Semantic Analysis & Uncataloged SaaS Bypass)
   │
   ▼
Phase 10 (Dual Engine: p50/p95 Latency + FinOps Cost & BOM)
   │
   ▼
Phase 11 (Pipeline v2, CLI v2 & Graph Topology Serializer)
   │
   ▼
Phase 12 (FastAPI Backend Service & Thread-Safe App Factory)
   │
   ▼
Phase 13 (Interactive Visual Studio: React 18, Monaco, React Flow)
   │
   ▼
Phase 14 (Containerization: Docker Compose, Nginx Reverse Proxy, E2E)

=============================================================================
 TIER 3: DEVOPS & ARCHITECT WORKBENCH (CURRENT)
=============================================================================
Phase 15 (Studio UX Stabilization, port:, Blank Workspace, Smart Compile)
   │
   ▼
Phase 16 (Bi-Directional Visual Authoring & Anchored Source Patcher)
   │
   ▼
Phase 17 (Expanded Multi-Cloud Catalog: AWS + Azure + GCP + Egress)
   │
   ▼
Phase 18 (DSL v3 Semantics: Parallel Critical Path, Caching, Async, Availability)
   │
   ▼
Phase 19 (Automated DevOps Linter: SPOF, Port Exposure, Timeout Inversions)
   │
   ▼
Phase 20 (What-If Scenario Comparator: CLI compare, /api/compare, Studio Diff)
   │
   ▼
Phase 21 (DevOps Artifact Exporters: ADR, Compose, Prometheus, IaC Skeletons)
   │
   ▼
Phase 22 (Full-Stack Verification, CI Gate Workflow, Final Documentation)
```

---

## 3. Detailed Phase Breakdown

---

### Phase 1: Grammar & Core Primitives
- **Objective:** Establish language vocabulary, immutable AST node definitions, and a unified exception hierarchy.
- **Engineering Work:**
  - Define `TokenType(Enum)` with all keywords, symbols, and literals.
  - Define `ASTNode` carrying `line` and `column` with keyword-only arguments (`kw_only=True`), and immutable child dataclasses (`ComponentDefNode`, `ConnectionDefNode`, `StepNode`, `ContractNode`, `FlowDefNode`, `ArchitectureNode`).
  - Establish `SLAFlowException` base and subclasses (`SLALexicalError`, `SLASyntaxError`, `SLASemanticError`, `SLAErrorCollection`).
- **Files:** `sla_flow/tokens.py`, `sla_flow/ast_nodes.py`, `sla_flow/exceptions.py`, `tests/test_tokens.py`, `tests/test_ast_nodes.py`, `tests/test_exceptions.py`.
- **Status:** Complete (Verified by unit tests).

---

### Phase 2: Lexical Analysis (Lexer)
- **Objective:** Convert raw source text into a stream of typed tokens with exact source coordinates and error accumulation.
- **Engineering Work:**
  - Implement stateful character-by-character scanner in $O(N)$ time.
  - Implement start-column capture before consuming lexemes.
  - Implement whitespace/comment skipping (handling CRLF endings cleanly).
  - Implement identifier/number scanning with inline unit splitting (`15ms` $\to$ `NUMBER("15")` + `IDENTIFIER("ms")`).
  - Implement `SLALexicalError` accumulation and terminal `TokenType.EOF` emission.
- **Files:** `sla_flow/lexer.py`, `tests/test_lexer.py`.
- **Status:** Complete (Verified by unit tests).

---

### Phase 3: Syntactic Analysis (Parser)
- **Objective:** Construct a validated Abstract Syntax Tree from the token stream using predictive LL(1) recursive descent.
- **Engineering Work:**
  - Implement single-pass recursive descent with fail-fast panic mode (`SLASyntaxError`).
  - Implement `_consume()` validating both `TokenType` and exact lexeme values (`latency`, `ms`).
  - Preserve source coordinates from leading declaration keywords.
  - Enforce non-empty flow steps, integer casting, and block closure.
- **Files:** `sla_flow/parser.py`, `tests/test_parser.py`.
- **Status:** Complete (Verified by unit tests).

---

### Phase 4: Semantic Analysis & Symbol Table
- **Objective:** Validate domain constraints and referential integrity over the AST before execution.
- **Engineering Work:**
  - Implement two-pass symbol table registration (`components`, `connections`, `flows`).
  - Enforce uniqueness across component, connection, and flow identifiers.
  - Enforce numeric domain constraints (`latency >= 0`, `contract max > 0`).
  - Implement cascading error suppression on flow steps when endpoints are undeclared.
  - Accumulate all semantic violations into `SLAErrorCollection`.
- **Files:** `sla_flow/semantic.py`, `tests/test_semantic.py`.
- **Status:** Complete (Verified by unit tests).

---

### Phase 5: Execution Engine & Sequential Latency Math
- **Objective:** Transition to domain simulation, sequential latency calculation, SLA check, and bottleneck attribution.
- **Engineering Work:**
  - Define frozen dataclasses `TraceItem(name, item_type, latency)` and `ExecutionResult(...)`.
  - Implement the Section 7 latency formula:
    $$\text{Total Latency} = C_{\text{initial}} + \sum_{i=1}^{n} \left(\text{Net}_i + C_{\text{target}_i}\right)$$
  - Implement $O(1)$ lookup table indexing across AST components and connections.
  - Implement bottleneck resolution via `max(trace, key=...)`.
  - Validate exact canonical benchmark (`examples/checkout.slaf` $\to$ 127ms, 7 trace items, `OrderService` 40ms bottleneck).
- **Files:** `sla_flow/engine.py`, `tests/test_engine.py`.
- **Status:** Complete (Verified by unit tests).

---

### Phase 6: CLI & Pipeline Facade
- **Objective:** Expose the complete analysis pipeline through a command-line interface with standardized exit codes.
- **Engineering Work:**
  - Implement `SLAFlowPipeline` facade (`run_source`, `run_file` with explicit UTF-8 decoding).
  - Implement `ReportFormatter` rendering aligned ASCII reports and prefixed error diagnostics.
  - Implement `build_parser()` with `analyze` subcommand, positional file, and `-f`/`--flow` filter.
  - Implement `ExitCode(IntEnum)`: `0` (PASS), `1` (SLA_VIOLATION), `2` (ERROR).
  - Add package entry point (`sla_flow/__main__.py`) and canonical fixture (`examples/checkout.slaf`).
- **Files:** `sla_flow/pipeline.py`, `sla_flow/cli.py`, `sla_flow/__main__.py`, `examples/checkout.slaf`, `tests/test_cli.py`.
- **Status:** Complete (Verified by unit, integration, and subprocess tests).

---

### Phase 7: Offline Cloud Pricing & Latency Catalog
- **Objective:** Establish a deterministic offline cloud catalog with strict load-time validation and $O(1)$ lookups.
- **Engineering Work:**
  - Author `sla_flow/data/catalog.json` with 8 AWS services, 3 Azure services, and 4 network profiles.
  - Define frozen dataclasses `ServiceProfile` and `NetworkProfile` using exact `Decimal` monetary representations.
  - Implement `CloudCatalog` with `default()`, `from_file()`, `from_dict()`, `get_service()`, `get_network()`, and `to_dict()`.
  - Mitigate float conversion precision drift via `Decimal(str(value))` and `json.loads(..., parse_float=Decimal)`.
  - Enforce boolean type guards, non-negative bounds, and `base_latency_p95 >= base_latency_p50`.
  - Add `SLACatalogError(SLAFlowException)`.
- **Files:** `sla_flow/data/catalog.json`, `sla_flow/catalog.py`, `sla_flow/exceptions.py`, `tests/test_catalog.py`.
- **Status:** Complete (Verified by unit tests).

---

### Phase 8: DSL v2 Language Extension (Tokens, AST, Lexer & Parser)
- **Objective:** Extend front-end grammar to support cloud nodes, explicit cost overrides, decimal budgets, network boundaries, and dual contracts while maintaining 100% v1 backward compatibility.
- **Engineering Work:**
  - **Tokens:** Add `NODE`, `BUDGET`, `MONTH`, `STRING`, `DOLLAR`, `SLASH`.
  - **AST:** Add `NodeDefNode` (with `storage_gb`, `latency_override`, `cost_override`), `BudgetContractNode`, and extended `ConnectionDefNode`.
  - **Backward-Compatible FlowDefNode:** Implement dual-mode `__init__` supporting both `contract=` and `sla_contract=`, plus `@property def contract`.
  - **ArchitectureNode:** Add `nodes: list[NodeDefNode] = field(default_factory=list)`.
  - **Lexer:** Implement `_scan_string()`, decimal number validation in `_scan_number()`, and strict `//` comment lookahead precedence over `/`.
  - **Parser:** Implement `_parse_node()` with attribute dispatch and duplicate detection, extended `_parse_connection()`, multi-contract `_parse_flow()`, and integer-enforcing `_parse_int()`.
- **Files:** `sla_flow/tokens.py`, `sla_flow/ast_nodes.py`, `sla_flow/lexer.py`, `sla_flow/parser.py`, `tests/test_tokens.py`, `tests/test_ast_nodes.py`, `tests/test_lexer.py`, `tests/test_parser.py`.
- **Status:** Complete (Verified by unit tests).

---

### Phase 9: Catalog-Aware Semantic Analysis
- **Objective:** Validate v2 cloud references, catalog membership, contract uniqueness, and domain constraints while preserving cascading error suppression.
- **Engineering Work:**
  - Unify `components` and `nodes` into a single `self.symbols` namespace.
  - Provide backward-compatible `@property def components` returning legacy `ComponentDefNode` instances.
  - Implement conditional catalog lookup bypass when a node defines an explicit `cost` override (enabling third-party SaaS and on-premise components).
  - Differentiate diagnostics between unknown providers and unknown services under a valid provider.
  - Validate network profile existence in `catalog.networks`.
  - Enforce numeric bounds (`storage_gb >= 0`, `latency_override >= 0`, `cost_override >= 0`, `contract max > 0`).
- **Files:** `sla_flow/semantic.py`, `tests/test_semantic.py`.
- **Status:** Complete (Verified by unit tests).

---

### Phase 10: Dual-Simulation Engine (p50/p95 Latency + FinOps Cost & BOM)
- **Objective:** Implement the FinOps cost engine and dual-percentile latency simulation in the domain layer.
- **Engineering Work:**
  - Implement `CostEngine` (`sla_flow/cost_engine.py`) with frozen `CostBreakdownItem` and `CostResult`, quantizing every cent calculation to `0.01` (`ROUND_HALF_UP`).
  - Extend `ExecutionEngine` (`sla_flow/engine.py`) with `Percentile` (`P50`, `P95`), dual-trace evaluation, and latency resolution hierarchy (`latency_override` $\to$ `catalog.get_service` $\to$ `0ms` default).
  - Extend `ExecutionResult` with v2 fields, preserving the 6 legacy fields first for backward compatibility, and implement `@property def is_compliant`.
  - Validate canonical `ecommerce-cloud.slaf` benchmarks: $51.08/month, 64ms p50 (connection bottleneck), 128ms p95 (`MainDB` bottleneck).
- **Files:** `sla_flow/cost_engine.py`, `sla_flow/engine.py`, `tests/test_cost_engine.py`, `tests/test_engine.py`.
- **Status:** Complete (Verified by unit tests).

---

### Phase 11: Pipeline v2, CLI v2 & Graph Topology Serializer
- **Objective:** Add graph topology serialization for visual consumers, upgrade the pipeline facade to return structured bundles, and enhance the CLI for dual-contract reporting.
- **Engineering Work:**
  - Implement `GraphSerializer` (`sla_flow/graph.py`) producing React Flow-compliant `nodes` and `edges` JSON with cloud icons, specs, monthly costs, latencies, active flow flags, and bottleneck indicators.
  - Introduce `AnalysisBundle` and update `SLAFlowPipeline` (`analyze_source`, `analyze_file`) while preserving legacy `run_source`/`run_file` methods.
  - Upgrade CLI (`cli.py`): add `-p`/`--percentile` (`p50`|`p95`) and `--json` flags, dual-contract terminal reporting, ASCII Bill of Materials (BOM) table, and `[CATALOG ERROR]` prefix mapping.
  - Author canonical v2 fixture (`examples/ecommerce-cloud.slaf`).
- **Files:** `sla_flow/graph.py`, `sla_flow/pipeline.py`, `sla_flow/cli.py`, `examples/ecommerce-cloud.slaf`, `tests/test_graph.py`, `tests/test_cli.py`.
- **Status:** Complete (Verified by unit, integration, and subprocess tests).

---

### Phase 12: FastAPI Backend Service
- **Objective:** Expose the complete SLA-Flow v2 pipeline over an HTTP JSON API while keeping core `sla_flow/` at zero external runtime dependencies.
- **Engineering Work:**
  - Isolate API dependencies in `requirements-api.txt` (`fastapi`, `uvicorn[standard]`, `httpx`).
  - Define strict Pydantic v2 schemas in `api/schemas.py` (`AnalyzeRequest`, `AnalyzeResponse`, `DiagnosticItem`, `ErrorResponse`, `CatalogResponse`, `HealthResponse`).
  - Implement `create_app()` factory in `api/main.py` with immutable catalog sharing and thread-safe per-request pipeline instantiation.
  - Define synchronous `POST /api/analyze` (offloaded to threadpool), `GET /api/catalog`, and `GET /api/health`.
  - Return HTTP 200 on contract violations (with `is_compliant=False`), and HTTP 422 with structured line/column diagnostics on compilation failure.
  - Configure CORS middleware for ports `:3000` and `:5173`.
- **Files:** `requirements-api.txt`, `api/__init__.py`, `api/schemas.py`, `api/main.py`, `tests/test_api.py`.
- **Status:** Complete (Verified by 14 `TestClient` integration tests).

---

### Phase 13: Interactive Visual Studio Frontend (React 18 + Monaco + React Flow)
- **Objective:** Build a responsive three-panel web studio for live DSL editing, interactive cloud topology visualization, and real-time SLA/FinOps decision analysis.
- **Engineering Work:**
  - Scaffold `frontend/` using Vite, React 18, TypeScript (strict mode), and TailwindCSS.
  - Left Panel (`DslEditor`): Monaco Editor with custom `.slaf` Monarch tokenizer syntax highlighting, template presets, and inline diagnostic markers.
  - Center Panel (`ArchitectureCanvas`): React Flow canvas with Dagre auto-layout (`LR`/`TB`), custom cloud node cards (`CloudNode`, `CloudIcons`), animated active flow edges, bottleneck pulsing halo, and a slide-out catalog drawer.
  - Right Panel (`MetricsDashboard`): Flow selector, `p50`/`p95` toggle, dual SLA and Budget progress gauges, execution trace table, and Bill of Materials breakdown table.
  - Implement typed API client (`client.ts`) with `AbortController`-backed debouncing (300ms) and last-valid-diagram preservation on syntax errors.
  - Define `nodeTypes` outside component scope to prevent React Flow canvas re-mounts.
- **Files:** `frontend/package.json`, `frontend/vite.config.ts`, `frontend/src/**/*`.
- **Status:** Complete (Verified by TypeScript typecheck and production build).

---

### Phase 14: Containerization (Docker Compose), E2E Verification & Documentation
- **Objective:** Package backend and frontend into production-grade Docker containers orchestrated via a single command, add automated full-stack HTTP tests, and author comprehensive documentation.
- **Engineering Work:**
  - Author root `.dockerignore` and dedicated `frontend/.dockerignore` to prevent build context pollution.
  - Author `Dockerfile.api` (Python 3.12-slim, non-root `appuser`, standard library `urllib` healthcheck).
  - Author multi-stage `frontend/Dockerfile.web` (Node 20 build stage $\to$ Nginx 1.27 Alpine runtime) and `frontend/nginx.conf` (serving SPA on port 3000 and reverse-proxying `/api/` $\to$ `backend:8000/api/`).
  - Author `docker-compose.yml` with healthcheck-guarded dependencies.
  - Implement full-stack ephemeral subprocess HTTP E2E tests in `tests/test_e2e_fullstack.py`.
  - Author live container smoke test script (`scripts/verify_docker.sh`).
  - Author presentation-ready `README.md`.
- **Files:** `.dockerignore`, `frontend/.dockerignore`, `Dockerfile.api`, `frontend/Dockerfile.web`, `frontend/nginx.conf`, `docker-compose.yml`, `tests/test_e2e_fullstack.py`, `scripts/verify_docker.sh`, `README.md`.
- **Status:** Complete (Verified by 163 passing backend tests and container artifact checks).

---

### Phase 15: Studio UX Stabilization, `port:` Support, Blank Workspace & Smart Compile
- **Objective:** Eliminate visual layout collisions, implement `port:` attribute support across the entire stack, introduce a true Blank Workspace, and add smart compilation and Monaco IntelliSense.
- **Engineering Work:**
  - **Backend `port:` & Catalog Expansion:** Add optional `port: <1..65535>` to `NodeDefNode` (`ast_nodes.py`), `_parse_port_attr()` (`parser.py`), semantic range validation (`semantic.py`), serialization (`graph.py`, `api/schemas.py`), and expand `catalog.json` with 4 Azure services (`vm-b2s`, `azure-api-management`, `azure-redis-basic`, `azure-functions`).
  - **Canvas Layout & Header Rail:** Auto-center diagram reliably on load (`useNodesInitialized()` + wider Dagre spacing `nodesep: 80`, `ranksep: 165` + manual `Fit` button), remove `MiniMap`, display `:port` badges on node cards, and relocate panel restore controls (`Editor`, `Metrics`) into the top navigation bar so they never overlap canvas controls.
  - **Blank Workspace & Project Persistence:** Add dedicated `Blank` button (initializing empty `.slaf` with an interactive empty-canvas launchpad), editable Project Name header input, and `Save .slaf` (browser `localStorage` + file download).
  - **Smart Compilation & Monaco IntelliSense:** Implement `Auto` mode (brace-balanced `600ms` fast / `2200ms` open-brace grace period) vs. `Manual` mode (`Ctrl+Enter`), collapsible diagnostics with plain-English fix hints, failed-contract optimization advice, and rich Monaco `.slaf` snippets and catalog-aware autocomplete (`Ctrl+Space`).
  - **Network Connection Builder:** Replace broken raw snippet insertion with a real `From -> To` node selector in the Catalog Networks tab.
- **Files:** `sla_flow/data/catalog.json`, `sla_flow/ast_nodes.py`, `sla_flow/parser.py`, `sla_flow/semantic.py`, `sla_flow/graph.py`, `api/schemas.py`, `frontend/src/utils/slafHints.ts`, `frontend/src/utils/slafLanguage.ts`, `frontend/src/utils/dagreLayout.ts`, `frontend/src/components/*`, `frontend/src/App.tsx`, `tests/test_*.py`.
- **Dependencies:** Phases 1–14.
- **Status:** In Execution (Implementation complete; awaiting formal code review).

---

### Phase 16: Bi-Directional Visual Modeling (Drag-and-Drop, Connect & Inspector)
- **Objective:** Enable complete visual architecture design synchronized deterministically back into `.slaf` source code without destroying user comments or formatting.
- **Engineering Work:**
  - **Anchored Source Patcher (`frontend/src/utils/slafPatcher.ts`):**
    - *Mandatory Constraint:* Do **not** regenerate `.slaf` from AST (which destroys comments) and do **not** build a full CST in TypeScript. Use append-only insertions for new elements and **strictly token-boundary-anchored regex replacements** (`\bnode\s+${oldName}\b`, exact identifier boundaries) for attribute updates, renaming, and cascading deletions.
  - **Canvas Drag-and-Drop:** Enable dragging service cards from the Catalog onto the React Flow canvas (`onDragStart`/`onDrop`), appending uniquely named `node` blocks and preserving user-positioned node coordinates across minor edits.
  - **Visual Port-to-Port Connection (`onConnect`):** Dragging between node handles opens a **Connection Modal** to choose a network profile or custom `ms` latency and optionally append `step A -> B` to the active flow.
  - **Node & Edge Property Inspector (`PropertyInspector.tsx`):** Click any node or edge to visually edit instance tier (catalog dropdown), `port`, `storage_gb`, `runtime`, `latency`/`cost` overrides, `network`, or delete the item.
  - **Visual Flow Builder:** Add `+ New Flow` dialog to define `contract SLA`, `contract Budget`, and ordered `step`s visually.
- **Files:** `frontend/src/utils/slafPatcher.ts`, `frontend/src/components/PropertyInspector.tsx`, `frontend/src/components/ConnectionModal.tsx`, `frontend/src/components/ArchitectureCanvas.tsx`, `frontend/src/App.tsx`.
- **Dependencies:** Phase 15.
- **Deliverable:** Fully bi-directional visual architecture designer synchronized with the code editor.

---

### Phase 17: Expanded Multi-Cloud & DevOps Catalog (`catalog.json` v3)
- **Objective:** Expand the offline catalog to cover AWS, Azure, GCP, Load Balancers, Message Brokers, CDNs, availability SLAs, and network egress pricing.
- **Engineering Work:**
  - Extend `ServiceProfile` with `availability_pct: Decimal` (validated `0 < val <= 100`) and `NetworkProfile` with `egress_cost_per_gb: Decimal` (`>= 0`) in `sla_flow/catalog.py`.
  - Expand `sla_flow/data/catalog.json` with AWS (`alb`, `cloudfront-cdn`, `ecs-fargate`, `sqs-standard`), Azure (`azure-app-gateway`, `azure-service-bus`, `azure-cdn`), GCP (`cloud-load-balancer`, `cloud-run`, `cloud-functions`, `cloud-sql-postgres`, `memorystore-redis`, `pubsub-topic`, `cloud-storage`), and networks (`cdn-edge`, `queue-async-handoff`, egress costs on `public-to-vpc`, `cross-region`, `aws-backbone`, `vpc-internal`).
  - Add GCP, Load Balancer, Queue, and CDN SVG icons (`CloudIcons.tsx`) and `GCP` filter tab in the Catalog drawer.
- **Files:** `sla_flow/data/catalog.json`, `sla_flow/catalog.py`, `api/schemas.py`, `frontend/src/components/CloudIcons.tsx`, `frontend/src/components/ArchitectureCanvas.tsx`, `tests/test_catalog.py`.
- **Dependencies:** Phase 15.
- **Deliverable:** Multi-cloud catalog covering compute, database, storage, networking, serverless, and queueing across 3 major providers.

---

### Phase 18: DSL v3 Execution Semantics, Traffic FinOps & Composite Availability
- **Objective:** Implement parallel fan-out, cache-aside hit ratios, async queue decoupling, replica scaling, traffic-volume costing, and composite availability contracts.
- **Engineering Work:**
  - **Compiler Front-End:** Support `replicas`, `cache_hit` (`0..1`), `availability` (`%`), `traffic` (`M/month`), `AvailabilityContractNode`, `ParallelBlockNode`, `async step`, `cached step A -> B -> C`, and step options (`timeout`, `retries`, `payload` KB) while preserving 100% v1/v2 backward compatibility.
  - **Execution Engine (`engine.py`):**
    - Evaluate `parallel { ... }` via $\max(\text{Branch}_1, \dots, \text{Branch}_k)$. *Critical-Path Invariant:* Bottleneck attribution inspects *only* the critical path (the branch dictating $\max$); slower elements on shorter sibling branches must not be flagged.
    - Evaluate `cached step` expected effective latency (`L_hit + (1 - h) * L_origin`) alongside cold-miss worst-case (`h = 0`).
    - Exclude downstream `async step` worker hops from synchronous SLA while tracking `async_lag_ms`.
    - Compute redundant node availability $A_n = 1 - (1 - a_n)^r$ for `replicas: r`, and multiply $A_{\text{flow}} = \prod A_n$ across all required synchronous dependencies, reporting monthly downtime minutes.
  - **Cost Engine (`cost_engine.py`):** Compute `replicas * base_cost`, `(monthly_requests / 1M) * cost_per_million_requests`, and `egress_cost` (`payload_kb * traffic * egress_cost_per_gb`) in exact `Decimal`.
  - **API & Studio:** Surface Availability gauge + error budget, Async lag, Cold-Miss worst-case latency, and Network Egress BOM rows.
- **Files:** `sla_flow/tokens.py`, `sla_flow/ast_nodes.py`, `sla_flow/lexer.py`, `sla_flow/parser.py`, `sla_flow/semantic.py`, `sla_flow/cost_engine.py`, `sla_flow/engine.py`, `sla_flow/graph.py`, `api/*`, `frontend/src/**`, `tests/*`.
- **Dependencies:** Phase 17.
- **Deliverable:** Non-linear execution engine modeling real-world distributed topologies and failure modes.

---

### Phase 19: Automated DevOps Architecture Linter (`sla_flow/linter.py`)
- **Objective:** Deliver static architectural auditing ("ESLint / TFLint for Architecture Whiteboards") across reliability, security boundaries, timeouts, and cost waste.
- **Engineering Work:**
  - Implement `LintSeverity(Enum)` (`INFO`, `WARNING`, `CRITICAL`), frozen `LintFinding` dataclass, and `ArchitectureLinter` executing rules `ARCH-001` through `ARCH-006`:
    - `ARCH-001`: Orphaned paid resources (`cost > $0` with zero edges/steps).
    - `ARCH-002`: Single Point of Failure (`replicas == 1` on critical-path DB/cache/LB/compute).
    - `ARCH-003`: Sensitive port exposure (`5432`, `3306`, `6379`, `27017`, `1433`, `80` over `public-to-vpc` or `cross-region`).
    - `ARCH-004`: Timeout inversion / retry storm (`upstream timeout < downstream worst-case (1 + retries) * latency` or `downstream timeout`).
    - `ARCH-005`: Multi-hop synchronous `cross-region` calls.
    - `ARCH-006`: High-traffic (`>= 10M/month`) uncached DB access.
  - Integrate findings into `AnalysisBundle`, CLI (`--strict` flag failing exit code on `CRITICAL` findings), `/api/analyze`, canvas warning badges, and Dashboard Audits list.
- **Files:** `sla_flow/linter.py`, `sla_flow/pipeline.py`, `sla_flow/cli.py`, `api/schemas.py`, `api/main.py`, `frontend/src/components/MetricsDashboard.tsx`, `tests/test_linter.py`.
- **Dependencies:** Phase 18.
- **Deliverable:** Automated static architecture linter detecting operational, security, and cost risks.

---

### Phase 20: What-If Scenario Comparison Engine
- **Objective:** Enable quantitative side-by-side comparison of competing architecture proposals across CLI, HTTP API, and the Visual Studio.
- **Engineering Work:**
  - Implement `ArchitectureComparator` (`sla_flow/comparator.py`) computing `p50`/`p95` latency deltas, monthly cost deltas, availability/error-budget deltas, bottleneck shifts, contract verdict changes, and per-node BOM diffs (`ADDED`, `REMOVED`, `MODIFIED`).
  - Add `sla-flow compare <baseline.slaf> <candidate.slaf> [--flow <name>] [--percentile p50|p95] [--json]` CLI subcommand.
  - Add `POST /api/compare` endpoint (`CompareRequest` / `CompareResponse`).
  - Add **"Pin as Baseline"** + **Compare Tab** (`ComparePanel.tsx`) in the studio displaying live `+/-` delta badges during edits.
- **Files:** `sla_flow/comparator.py`, `sla_flow/cli.py`, `api/main.py`, `api/schemas.py`, `frontend/src/components/ComparePanel.tsx`, `tests/test_comparator.py`.
- **Dependencies:** Phase 19.
- **Deliverable:** Quantitative scenario comparison engine and visual diff studio.

---

### Phase 21: DevOps Artifact Exporters & CI/CD PR Gate
- **Objective:** Compile validated `.slaf` models into practical DevOps documentation, observability rules, and starter infrastructure scaffolding.
- **Engineering Work:**
  - Implement `ArchitectureExporter` (`sla_flow/exporters.py`, pure Python stdlib) supporting 5 formats:
    1. `adr` — Markdown Architecture Decision Record with embedded `mermaid` `flowchart LR`, metrics scorecard, BOM, and linter findings.
    2. `compose` — Starter `docker-compose.yml` for `docker-*` nodes (`ports`, `replicas`, `depends_on`).
    3. `prometheus` — `PrometheusRule` latency (`80%` warning / `100%` critical of `contract SLA max`) and availability error-budget alerts.
    4. `terraform` — **Starter Skeleton / Scaffolding** `main.tf` resource stubs (`aws_*`, `azurerm_*`, `google_*`) carrying a mandatory top-of-file disclaimer banner noting omitted VPC/IAM/state/secrets configuration.
    5. `k8s` — **Starter Skeleton / Scaffolding** `Deployment` + `Service` YAML stubs carrying a mandatory top-of-file disclaimer banner.
  - Add `sla-flow export <file.slaf> --format adr|compose|terraform|k8s|prometheus [-o <path>]` CLI command.
  - Add `POST /api/export` endpoint + **Export Modal** (`ExportModal.tsx`) in `frontend/`.
  - Add reference `.github/workflows/archsim-check.yml` demonstrating PR architecture gating + automated ADR diff output.
- **Files:** `sla_flow/exporters.py`, `sla_flow/cli.py`, `api/main.py`, `api/schemas.py`, `frontend/src/components/ExportModal.tsx`, `.github/workflows/archsim-check.yml`, `tests/test_exporters.py`.
- **Dependencies:** Phase 20.
- **Deliverable:** Five deterministic export pipelines translating architecture models into real engineering deliverables.

---

### Phase 22: Full-Stack Verification, Docker Smoke Checks & Final Documentation
- **Objective:** Finalize v3 end-to-end verification, containerized deployment, and authoritative documentation.
- **Engineering Work:**
  - Expand `tests/test_e2e_fullstack.py` to test v3 endpoints (`/api/compare`, `/api/export`, v3 simulation + linter diagnostics) over live ephemeral Uvicorn TCP processes.
  - Verify `docker compose up --build` and `./scripts/verify_docker.sh` end-to-end.
  - Update `README.md`, `docs/architecture.md`, and `docs/implementation_details.md` with complete v3 grammar, math formulas, linter rules, CLI commands, and API documentation.
- **Files:** `tests/test_e2e_fullstack.py`, `scripts/verify_docker.sh`, `README.md`, `docs/architecture.md`, `docs/implementation_details.md`.
- **Dependencies:** Phase 21.
- **Deliverable:** Fully verified production-grade release of ArchSim v3 with 100% test pass rate.

---

## 4. Phase Verification Matrix

| Phase | Core Deliverable | Automated Test Suite | Success Condition |
| :---: | :--- | :--- | :--- |
| **1** | Token, AST & Exception primitives | `tests/test_tokens.py`, `test_ast_nodes.py`, `test_exceptions.py` | 11 tests pass; immutability verified |
| **2** | Scanner with error accumulation | `tests/test_lexer.py` | 8 tests pass; coordinate tracking exact |
| **3** | LL(1) Recursive Descent Parser | `tests/test_parser.py` | 7 tests pass; fail-fast panic mode verified |
| **4** | Two-pass Semantic Analyzer | `tests/test_semantic.py` | 6 tests pass; cascading suppression verified |
| **5** | Sequential Latency Math Engine | `tests/test_engine.py` | 12 tests pass; canonical 127ms verified |
| **6** | CLI & Orchestrator Facade | `tests/test_cli.py` | 13 tests pass; exit codes 0/1/2 verified |
| **7** | Offline Cloud Catalog | `tests/test_catalog.py` | 34 tests pass; exact Decimal $51.08 verified |
| **8** | DSL v2 Front-End Extensions | `tests/test_tokens.py`, `test_ast_nodes.py`, `test_lexer.py`, `test_parser.py` | All v1 tests pass + v2 grammar verified |
| **9** | Catalog-Aware Semantic Analysis | `tests/test_semantic.py` | 16 tests pass; SaaS cost bypass verified |
| **10** | Dual-Engine (Latency + Cost) | `tests/test_cost_engine.py`, `tests/test_engine.py` | 25 tests pass; p50/p95 + BOM verified |
| **11** | Topology Serializer & CLI v2 | `tests/test_graph.py`, `tests/test_cli.py` | 19 tests pass; React Flow graph verified |
| **12** | FastAPI Backend Service | `tests/test_api.py` | 14 tests pass; 200/422 contracts verified |
| **13** | Visual Studio Frontend | `tsc --noEmit`, `npm run build` | Zero TypeScript errors; production build clean |
| **14** | Containerization & E2E | `tests/test_e2e_fullstack.py`, `verify_docker.sh` | 163 backend tests pass; Compose stack healthy |
| **15** | Studio UX & `port:` Support | `pytest`, `npm run build` | All tests pass; diagram centers on start; zero overlap |
| **16** | Bi-Directional Visual Modeling | `npm test` (patcher suite), live studio | Canvas-to-DSL edits preserve comments cleanly |
| **17** | Multi-Cloud Catalog v3 | `tests/test_catalog.py` | GCP, LBs, queues, availability, egress validated |
| **18** | DSL v3 Execution Semantics | `tests/test_engine.py`, `tests/test_cost_engine.py` | Parallel max, cache hit/miss, async lag verified |
| **19** | DevOps Static Linter | `tests/test_linter.py` | Rules ARCH-001–006 fire with exact coordinates |
| **20** | What-If Scenario Comparator | `tests/test_comparator.py`, `tests/test_api.py` | Numerical deltas, BOM diffs, CI exit codes verified |
| **21** | DevOps Artifact Exporters | `tests/test_exporters.py` | ADR, Compose, Prometheus, IaC skeletons verified |
| **22** | Full-Stack v3 Release Gate | Full `pytest` suite, `verify_docker.sh` | 100% pass rate; production-ready release |