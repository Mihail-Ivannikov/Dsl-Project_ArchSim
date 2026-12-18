# ArchSim (SLA-Flow v3) — System Architecture

## 1. System Overview

**ArchSim (SLA-Flow v3)** is a static Architecture-as-Code (AaC) modeling, performance simulation, reliability auditing, FinOps cost estimation, and DevOps artifact generation platform driven by the `.slaf` Domain-Specific Language.

### Core Architectural Principles

- **Logical Modeling Scope:** ArchSim evaluates deterministic mathematical models from an offline cloud catalog (`sla_flow/data/catalog.json`) and explicit user overrides. It does not deploy cloud resources or capture live production telemetry.
- **Hand-Written Compiler Front-End:** Both the character-by-character lexical scanner and the LL(1) recursive-descent parser are implemented from scratch in Python without external parser generators.
- **Zero External Runtime Dependencies in Core (`sla_flow/`):** The entire compiler, catalog, simulation engines, linter, comparator, exporters, graph serializer, and CLI use exclusively the Python 3.12+ standard library. FastAPI/Pydantic/Uvicorn are isolated inside `api/` (`requirements-api.txt`).
- **Immutability & Re-Entrancy:** All tokens, AST nodes, catalog profiles, trace items, execution results, lint findings, comparison reports, and export artifacts are frozen dataclasses (`frozen=True`). All stateful processors reset internal structures on every invocation; API endpoints instantiate fresh per-request pipelines sharing a read-only `CloudCatalog`.

---

## 2. End-to-End Processing Pipeline

```text
Source File (.slaf)
       │
       ▼
[1] Lexer (sla_flow/lexer.py)                 ──► list[Token]
       │
       ▼
[2] Parser (sla_flow/parser.py)               ──► ArchitectureNode (Immutable AST)
       │
       ▼
[3] SemanticAnalyzer (sla_flow/semantic.py)   ──► Validated AST (Catalog + Domain Checks)
       │
       ├──► [4a] CostEngine (cost_engine.py)  ──► CostResult (Replicas + Req + SI Egress BOM)
       ├──► [4b] ExecutionEngine (engine.py)  ──► list[ExecutionResult] (p50/p95, Cold-Miss, Async, Availability)
       └──► [4c] ArchitectureLinter (linter.py) ─► list[LintFinding] (ARCH-001..006)
       │
       ▼
   AnalysisBundle (sla_flow/pipeline.py)
       │
       ├──► GraphSerializer (graph.py)        ──► React Flow JSON (nodes, edges, badges)
       ├──► ArchitectureComparator (comparator.py) ─► ComparisonReport (Baseline vs. Candidate)
       ├──► ArchitectureExporter (exporters.py)    ─► ADR / Compose / Prometheus / Terraform / K8s
       └──► CLI (cli.py) & FastAPI (api/main.py)   ─► Terminal Reports / HTTP JSON / React Studio
```

---

## 3. Layered Dependency Boundaries

| Layer | Modules | Responsibilities | Dependencies |
| :--- | :--- | :--- | :--- |
| **Core Primitives** | `tokens.py`, `exceptions.py`, `ast_nodes.py` | Vocabulary, exception hierarchy, immutable AST | Python stdlib only |
| **Catalog** | `catalog.py`, `data/catalog.json` | 29 AWS/Azure/GCP services, 6 networks, exact `Decimal` validation | Core Primitives |
| **Front-End** | `lexer.py`, `parser.py`, `semantic.py` | Character scanning, LL(1) parsing, two-pass semantic & catalog validation | Core Primitives, Catalog |
| **Domain Engines** | `cost_engine.py`, `engine.py`, `linter.py` | FinOps BOM, non-linear latency/availability simulation, static auditing | Core Primitives, Catalog |
| **Orchestration & Services** | `pipeline.py`, `graph.py`, `comparator.py`, `exporters.py` | Pipeline facade, React Flow serialization, diffing, 5 DevOps exporters | Front-End, Domain Engines |
| **CLI Interface** | `cli.py`, `__main__.py` | `analyze`, `compare`, `export` commands, ASCII/JSON formatting, exit codes | Orchestration & Services |
| **HTTP Adapter** | `api/schemas.py`, `api/main.py` | Thread-safe FastAPI JSON endpoints, CORS, Pydantic v2 validation | `sla_flow`, FastAPI |
| **Visual Studio** | `frontend/src/**` | Monaco Editor, React Flow + Dagre canvas, bi-directional source patcher, dashboards | HTTP Adapter (`/api/*`) |

---

## 4. Complete DSL Grammar Specification

```ebnf
Architecture   ::= ( ComponentDecl | NodeDecl | ConnectionDecl | FlowDecl )* EOF

ComponentDecl  ::= "component" IDENTIFIER "{" "latency" ":" NUMBER "ms" "}"

NodeDecl       ::= "node" IDENTIFIER "{" NodeAttr+ "}"
NodeAttr       ::= ( "provider"     ":" STRING )
                 | ( "service"      ":" STRING )
                 | ( "runtime"      ":" STRING )
                 | ( "port"         ":" NUMBER )
                 | ( "storage"      ":" NUMBER "GB" )
                 | ( "latency"      ":" NUMBER "ms" )
                 | ( "cost"         ":" NUMBER "$" "/" "month" )
                 | ( "replicas"     ":" NUMBER )
                 | ( "availability" ":" NUMBER "%" )
                 | ( "cache_hit"    ":" NUMBER )

ConnectionDecl ::= "connection" IDENTIFIER "->" IDENTIFIER "{" ConnAttr "}"
ConnAttr       ::= ( "latency" ":" NUMBER "ms" )
                 | ( "network" ":" STRING )

FlowDecl       ::= "flow" IDENTIFIER "{" FlowHeader+ FlowItem+ "}"
FlowHeader     ::= ContractDecl | ( "traffic" ":" NUMBER "M" "/" "month" )
ContractDecl   ::= ( "contract" "SLA" "max" NUMBER "ms" )
                 | ( "contract" "Budget" "max" NUMBER "$" "/" "month" )
                 | ( "contract" "Availability" "min" NUMBER "%" )

FlowItem       ::= SyncStep | AsyncStep | CachedStep | ParallelBlock
SyncStep       ::= "step" IDENTIFIER "->" IDENTIFIER StepOpts?
AsyncStep      ::= "async" "step" IDENTIFIER "->" IDENTIFIER StepOpts?
CachedStep     ::= "cached" "step" IDENTIFIER "->" IDENTIFIER "->" IDENTIFIER StepOpts?
ParallelBlock  ::= "parallel" "{" ( ( "branch" "{" SimpleStep+ "}" ) | SimpleStep )+ "}"
SimpleStep     ::= SyncStep | AsyncStep | CachedStep

StepOpts       ::= "{" StepOpt+ "}"
StepOpt        ::= ( "timeout"   ":" NUMBER "ms" )
                 | ( "retries"   ":" NUMBER )
                 | ( "payload"   ":" NUMBER "KB" )
                 | ( "cache_hit" ":" NUMBER )
```

### Key Grammar & Semantic Rules

- **Keywords (case-sensitive):** `component`, `node`, `connection`, `flow`, `contract`, `step`, `parallel`, `branch`, `async`, `cached`, `SLA`, `Budget`, `Availability`, `max`, `min`, `month`.
- **Contextual Attributes & Units:** Attribute names (`provider`, `service`, `runtime`, `port`, `storage`, `latency`, `cost`, `network`, `replicas`, `availability`, `cache_hit`, `traffic`, `timeout`, `retries`, `payload`) and units (`ms`, `GB`, `KB`, `M`) are validated contextually via `TokenType.IDENTIFIER` to avoid reserving common node names.
- **Comment Precedence:** `//` single-line comments are checked with strict 1-character lookahead priority before emitting single-character `/` (`SLASH`) tokens.
- **Custom SaaS / On-Premise Bypass:** A `node` must declare either (`provider` AND `service`) OR an explicit `cost: X$/month` (or both). Nodes declaring explicit `cost` bypass catalog lookup, permitting uncataloged SaaS or bare-metal components.

---

## 5. Mathematical Performance, Reliability & FinOps Models

### 5.1 Sequential & Non-Linear Latency Model

Every flow evaluates both median (`p50`) and tail (`p95`) percentiles from a single entry point $C_{\text{initial}}$:

1. **Sequential Synchronous Step (`step A -> B`):**
   $$\Delta L = \text{Net}(A \to B) + C_B$$
2. **Parallel Fan-Out (`parallel { branch_1 ... branch_k }`):**
   $$\Delta L_{\text{parallel}} = \max_{b \in \{1..k\}} L(b)$$
   **Critical-Path Bottleneck Invariant:** Only trace items belonging to the winning critical branch populate the flow's critical-path `trace` used for `bottleneck = max(trace)`. Slower components on shorter sibling branches are never falsely flagged as the bottleneck, while all concurrent branches remain marked active for canvas animation.
3. **Cache-Aside / Read-Through (`cached step A -> B -> C` with hit ratio $h \in [0, 1]$):**
   $$L_{\text{hit}} = \text{Net}(A \to B) + C_B, \quad L_{\text{origin}} = \text{Net}_{\text{origin}} + C_C$$
   $$L_{\text{eff}} = L_{\text{hit}} + \text{round}\big((1 - h) \times L_{\text{origin}}\big), \quad L_{\text{cold}} = L_{\text{hit}} + L_{\text{origin}}$$
   **Trace-Sum Parity Invariant:** Weighted origin trace entries satisfy $\text{net\_weighted} + \text{origin\_weighted} = \Delta_{\text{miss}}$, guaranteeing $\sum_{t \in \text{trace}} t.\text{latency} = \text{total\_latency}$ with zero rounding drift.
4. **Asynchronous Handoff (`async step A -> B`):**
   Adds $0\text{ms}$ to synchronous `total_latency`, accumulates $\text{Net}(A \to B) + C_B$ into `async_lag_ms`, and excludes async-only worker targets from synchronous composite availability.

### 5.2 Composite Availability & Downtime Error Budget

For each distinct synchronous dependency $n \in \text{SyncNodes}$ with single-instance availability fraction $a_n = \text{pct}_n / 100$ and replica count $r_n \ge 1$:

$$A_n = 1 - (1 - a_n)^{r_n}, \qquad A_{\text{flow}} = \prod_{n \in \text{SyncNodes}} A_n$$

$$\text{Downtime (min/month)} = (1 - A_{\text{flow}}) \times 43{,}200$$

*(30-day standard month = $43{,}200$ minutes; availability contract passes iff $100 \cdot A_{\text{flow}} \ge \text{min\_availability\_pct}$.)*

### 5.3 FinOps Cloud Cost Model (`Decimal`, `ROUND_HALF_UP` to `$0.01`)

For every node $n$ with `replicas` $r_n$:
- **Provisioned Base + Storage:** $r_n \times \text{CostOverride}_n$ (if overridden) or $r_n \times (\text{BaseCost}_n + \text{StorageGB}_n \times \text{CostPerGB}_n)$.
- **Traffic Request Fees:** $\sum_{\text{flows}} \text{TrafficMillions} \times \text{Scale} \times \text{CostPerMillionRequests}_n$ (where $\text{Scale} = 1 - h$ for cached origin nodes, else $1$).
- **SI Network Egress Fees ($1\text{ GB} = 1{,}000{,}000\text{ KB}$):**
  $$\text{Transfer GB} = \text{PayloadKB} \times \text{TrafficMillions} \times \text{Scale}, \qquad \text{Egress USD} = \text{Transfer GB} \times \text{EgressCostPerGB}$$

### 5.4 Canonical Verification Benchmarks

| Reference Script | Latency (`p50` / `p95` / Cold-Miss) | Availability (Downtime/mo) | Monthly Cost | Critical Findings |
| :--- | :---: | :---: | :---: | :---: |
| `examples/checkout.slaf` (v1) | `127ms` / `127ms` / `127ms` | `99.6006%` (`172.54m`) | `$0.00` | `0` |
| `examples/ecommerce-cloud.slaf` (v2) | `64ms` / `128ms` / `128ms` | `98.8535%` (`495.28m`) | `$51.08` | `3` (`ARCH-002`) |
| `examples/multicloud-v3.slaf` (v3) | `57ms` / `94ms` / `137ms` (`+124ms` async) | `99.8474%` (`65.93m`) | `$107.28` (`$16.00` req, `$14.52` egress) | `0` |

---

## 6. Static Architecture Linter (`ARCH-001`–`ARCH-006`)

| Rule ID | Severity | Condition | False-Positive Guard |
| :--- | :---: | :--- | :--- |
| `ARCH-001` | `WARNING` | Paid node (`total_cost > $0`) with zero connections and zero flow steps | Ignores `$0.00` free-tier nodes |
| `ARCH-002` | `CRITICAL` | Synchronous node with `replicas == 1` in `compute`, `database`, `cache`, `load_balancer`, or custom uncataloged tier | Excludes legacy `component`, async workers, and managed `gateway`/`serverless`/`storage`/`cdn`/`queue` services |
| `ARCH-003` | `CRITICAL` | Sensitive port (`5432`, `3306`, `1433`, `6379`, `27017`, `80`) targeted over `public-to-vpc` or `cross-region` | Private `vpc-internal` and `aws-backbone` links pass cleanly |
| `ARCH-004` | `WARNING` | Step `timeout_ms < (1 + retries) * p95` OR nested upstream `timeout_ms <=` downstream `timeout_ms` | Pairwise inversion strictly requires `upstream.target == downstream.source` (no false positives on hub-and-spoke siblings) |
| `ARCH-005` | `WARNING` | $\ge 2$ synchronous `cross-region` hops in a flow | Inspects inside `parallel` branches; excludes `async step` |
| `ARCH-006` | `WARNING` | High-traffic flow (`>= 10M/month`) querying a database via direct `StepNode` | Inspects inside `parallel` branches; remediated by `cached step` |

---

## 7. What-If Comparator & DevOps Exporters

- **Comparator (`ArchitectureComparator`):** Computes $\Delta = \text{Candidate} - \text{Baseline}$ across total monthly cost, itemized node BOM (`ADDED`, `REMOVED`, `MODIFIED`, `UNCHANGED`), flow latencies (`p50`/`p95`/cold-miss), availability/downtime, bottleneck shifts, compliance shifts, and audit finding counts.
- **Exporters (`ArchitectureExporter`):** Pure stdlib dispatch across 5 formats:
  - `adr`: Markdown ADR with Mermaid `flowchart LR`, scorecard, BOM, and findings.
  - `compose`: Starter Docker Compose v2 with smart images, ports, replicas, and self-loop-filtered `depends_on`.
  - `prometheus`: Prometheus SLO alerting rules using exact `Decimal` second/ratio formatting (`80%` warning / `100%` critical SLA + availability error budget).
  - `terraform`: Starter `main.tf` scaffolding across all 29 AWS/Azure/GCP services with dynamic provider blocks and mandatory top-of-file disclaimer banner.
  - `k8s`: Starter `Deployment` + `Service` YAML with RFC-1123 DNS sanitization and mandatory disclaimer banner.

---

## 8. Error Handling Hierarchy & Exit Codes

```text
Exception
└── SLAFlowException
    ├── SLAFlowError (message, line, column)
    │   ├── SLALexicalError      # Accumulated in Lexer
    │   ├── SLASyntaxError       # Fail-fast in Parser
    │   └── SLASemanticError     # Accumulated in SemanticAnalyzer
    ├── SLAExecutionError        # Runtime lookup / empty-flow guards
    ├── SLACatalogError          # Catalog JSON & schema validation errors
    └── SLAErrorCollection       # Multi-error accumulation wrapper
```

- **CLI Streams:** Reports and exported artifacts route to `stdout`; prefixed diagnostics (`[LEXICAL ERROR]`, `[SYNTAX ERROR]`, `[SEMANTIC ERROR]`, `[EXECUTION ERROR]`, `[CATALOG ERROR]`, `[FILE ERROR]`) route to `stderr`.
- **Exit Codes (`ExitCode`):** `0` (`PASS`), `1` (`SLA_VIOLATION` / contract failure or regression), `2` (`ERROR` / compilation failure, I/O error, or `--strict` `CRITICAL` finding).

---

## 9. Containerized Full-Stack Deployment

- **`backend` (`Dockerfile.api`):** `python:3.12-slim`, non-root `appuser`, Uvicorn serving `api.main:app` on port `8000`, stdlib `urllib` healthcheck on `/api/health`.
- **`frontend` (`frontend/Dockerfile.web` + `frontend/nginx.conf`):** Multi-stage `node:20-alpine` (`tsc -b && vite build`) $\to$ `nginx:1.27-alpine` serving the SPA on port `3000` and reverse-proxying `/api/` $\to$ `http://backend:8000/api/`.
- **`docker-compose.yml`:** Starts `frontend` only after `backend` reports `service_healthy`.