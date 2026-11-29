# ArchSim (SLA-Flow v2) — Architecture-as-Code Simulator Concept

## 1. Executive Overview

**ArchSim (SLA-Flow v2)** extends the SLA-Flow v1 static latency analyzer into a complete **Architecture-as-Code (AaC) Decision Studio** combining three integrated pillars:

1. **Performance Simulation Engine:** Evaluates sequential request flows using realistic cloud service latency profiles (`p50` median and `p95` tail latencies), network boundary overhead, SLA compliance checks, and bottleneck identification.
2. **FinOps Cost Estimation Engine:** Computes deterministic monthly cloud infrastructure costs (`$/month`) from an offline AWS/Azure service catalog or explicit custom cost overrides, generates a per-service Bill of Materials (BOM), and validates architectures against declared financial budget contracts.
3. **Interactive Visual Studio:** Provides a containerized web interface (React, Monaco Editor, React Flow) that compiles `.slaf` scripts in real time into auto-laid-out cloud architecture diagrams with official service icons, animated traffic paths, bottleneck highlighting, and live SLA/Budget dashboards.

---

## 2. Evolution from SLA-Flow v1 to v2

ArchSim preserves and extends the entire SLA-Flow v1 compiler pipeline (`Lexer → Parser → AST → SemanticAnalyzer → ExecutionEngine → SLAFlowPipeline → CLI`) rather than replacing it. All v1 syntax (`component` with explicit `latency`) remains supported for backward compatibility, while v2 introduces cloud-backed and custom SaaS/on-premise declarations (`node`, `provider`, `service`, `storage`, `runtime`, `cost`, `network`, and `Budget` contracts).

| Dimension | SLA-Flow v1 (Baseline) | ArchSim / SLA-Flow v2 |
| :--- | :--- | :--- |
| **Input Parameters** | Manual latency integers (`15ms`) | Real cloud service profiles (`ec2-t3.small`, `rds-postgres-db.t3.micro`) + explicit `latency` / `cost` overrides for on-prem or third-party SaaS |
| **Network Modeling** | Manual link latency (`10ms`) | Named network boundaries (`vpc-internal`, `public-to-vpc`, `cross-region`, `aws-backbone`) or explicit `latency` |
| **Contracts** | Latency SLA (`max 150ms`) | Dual contracts: Latency SLA (`max 150ms`) + Financial Budget (`max 80$/month`) |
| **Performance Model** | Single static latency sum | `p50` and `p95` sequential latency traces + bottleneck attribution |
| **Financial Model** | None | Monthly compute, storage, and custom service cost estimation (`$/month`) and Bill of Materials (BOM) |
| **Interface** | CLI ASCII terminal report | CLI + REST API (FastAPI) + Interactive Web Studio (React Flow + Monaco Editor) |
| **Deployment** | Local Python CLI | Single-command full-stack container orchestration (`docker compose up`) |

---

## 3. Expanded DSL Specification (SLA-Flow v2)

### 3.1 Example Script (`examples/ecommerce-cloud.slaf`)

```text
// 1. Cloud Infrastructure & Compute Nodes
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

// 2. Network Boundaries & Topology
connection APIGateway -> BackendService   { network: "public-to-vpc" }
connection BackendService -> Cache        { network: "vpc-internal" }
connection BackendService -> MainDB       { network: "vpc-internal" }
connection BackendService -> MediaStorage { network: "aws-backbone" }

// 3. Execution Flow with Dual Contracts (Latency + Budget)
flow CheckoutProcess {
    contract SLA max 150ms
    contract Budget max 80$/month

    step APIGateway -> BackendService
    step BackendService -> Cache
    step BackendService -> MainDB
}
```

Custom third-party SaaS or on-premise nodes can also be declared using explicit `cost` overrides without requiring a catalog entry:

```text
node StripeAPI {
    provider: "saas"
    service:  "stripe-payments"
    latency:  45ms
    cost:     25$/month
}
```

### 3.2 New Lexical Elements

To support v2 declarations while retaining an LL(1) hand-written lexer and recursive-descent parser:

- **New Keywords:** `node`, `Budget`, `month` (in addition to v1 `component`, `connection`, `flow`, `contract`, `step`, `SLA`, `max`).
- **New Symbols:** `$` (`DOLLAR`), `/` (`SLASH`). Single-line comments (`//`) retain strict lookahead precedence over single-character `/` (`SLASH`).
- **New Literal Types:**
  - **Double-quoted strings (`STRING`):** e.g., `"aws"`, `"ec2-t3.small"`, `"vpc-internal"`. Unterminated strings produce a coordinate-tracked `SLALexicalError`.
  - **Decimal numbers (`NUMBER`):** Extended to support optional decimal fractions (e.g., `80`, `80.50`) for financial values while rejecting malformed multi-dot literals (e.g., `12.3.4`).
- **Units:** `ms` (milliseconds) and `GB` (gigabytes), parsed as exact `IDENTIFIER` lexemes immediately following `NUMBER`.

### 3.3 Extended EBNF Grammar

```ebnf
Architecture   ::= ( ComponentDecl | NodeDecl | ConnectionDecl | FlowDecl )* EOF

ComponentDecl  ::= "component" IDENTIFIER "{" "latency" ":" NUMBER "ms" "}"

NodeDecl       ::= "node" IDENTIFIER "{" NodeAttr+ "}"
NodeAttr       ::= ( "provider" ":" STRING )
                 | ( "service"  ":" STRING )
                 | ( "runtime"  ":" STRING )
                 | ( "storage"  ":" NUMBER "GB" )
                 | ( "latency"  ":" NUMBER "ms" )
                 | ( "cost"     ":" NUMBER "$" "/" "month" )

ConnectionDecl ::= "connection" IDENTIFIER "->" IDENTIFIER "{" ConnAttr "}"
ConnAttr       ::= ( "latency" ":" NUMBER "ms" )
                 | ( "network" ":" STRING )

FlowDecl       ::= "flow" IDENTIFIER "{" ContractDecl+ StepDecl+ "}"

ContractDecl   ::= ( "contract" "SLA" "max" NUMBER "ms" )
                 | ( "contract" "Budget" "max" NUMBER "$" "/" "month" )

StepDecl       ::= "step" IDENTIFIER "->" IDENTIFIER
```

**Node Declaration Rules:**
- A `node` must declare either (`provider` AND `service`) OR an explicit `cost` (or both).
- Optional attributes include `runtime` (descriptive metadata), `storage` (GB), `latency` (explicit millisecond override), and `cost` (explicit monthly cost override in `$/month`).
- A v1 `component` declaration remains fully supported and behaves as a custom local node with fixed latency and `$0.00/month` cost.

**Budget Contract Scope Rule:**
- A `Budget` contract inside a flow evaluates the **Total Provisioned Monthly Cost of the architecture containing that flow**. If multiple flows exist, each flow asserts that the infrastructure running the system does not exceed its defined budget limit.

---

## 4. Offline Cloud Pricing & Latency Catalog (`catalog.json`)

To guarantee deterministic calculations, millisecond-level analysis speed, and 100% offline testability without cloud API keys or rate limits, all provider metadata is stored in a versioned JSON catalog (`sla_flow/data/catalog.json`).

### 4.1 Catalog Schema

```json
{
  "providers": {
    "aws": {
      "api-gateway-http": {
        "category": "gateway",
        "icon": "aws-api-gateway",
        "monthly_base_cost": 0.0,
        "storage_cost_per_gb": 0.0,
        "cost_per_million_requests": 1.00,
        "base_latency_p50": 15,
        "base_latency_p95": 30,
        "specs": "Managed HTTP API"
      },
      "ec2-t3.small": {
        "category": "compute",
        "icon": "aws-ec2",
        "monthly_base_cost": 15.18,
        "storage_cost_per_gb": 0.08,
        "base_latency_p50": 8,
        "base_latency_p95": 20,
        "specs": "2 vCPU, 2GB RAM"
      },
      "elasticache-redis-cache.t3.micro": {
        "category": "cache",
        "icon": "aws-elasticache",
        "monthly_base_cost": 12.41,
        "storage_cost_per_gb": 0.0,
        "base_latency_p50": 2,
        "base_latency_p95": 6,
        "specs": "2 vCPU, 0.5GB RAM"
      },
      "rds-postgres-db.t3.micro": {
        "category": "database",
        "icon": "aws-rds",
        "monthly_base_cost": 13.14,
        "storage_cost_per_gb": 0.115,
        "base_latency_p50": 12,
        "base_latency_p95": 45,
        "specs": "2 vCPU, 1GB RAM"
      },
      "s3-standard": {
        "category": "storage",
        "icon": "aws-s3",
        "monthly_base_cost": 0.0,
        "storage_cost_per_gb": 0.023,
        "base_latency_p50": 25,
        "base_latency_p95": 60,
        "specs": "Object Storage"
      }
    },
    "azure": {
      "vm-b1s": {
        "category": "compute",
        "icon": "azure-vm",
        "monthly_base_cost": 7.59,
        "storage_cost_per_gb": 0.05,
        "base_latency_p50": 10,
        "base_latency_p95": 25,
        "specs": "1 vCPU, 1GB RAM"
      }
    }
  },
  "networks": {
    "vpc-internal":  { "latency_ms": 1,  "description": "Same-AZ private VPC link" },
    "aws-backbone":  { "latency_ms": 5,  "description": "Regional AWS managed backbone" },
    "public-to-vpc": { "latency_ms": 25, "description": "Public internet ingress to VPC" },
    "cross-region":  { "latency_ms": 75, "description": "Inter-region WAN link" }
  }
}
```

---

## 5. Dual-Simulation Mathematical Model

The validated AST feeds two independent, deterministic evaluators within the domain engine:

```text
                Validated Architecture AST + CloudCatalog
                                   │
                 ┌─────────────────┴─────────────────┐
                 ▼                                   ▼
     [ Performance Engine ]                 [ FinOps Cost Engine ]
     - Resolves p50 & p95 latencies         - Evaluates all provisioned nodes
     - Evaluates sequential flow trace      - Computes catalog or override cost
     - Checks SLA max against percentile    - Generates Bill of Materials (BOM)
     - Identifies latency bottleneck        - Checks Budget max ($/month)
                 │                                   │
                 └─────────────────┬─────────────────┘
                                   ▼
                      ArchitectureAnalysisReport
              (Latency PASS/FAIL + Budget PASS/FAIL + Graph JSON)
```

### 5.1 Performance Model (p50 and p95 Latency)

Using the proven SLA-Flow v1 sequential invocation formula, the engine evaluates both median (`p50`) and tail (`p95`) latency traces:

$$\text{Total Latency}_{q} = C_{\text{initial}, q} + \sum_{i=1}^{n} \left( \text{Net}_i + C_{\text{target}_i, q} \right), \quad q \in \{p50, p95\}$$

- **Node Latency Resolution:**
  1. If a `node` specifies an explicit `latency` attribute (or is a v1 `component`), that exact value is used for both `p50` and `p95`.
  2. Otherwise, if `(provider, service)` exists in `catalog.json`, `base_latency_p50` and `base_latency_p95` are resolved from the catalog.
  3. If an uncataloged custom `node` defines `cost` without `latency`, its latency defaults to `0ms`.
- **Connection Latency Resolution:** Resolved either from explicit `latency` or from `catalog.networks[network].latency_ms`.
- **SLA Evaluation:** By default, SLA compliance is evaluated conservatively against `p95` ($\text{Total Latency}_{p95} \le \text{SLA max}$), with `p50` reported alongside it (configurable to `p50` via CLI/API option).
- **Bottleneck Attribution:** Determined as $\arg\max_{t \in \text{trace}_{q}} t.\text{latency}$ over the discrete trace items.

### 5.2 FinOps Cloud Cost Model

**Semantic Scope of Budget Contracts:** A `Budget` contract inside a flow evaluates the **Total Provisioned Monthly Cost of the architecture containing that flow**. If multiple flows exist, each flow asserts that the infrastructure running the system does not exceed its defined budget limit.

Cloud infrastructure is provisioned at the architecture level regardless of whether a specific request flow visits every node (for example, `MediaStorage` incurs monthly storage charges even if `CheckoutProcess` does not touch it).

$$\text{Node Cost}_n = \begin{cases} \text{ExplicitCost}_n & \text{if } \text{cost} \text{ is explicitly declared} \\ \text{BaseCost}_n + \left( \text{StorageGB}_n \times \text{CostPerGB}_n \right) & \text{otherwise (catalog-backed node)} \end{cases}$$

$$\text{Total Monthly Cost} = \sum_{n \in \text{Nodes}} \text{Node Cost}_n$$

- **Worked Verification (`ecommerce-cloud.slaf`):**
  - `APIGateway` (`api-gateway-http`): $\$0.00$
  - `BackendService` (`ec2-t3.small`): $\$15.18$
  - `Cache` (`elasticache-redis-cache.t3.micro`): $\$12.41$
  - `MainDB` (`rds-postgres-db.t3.micro`, 50GB): $13.14 + (50 \times 0.115) = \$18.89$
  - `MediaStorage` (`s3-standard`, 200GB): $0.00 + (200 \times 0.023) = \$4.60$
  - **Total Architecture Cost:** $\$51.08/\text{month}$
  - **Budget Contract Check:** $\$51.08 \le \$80.00 \implies \text{PASS}$.
- **Rounding Policy:** All monetary calculations use Python's `decimal.Decimal` internally and round to 2 decimal places for display and contract comparison, avoiding IEEE 754 floating-point drift.
- **Explicit Scope Boundary:** Usage-based fees (`cost_per_million_requests`, data egress) are stored as catalog metadata and displayed in service tooltips, but are excluded from the v2 baseline fixed monthly total unless a traffic load model is added in a future release.

---

## 6. Full-Stack Studio Architecture

### 6.1 Architectural Boundary Between Core Engine and Web Studio

1. **Core Python Package (`sla_flow/`):** Remains 100% standard library with zero third-party runtime dependencies. Usable standalone via `python -m sla_flow analyze ...` or imported directly as a library.
2. **Backend API Layer (`api/`):** Thin FastAPI adapter exposing the Python pipeline over HTTP without duplicating any domain or compiler logic.
   - `POST /api/analyze`: Accepts `{ "source": "<slaf text>", "flow": "<optional>", "percentile": "p95" }`. Returns structured JSON containing latency traces (`p50`/`p95`), SLA verdict, cost breakdown (BOM), budget verdict, React Flow graph payload (`nodes`, `edges`), and structured diagnostics (`errors[]` with `line`, `column`, `stage`, `message`) on compilation failure.
   - `GET /api/catalog`: Returns the complete `catalog.json` payload so the frontend can populate service reference panels and autocomplete hints.
   - `GET /api/health`: Liveness check for container orchestration.
3. **Interactive Visual Studio (`frontend/`):** React 18 + TypeScript + Vite + TailwindCSS SPA.
   - **Left Panel (DSL Editor):** Monaco Editor with custom `.slaf` syntax highlighting, inline error markers mapped directly from API `(line, column)` diagnostics, and debounced live re-analysis.
   - **Center Panel (Architecture Canvas):** React Flow canvas with Dagre automatic hierarchical layout. Custom node cards display official provider icons (AWS/Azure/Docker/Custom), node name, service label, monthly cost badge (`+$15.18/mo`), and `p95` latency badge. Active flow edges animate with dashed motion; the bottleneck node/edge highlights in pulsing red.
   - **Right Panel (Decision Dashboard):** Dual progress gauges (SLA Latency Budget and Monthly Cloud Budget), overall Pass/Fail status banner, step-by-step execution trace table, and Cloud Bill of Materials (BOM) breakdown table.
4. **Containerized Runtime (`docker-compose.yml`):**
   - `backend` service (`Dockerfile.api`, Python 3.12-slim + FastAPI + Uvicorn on port `8000`).
   - `frontend` service (`Dockerfile.web`, Node 20 build stage + Nginx serving static bundle on port `3000`, proxying `/api/*` to `backend:8000`).
   - **Clarification:** Docker runs the ArchSim studio application itself; it does **not** deploy or launch the modeled AWS/Azure infrastructure.

---

## 7. Semantic Validation Extensions

In addition to all v1 checks (duplicates, negative latencies, non-positive SLA, missing references, cascading error suppression), the v2 `SemanticAnalyzer` enforces:

1. **Node Identification & Cost Override Rule:** Every `node` must declare either (`provider` AND `service`) OR an explicit `cost: X$/month` (or both). Duplicate attribute keys inside a single `node` block are rejected.
2. **Conditional Catalog Lookup:** If a `node` specifies an explicit `cost: X$/month`, the analyzer skips the `catalog.providers` lookup for that node, allowing custom SaaS (e.g., Stripe, Auth0) and on-premise servers without throwing unknown-service errors. Otherwise, `(provider, service)` must exist in `catalog.providers`.
3. **Network Profile Validation:** Every connection using `network: "<profile>"` must match a key in `catalog.networks`.
4. **Numeric Domain Bounds:** `storage >= 0`, `latency >= 0`, `cost >= 0`, `SLA max > 0`, and `Budget max > 0`.
5. **Duplicate Contracts:** A single `flow` block cannot declare more than one `SLA` contract or more than one `Budget` contract.

---

## 8. Technical Limitations & Engineering Defense

- **Offline Pricing Accuracy:** Cloud vendor pricing fluctuates by region, reserved instances, and free tiers. `catalog.json` captures standardized on-demand reference pricing (`us-east-1` / `eastus`) to enable fast, reproducible architectural trade-off comparisons rather than accounting-grade billing invoices. Explicit `cost: X$/month` overrides handle custom pricing, enterprise discounts, SaaS fees, and on-premise hardware.
- **Sequential Latency Approximation:** Summing `p95` latencies yields a conservative upper bound for strictly sequential synchronous calls; real systems with parallel fan-out or caching exhibit different tail distributions.
- **Engineering Value:** ArchSim bridges compiler engineering (hand-written lexer, LL(1) parser, AST, semantic analyzer) with practical FinOps and cloud architecture decision-making—answering both *"Is this flow fast enough?"* and *"Can we afford this design?"* before writing application code.