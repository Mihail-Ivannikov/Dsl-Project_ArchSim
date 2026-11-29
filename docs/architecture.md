# SLA-Flow — System Architecture

## 1. System Overview

**SLA-Flow** is a static software architecture modeling and performance analysis tool powered by a custom Domain-Specific Language (DSL). Users declare software components, network connections, sequential request flows, and Service Level Agreement (SLA) latency budgets in `.slaf` source files. SLA-Flow parses, validates, and deterministically evaluates these definitions to compute modeled end-to-end latency, verify SLA compliance, and identify primary bottlenecks prior to implementation or deployment.

### Core Architectural Principles

- **Logical Modeling Scope:** SLA-Flow performs deterministic mathematical analysis on declared latency values. It does not launch Docker containers, provision infrastructure, execute services, or collect live production telemetry.
- **Hand-Written Compiler Front-End:** Both the character-by-character lexical scanner and the LL(1) recursive-descent parser are implemented from scratch in Python without external parser generators (such as ANTLR, Lark, or PLY).
- **Zero External Runtime Dependencies:** The entire core engine relies exclusively on the Python 3.12+ standard library (`dataclasses`, `enum`, `pathlib`, `argparse`, `sys`).
- **Immutability Across Boundaries:** Tokens, AST nodes, trace items, and execution results are frozen dataclasses (`frozen=True`), preventing accidental state mutation between pipeline stages.
- **Re-entrant Components:** Every stateful processing class resets its internal structures at the start of execution so instances can be safely reused across multiple inputs.

---

## 2. Processing Pipeline

SLA-Flow executes a strictly unidirectional, multi-stage pipeline:

```text
Source File (.slaf)
       │
       ▼
[1] Lexer (sla_flow/lexer.py)
       │  list[Token]
       ▼
[2] Parser (sla_flow/parser.py)
       │  ArchitectureNode (Immutable AST)
       ▼
[3] SemanticAnalyzer (sla_flow/semantic.py)
       │  Validated ArchitectureNode
       ▼
[4] ExecutionEngine (sla_flow/engine.py)
       │  list[ExecutionResult]
       ▼
[5] ReportFormatter & CLI (sla_flow/cli.py)
       │
       ▼
Formatted Terminal Report (stdout) / Diagnostics (stderr) + Exit Code (0, 1, 2)
```

### Stage-by-Stage Responsibilities

1. **Lexical Analysis (`Lexer`):** Scans raw UTF-8 source text character by character, strips whitespace and `//` single-line comments, tracks exact 1-based line and column coordinates, classifies keywords/symbols/literals, and emits a stream of `Token` objects terminated by `TokenType.EOF`. Invalid characters are accumulated into `SLALexicalError` instances and raised together as an `SLAErrorCollection`.
2. **Syntactic Analysis (`Parser`):** Consumes the token stream using predictive LL(1) recursive descent without backtracking. Enforces grammar structure, exact attribute/unit lexemes (`latency`, `ms`), non-empty flow steps, and integer casting. Operates in **fail-fast (panic mode)**, immediately raising `SLASyntaxError` on the first grammatical violation to avoid cascading AST corruption.
3. **Semantic Analysis (`SemanticAnalyzer`):** Validates domain-level correctness on the immutable AST without modifying it. Registers components, connections, and flows in internal symbol tables, detects duplicate declarations, enforces numeric latency domains (`>= 0` for latencies, `> 0` for SLA limits), and verifies referential integrity of connections and flow steps while suppressing cascading errors. Accumulates all violations into `SLAErrorCollection`.
4. **Domain Execution & Analysis (`ExecutionEngine`):** Translates the validated AST into $O(1)$ internal lookup tables, executes the sequential latency accumulation model for a requested flow (or all flows), checks SLA compliance, and resolves the primary bottleneck. Returns immutable `ExecutionResult` objects containing the discrete step-by-step `TraceItem` list.
5. **Orchestration (`SLAFlowPipeline`):** Provides a side-effect-free facade wiring all four language and execution stages together for both raw strings (`run_source`) and UTF-8 files (`run_file`).
6. **Presentation & CLI (`ReportFormatter`, `cli.py`, `__main__.py`):** Parses CLI arguments via `argparse`, traps domain and I/O errors cleanly without leaking tracebacks, formats tabular ASCII reports and prefixed diagnostics, routes output strictly to `stdout` or `stderr`, and returns standardized Unix exit codes.

---

## 3. Layered Architecture and Dependency Flow

The codebase enforces strict unidirectional dependency boundaries:

| Layer | Modules | Responsibility | Allowed Dependencies |
| :--- | :--- | :--- | :--- |
| **Core Primitives** | `tokens.py`, `exceptions.py`, `ast_nodes.py` | Immutable language primitives, AST schema, exception hierarchy | Python standard library only |
| **Language Processing** | `lexer.py`, `parser.py` | Source scanning and AST construction | Core Primitives |
| **Semantic Validation** | `semantic.py` | Symbol tables, domain rules, referential integrity | Core Primitives (`ast_nodes`, `exceptions`) |
| **Domain Execution** | `engine.py` | Latency calculation, SLA check, bottleneck resolution | Core Primitives (`ast_nodes`, `exceptions`) |
| **Orchestration** | `pipeline.py` | End-to-end execution facade | `lexer`, `parser`, `semantic`, `engine` |
| **Application Interface** | `cli.py`, `__main__.py` | Argument parsing, text formatting, I/O, exit codes | `pipeline`, `engine`, `exceptions` |

No circular imports exist. The AST represents syntax only and contains zero execution logic; the execution engine never mutates AST nodes.

---

## 4. DSL Grammar Specification

SLA-Flow uses an LL(1) block-structured declarative grammar.

### EBNF Grammar

```ebnf
Architecture   ::= ( ComponentDecl | ConnectionDecl | FlowDecl )* EOF

ComponentDecl  ::= "component" IDENTIFIER "{" "latency" ":" NUMBER "ms" "}"

ConnectionDecl ::= "connection" IDENTIFIER "->" IDENTIFIER "{" "latency" ":" NUMBER "ms" "}"

FlowDecl       ::= "flow" IDENTIFIER "{" ContractDecl StepDecl+ "}"

ContractDecl   ::= "contract" "SLA" "max" NUMBER "ms"

StepDecl       ::= "step" IDENTIFIER "->" IDENTIFIER
```

### Lexical Rules

- **Keywords (case-sensitive):** `component`, `connection`, `flow`, `contract`, `step`, `SLA`, `max`.
- **Symbols:** `{`, `}`, `:`, `->`.
- **Identifiers:** Begin with an ASCII/Unicode letter or `_`, followed by zero or more alphanumeric characters or `_` (e.g., `APIGateway`, `order_service_1`).
- **Numbers:** Consecutive decimal digits (`0-9`). Adjoined duration units such as `15ms` are lexed without whitespace into two sequential tokens: `NUMBER("15")` followed by `IDENTIFIER("ms")`.
- **Comments & Whitespace:** `//` starts a single-line comment extending to `\n` or EOF. Spaces, tabs, `\r`, and `\n` are ignored; Windows CRLF (`\r\n`) increments line count once.

---

## 5. Mathematical Performance Model

### Sequential Latency Formula

SLA-Flow models strictly synchronous, blocking request execution. Each flow has a single entry component—the source of its first step ($C_{\text{initial}} = \text{steps}[0].\text{source}$)—counted exactly once, followed by the sum of every sequential network hop and target component execution:

$$\text{Total Latency} = C_{\text{initial}} + \sum_{i=1}^{n} \left( \text{Net}_i + C_{\text{target}_i} \right)$$

Where:
- $C_{\text{initial}}$ is the processing latency of `flow.steps[0].source`.
- $n$ is the number of `step` statements in the flow ($n \ge 1$).
- $\text{Net}_i$ is the declared latency of connection `(step_i.source, step_i.target)`.
- $C_{\text{target}_i}$ is the processing latency of `step_i.target`.

This formula accurately models both linear pipelines (`A -> B -> C`) and hub-and-spoke orchestrators (e.g., `APIGateway` sequentially invoking `Auth` and `OrderService`) without double-counting the orchestrating node.

### SLA Compliance & Bottleneck Identification

- **SLA Compliance:** A flow satisfies its contract if and only if $\text{Total Latency} \le \text{Contract Max Latency}$.
- **Execution Trace:** Produces $2n + 1$ discrete `TraceItem` entries: the initial component followed by alternating `(CONNECTION, COMPONENT)` pairs.
- **Bottleneck Attribution:** Determined as $\arg\max_{t \in \text{trace}} t.\text{latency}$. Both components and network connections compete uniformly in the trace; ties resolve deterministically to the first encountered element.

### Model Assumptions and Limitations

- Calls execute strictly sequentially (no concurrent scatter-gather or asynchronous fan-out).
- Latencies are deterministic static integers (representing budgeted or p95 estimates rather than stochastic distributions).
- Queueing contention, retries, timeouts, and caching hit ratios are not modeled.
- Results represent **modeled theoretical latency budgets**, not empirical production benchmarks.

### Canonical Worked Example (`examples/checkout.slaf`)

- **Components:** `APIGateway` (15ms), `Auth` (35ms), `OrderService` (40ms), `PostgresDB` (10ms)
- **Connections:** `APIGateway -> Auth` (10ms), `APIGateway -> OrderService` (12ms), `OrderService -> PostgresDB` (5ms)
- **Flow `CheckoutProcess` (`max 150ms`):**
  1. Initial `APIGateway`: $15\text{ms}$
  2. `APIGateway -> Auth` ($+10\text{ms}$) + `Auth` ($+35\text{ms}$) = $60\text{ms}$
  3. `APIGateway -> OrderService` ($+12\text{ms}$) + `OrderService` ($+40\text{ms}$) = $112\text{ms}$
  4. `OrderService -> PostgresDB` ($+5\text{ms}$) + `PostgresDB` ($+10\text{ms}$) = $127\text{ms}$
- **Evaluation:** $127\text{ms} \le 150\text{ms}$ (**PASS**); **Bottleneck:** `OrderService` `[component]` ($40\text{ms}$).

---

## 6. Error Handling Architecture

All domain exceptions inherit from a single root class (`SLAFlowException`), enabling unified catching at the application boundary while preserving granular error classification:

```text
Exception
└── SLAFlowException
    ├── SLAFlowError (message, line, column)
    │   ├── SLALexicalError
    │   ├── SLASyntaxError
    │   └── SLASemanticError
    ├── SLAExecutionError (message)
    └── SLAErrorCollection (errors: list[SLAFlowError])
```

- **Error Accumulation:** Used by `Lexer` and `SemanticAnalyzer` so users receive all lexical or semantic defects in a single pass via `SLAErrorCollection`.
- **Fail-Fast (Panic Mode):** Used by `Parser`, raising `SLASyntaxError` immediately on malformed syntax.
- **Cascading Error Suppression:** In `SemanticAnalyzer`, if a flow step references an undeclared source or target component, the analyzer suppresses the secondary "undeclared connection" error for that step.

---

## 7. CLI Contract, Streams, and Exit Codes

- **Invocation:** `python -m sla_flow analyze <file> [--flow <FLOW_NAME>]`
- **Stream Separation:**
  - `stdout`: Formatted analysis reports (both `PASS` and `FAIL` SLA evaluations) or the empty-flow notice.
  - `stderr`: Prefixed diagnostic messages (`[LEXICAL ERROR]`, `[SYNTAX ERROR]`, `[SEMANTIC ERROR]`, `[EXECUTION ERROR]`, `[FILE ERROR]`, or `[ERROR]`).
- **Process Exit Codes (`ExitCode`):**
  - `0` (`PASS`): File compiled cleanly and every evaluated flow satisfied its SLA contract (or no flows were declared).
  - `1` (`SLA_VIOLATION`): File compiled cleanly, but one or more evaluated flows exceeded their SLA contract.
  - `2` (`ERROR`): Lexical, syntax, semantic, execution, file I/O, UTF-8 decoding, or CLI argument error.

---

## 8. Project Structure

```text
dsl/
├── docs/
│   ├── architecture.md
│   └── implementation_details.md
├── examples/
│   └── checkout.slaf
├── sla_flow/
│   ├── __init__.py
│   ├── __main__.py
│   ├── ast_nodes.py
│   ├── cli.py
│   ├── engine.py
│   ├── exceptions.py
│   ├── lexer.py
│   ├── parser.py
│   ├── pipeline.py
│   ├── semantic.py
│   └── tokens.py
└── tests/
    ├── __init__.py
    ├── test_ast_nodes.py
    ├── test_cli.py
    ├── test_engine.py
    ├── test_exceptions.py
    ├── test_lexer.py
    ├── test_parser.py
    ├── test_semantic.py
    └── test_tokens.py
```