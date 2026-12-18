# ArchSim (SLA-Flow v3) — Detailed Module & Algorithm Reference

This document provides a module-by-module reference of the classes, data structures, functions, and algorithms implemented across the Python core (`sla_flow/`), FastAPI service (`api/`), React visual studio (`frontend/src/`), CI/CD workflow, and automated test suite.

---

## 1. `sla_flow/tokens.py`

- **`TokenType(Enum)`:** Defines 27 token types covering keywords (`COMPONENT`, `NODE`, `CONNECTION`, `FLOW`, `CONTRACT`, `STEP`, `PARALLEL`, `BRANCH`, `ASYNC`, `CACHED`, `SLA`, `BUDGET`, `AVAILABILITY`, `MAX`, `MIN`, `MONTH`), symbols (`LBRACE`, `RBRACE`, `ARROW`, `COLON`, `DOLLAR`, `SLASH`, `PERCENT`), literals (`IDENTIFIER`, `NUMBER`, `STRING`), and sentinel `EOF`.
- **`Token` (`@dataclass(frozen=True)`):** Immutable lexical unit storing `type_`, `lexeme`, `line`, and `column`.

---

## 2. `sla_flow/exceptions.py`

Unified exception hierarchy inheriting from `SLAFlowException(Exception)` with `super().__init__(...)` called on every constructor to populate `BaseException.args`:
- **`SLAFlowError(SLAFlowException)`:** Coordinate-bearing error (`message`, `line`, `column`) with subclasses `SLALexicalError`, `SLASyntaxError`, and `SLASemanticError`.
- **`SLAExecutionError(SLAFlowException)`** & **`SLACatalogError(SLAFlowException)`:** Coordinate-less runtime and catalog errors.
- **`SLAErrorCollection(SLAFlowException)`:** Wraps `list[SLAFlowError]` for multi-error reporting.

---

## 3. `sla_flow/ast_nodes.py`

All AST nodes are `@dataclass(frozen=True, kw_only=True)` inheriting `(line, column)` from `ASTNode`:
- **`ComponentDefNode`:** Legacy v1 component (`name`, `latency`).
- **`NodeDefNode`:** v2/v3 cloud or custom node (`name`, `provider`, `service`, `runtime`, `port`, `storage_gb`, `latency_override`, `cost_override`, `replicas`, `availability_override`, `cache_hit`).
- **`ConnectionDefNode`:** Directed link (`source`, `target`, `latency`, `network`).
- **`StepNode`**, **`AsyncStepNode`**, **`CachedStepNode`:** Executable flow steps supporting `timeout_ms`, `retries`, `payload_kb`, and `cache_hit` (on `CachedStepNode`).
- **`ParallelBranchNode`** & **`ParallelBlockNode`:** Concurrent fan-out branch containers.
- **`ContractNode`**, **`BudgetContractNode`**, **`AvailabilityContractNode`:** SLA latency, monthly budget (`Decimal`), and minimum availability (`Decimal`) contracts.
- **`FlowDefNode`:** Stores `name`, `steps`, `items`, `sla_contract`, `budget_contract`, `availability_contract`, and `traffic_millions`. Its custom keyword-only `__init__` synchronizes `steps`/`items` and supports the legacy `contract=` constructor alias and `@property def contract` while preserving frozen immutability.
- **`ArchitectureNode`:** Root container holding `components`, `connections`, `flows`, and `nodes`.

---

## 4. `sla_flow/catalog.py` & `sla_flow/data/catalog.json`

- **`ServiceProfile` & `NetworkProfile` (`@dataclass(frozen=True)`):** Store exact `Decimal` monetary rates (`monthly_base_cost`, `storage_cost_per_gb`, `cost_per_million_requests`, `egress_cost_per_gb`), integer latencies (`base_latency_p50`, `base_latency_p95`, `latency_ms`), and `availability_pct`.
- **`CloudCatalog`:**
  - `default()` resolves `sla_flow/data/catalog.json` relative to `__file__` (29 services: 12 AWS, 10 Azure, 7 GCP; 6 network profiles).
  - `from_file()` decodes UTF-8 JSON with `json.loads(..., parse_float=Decimal)`.
  - `from_dict()` validates schema keys, converts Python floats via `Decimal(str(value))` to prevent IEEE 754 drift, explicitly rejects `bool` and non-finite values, enforces `base_latency_p95 >= base_latency_p50` and `0 < availability_pct <= 100`, and defaults omitted v3 keys only when absent from the raw dict (rejecting explicit `null`).
  - `has_provider()`, `get_service()`, and `get_network()` run in $O(1)$ time; `to_dict()` exports an isolated JSON-serializable deep copy.

---

## 5. `sla_flow/lexer.py`

Single-pass $O(N)$ character scanner with re-entrant state reset inside `tokenize(source)`:
- Evaluates `//` comment lookahead strictly before single-character `/` (`SLASH`) emission so inline comments coexist cleanly with `$/month` and `M/month`.
- `_scan_string()` captures `(start_line, start_column)` and reports unterminated strings at `\n`, `\r`, or EOF without consuming newlines.
- `_scan_number()` scans integer and decimal literals, rejecting multi-dot or trailing-dot literals (`12.3.4`, `15.`) and stopping immediately before adjoined units (`15ms`, `50GB`, `64KB`, `10M/month`, `99.9%`).
- Accumulates all `SLALexicalError`s into `SLAErrorCollection` and appends terminal `TokenType.EOF`.

---

## 6. `sla_flow/parser.py`

Predictive $O(M)$ LL(1) recursive-descent parser operating in fail-fast panic mode (`SLASyntaxError`):
- `_consume(expected_type, expected_lexeme, error_message)` enforces exact token types and contextual lexemes (`latency`, `ms`, `GB`, `KB`, `M`, `traffic`).
- `_parse_int()` rejects decimal lexemes on integer fields (`latency`, `storage`, `port`, `replicas`, `timeout`, `retries`, `payload`); `_parse_decimal()` parses exact finite `Decimal` values (`cost`, `Budget`, `availability`, `cache_hit`, `traffic`).
- `_parse_node()` dispatches attribute parsers via `attr_handlers`, rejecting unknown, duplicate, or empty attribute sets.
- `_parse_flow()` parses contracts (`SLA`, `Budget`, `Availability`) and optional `traffic`, followed by `StepNode`, `AsyncStepNode`, `CachedStepNode`, and `ParallelBlockNode` items (each supporting optional `{ ... }` `StepOpts` blocks).

---

## 7. `sla_flow/semantic.py`

Multi-pass $O(C + N + E + F + S)$ static validator returning the unmodified AST or raising `SLAErrorCollection`:
- Registers `components` and `nodes` into a unified `self.symbols` namespace (exposing `@property def components` for v1 compatibility) and differentiates duplicate-component, duplicate-node, and cross-type collision diagnostics.
- Enforces node completeness (`(provider AND service) OR cost_override`) and skips `catalog.providers` lookup when `cost_override` is present.
- Validates numeric domains (`port` in `1..65535`, `replicas >= 1`, `availability` in `(0, 100]`, `cache_hit` in `[0, 1]`, `timeout > 0`, `storage/latency/cost/traffic/retries/payload >= 0`, `parallel` $\ge 2$ branches).
- Validates endpoints and connections (supporting both `(A, C)` cache-aside and `(B, C)` read-through origin links on `CachedStepNode`) with cascading error suppression when endpoints are undeclared.

---

## 8. `sla_flow/cost_engine.py`

- **`CostBreakdownItem` & `CostResult` (`@dataclass(frozen=True)`):** Quantizes every monetary line item to `Decimal("0.01")` (`ROUND_HALF_UP`) so BOM rows sum identically to `total_monthly_cost`. Exposes `@property` `total_request_cost` and `total_egress_cost` on `CostResult`.
- **`CostEngine.calculate(ast)`:**
  - Scales provisioned base and storage costs by `node.replicas`.
  - `_accumulate_traffic_costs(ast)` traverses all flows (including parallel branches) to compute per-node monthly request millions (scaling cached origin requests by $1 - h$) and SI network egress costs (`Decimal(payload_kb) * traffic_m * scale * egress_cost_per_gb`).

---

## 9. `sla_flow/engine.py`

- **`ExecutionEngine`:** Indexes `symbols`, `connections`, and `flows` in $O(1)$ lookup maps inside `_build_context(ast)` and calculates `cost_result` once per `evaluate()` / `evaluate_all()` call.
- **`_evaluate_flow_items(flow, percentile)`:** Evaluates both `P50` and `P95` snapshots:
  - Seeds trace with $C_{\text{initial}}$ (guaranteeing non-empty trace even on pure-async flows).
  - Evaluates `ParallelBlockNode` by selecting `critical_branch = max(branch_snaps, key=lambda s: s.eff_latency)`, extending `trace` exclusively from `critical_branch` for strict critical-path bottleneck isolation while unioning `active_nodes`/`active_edges` across all branches.
  - Evaluates `CachedStepNode` enforcing `net_weighted = min(delta_miss, round((1-h)*origin_net))` and `origin_weighted = delta_miss - net_weighted` for exact trace-sum parity, alongside cold-miss ($h = 0$) latency.
  - Excludes `AsyncStepNode` from synchronous latency and `sync_nodes` while accumulating `async_lag_ms`.
- **`_compute_composite_availability(sync_nodes)`:** Evaluates $\prod (1 - (1 - a_n)^r)$ over deduplicated synchronous nodes and computes monthly downtime minutes (`43200 * (1 - A_flow)`).

---

## 10. `sla_flow/linter.py`

- **`LintSeverity(Enum)`**, **`LintFinding` (`@dataclass(frozen=True)`):** Deterministically sorted by `(SEVERITY_RANK, rule_id, line, column, target)`.
- **`ArchitectureLinter.lint(ast, cost_result, execution_results)`:** Executes 6 focused helper passes (`_check_orphaned_paid_resources`, `_check_single_points_of_failure`, `_check_sensitive_port_exposure`, `_check_timeout_inversions`, `_check_multihop_cross_region`, `_check_high_traffic_uncached_db`), flattening parallel branches via `_iter_simple_steps()`, guarding `ARCH-004` pairwise checks on `upstream.target == downstream.source`, and restricting `ARCH-002` to non-managed `NodeDefNode` instances.

---

## 11. `sla_flow/comparator.py`

- **`DiffStatus(Enum)`**, **`NodeCostDiff`**, **`FlowComparisonItem`**, **`ComparisonReport`:** Immutable diff models capturing $\Delta = \text{Candidate} - \text{Baseline}$ across total cost, itemized BOM, active/`p50`/`p95`/cold-miss latencies, availability/downtime, bottleneck shifts, compliance shifts, and critical/warning audit counts.
- **`ArchitectureComparator.compare(baseline_bundle, candidate_bundle)`:** Performs $O(N_B + N_C + F_B + F_C)$ hash-map set unions, marking flows `UNCHANGED` only when all metrics, compliance flags, and full `TraceItem` bottlenecks match identically.

---

## 12. `sla_flow/exporters.py`

- **`ExportFormat(Enum)`**, **`ExportArtifact` (`@dataclass(frozen=True)`):** Dispatch-driven `ArchitectureExporter.export(bundle, format)` supporting:
  - `_export_adr()`: Markdown ADR with double-quoted Mermaid `flowchart LR`, dashed async edges (`-.->`), bottleneck `classDef`, scorecard, BOM, and audit findings.
  - `_export_compose()`: Starter Docker Compose v2 with smart image inference, ports, replicas, self-loop-excluded `depends_on`, and `services: {}` empty guard.
  - `_export_prometheus()`: Prometheus SLO rules using `_format_decimal_clean()` (`format(value.normalize(), "f")`) for exact `0.12`/`0.15`/`0.001` thresholds.
  - `_export_terraform()`: Starter `main.tf` across all 29 AWS/Azure/GCP services via `TERRAFORM_RESOURCE_MAP`, dynamic provider blocks, snake_case sanitization (`_to_tf_ident`), and mandatory disclaimer banner.
  - `_export_k8s()`: Starter multi-document `Deployment` + `Service` manifests with RFC-1123 DNS sanitization (`_to_kebab`) and mandatory disclaimer banner.

---

## 13. `sla_flow/graph.py` & `sla_flow/pipeline.py`

- **`GraphSerializer` (`graph.py`):** Maps validated AST, `CostResult`, and optional active `ExecutionResult` into React Flow `nodes` (`icon`, `port`, `replicas`, `availability_pct`, `monthly_cost`, `latency_p50`, `latency_p95`, `is_active_in_flow`, `is_bottleneck`) and `edges` (`network`, `latency_ms`, `animated`, `is_async`, `is_cached`, `is_bottleneck`), stripping `" [miss]"` suffixes for accurate bottleneck mapping.
- **`SLAFlowPipeline` & `AnalysisBundle` (`pipeline.py`):** Facade executing `Lexer` $\to$ `Parser` $\to$ `SemanticAnalyzer` $\to$ `CostEngine` $\to$ `ExecutionEngine` $\to$ `ArchitectureLinter`, exposing `analyze_source()`, `analyze_file()`, and legacy `run_source()`/`run_file()`.

---

## 14. `sla_flow/cli.py` & `sla_flow/__main__.py`

- **`ExitCode(IntEnum)`:** `PASS = 0`, `SLA_VIOLATION = 1`, `ERROR = 2`.
- **`ReportFormatter`:** Pure presentation helpers (`format_flow_result`, `format_bom`, `format_findings`, `format_report`, `format_json_report`, `format_comparison_report`, `format_comparison_json`, `format_error`, `format_file_error`).
- **Command Dispatch (`main`):** Dispatches `analyze` (`handle_analyze`), `compare` (`handle_compare`), and `export` (`handle_export`, with guarded `OSError` output writes) via `command_handlers`, returning integer exit codes without terminating the process directly.

---

## 15. `api/schemas.py` & `api/main.py`

- **`api/schemas.py`:** Strict Pydantic v2 contracts for `/api/health`, `/api/catalog`, `/api/analyze`, `/api/compare`, `/api/export`, and 422 `ErrorResponse` (`diagnostics[]` with `stage`, `line`, `column`, `message`).
- **`api/main.py`:** `create_app(catalog)` factory loading an immutable `CloudCatalog` once, configuring `CORSMiddleware`, and exposing synchronous route handlers (`def`) offloaded to FastAPI's worker threadpool with fresh per-request `SLAFlowPipeline`, `GraphSerializer`, and `ArchitectureExporter` instances.

---

## 16. Visual Studio Frontend (`frontend/src/`)

- **`utils/slafPatcher.ts`:** Non-destructive, balanced-brace source patcher supporting comment-preserving `insertNode`, `updateNodeAttribute`, sub-string-safe `renameNode`, `deleteNodeCascade` (with automatic zero-step flow pruning), `insertConnection`, `deleteConnection`, and `insertFlow`.
- **`utils/slafLanguage.ts`:** Custom Monaco Monarch highlighter and catalog-aware autocomplete for all v1/v2/v3 keywords, attributes, units, providers, services, and network profiles.
- **`utils/dagreLayout.ts`:** Client-side `LR`/`TB` hierarchical auto-layout with center-to-top-left coordinate translation, async/cached/bottleneck edge styling, and node/edge audit badge attachment.
- **Interactive Components:** `DslEditor.tsx` (Monaco + smart brace-balanced auto/manual compile + diagnostic hints), `ArchitectureCanvas.tsx` (React Flow + drag-and-drop palette + hybrid manual positions), `CloudNode.tsx` & `CloudIcons.tsx` (29 cloud service icons, `:port`, `×replicas`, `⚠` audit pills, pulsing bottleneck ring), `ConnectionModal.tsx`, `PropertyInspector.tsx`, `FlowBuilderModal.tsx`, `MetricsDashboard.tsx` (SLA/Budget/Availability gauges, Cold-Miss, Async Lag, Trace, BOM, Architecture Audit), `ComparePanel.tsx` ("Pin as Baseline" live diffing), and `ExportModal.tsx` (5-tab live artifact preview, copy, and download).

---

## 17. Automated Verification Suite & CI/CD

| Suite / Artifact | Scope |
| :--- | :--- |
| `tests/test_tokens.py`, `test_exceptions.py`, `test_ast_nodes.py` | Core immutability, vocabulary, keyword-only constructors, unified exception hierarchy |
| `tests/test_catalog.py` | All 29 AWS/Azure/GCP services, 6 networks, exact `Decimal` precision, round-trip safety, bounds rejection |
| `tests/test_lexer.py`, `test_parser.py`, `test_semantic.py` | Full v1/v2/v3 scanning, LL(1) parsing, catalog validation, SaaS bypass, cascading error suppression |
| `tests/test_cost_engine.py`, `test_engine.py` | Replica/request/SI egress FinOps, parallel critical-path isolation, cache trace-sum parity, async isolation, composite availability |
| `tests/test_linter.py` | All 6 rules (`ARCH-001`–`ARCH-006`), hub-and-spoke non-inversion, managed/legacy SPOF exclusions, parallel traversal, deterministic sorting |
| `tests/test_comparator.py`, `test_exporters.py` | Baseline vs. candidate diffs, bottleneck/compliance shifts, all 5 export formats, IaC disclaimers, exact Prometheus `Decimal` thresholds, GitHub workflow validation |
| `tests/test_graph.py`, `test_cli.py`, `test_api.py` | React Flow serialization, CLI `analyze`/`compare`/`export` exit codes & JSON, FastAPI `TestClient` 200/422 & CORS coverage |
| `tests/test_e2e_fullstack.py` | Live ephemeral Uvicorn TCP subprocess E2E across `/health`, `/catalog`, `/analyze`, `/compare`, `/export`, and container/CI artifact invariants |
| `frontend/tests/slafPatcher.test.ts` | 11 Vitest unit tests verifying balanced-brace patching, rename safety, and cascading deletion |
| `scripts/verify_docker.sh` & `.github/workflows/archsim-check.yml` | 7-step containerized Nginx-to-FastAPI smoke script & PR gate workflow publishing ADRs + What-If diffs |