## 1. Technical Definition

SLA-Flow is a static analysis tool driven by a custom Domain-Specific Language (DSL). It parses architectural declarations (components, network connections, execution flows, and SLA contracts), constructs a validated Abstract Syntax Tree (AST), maps it to a domain simulation model, and performs deterministic mathematical calculations to validate latency budgets and identify theoretical bottlenecks. 

It evaluates logical capacity and architecture design, not real-time infrastructure telemetry.

## 2. High-Level System Architecture

The application follows a standard compiler front-end architecture transitioning into a custom domain execution engine.

**Pipeline Flow:**
`Source File (.slaf) -> [ Lexer ] -> [ Parser ] -> [ Semantic Analyzer ] -> [ Engine ] -> [ CLI / Reporter ]`

**Module Responsibilities:**
1.  **`lexer.py`**: Scans raw strings into `Token` streams. Tracks line/column for error reporting.
2.  **`parser.py`**: Implements a hand-written LL(1) Recursive Descent parser. Converts `Token` streams into an Abstract Syntax Tree (`ASTNode` dataclasses).
3.  **`semantic.py`**: Performs two passes over the AST. Pass 1: Symbol resolution (registers components/connections). Pass 2: Type checking and reference validation (ensures flows only use defined paths).
4.  **`engine.py`**: The runtime. Maps the AST into Domain Objects. Simulates the defined `flow` sequentially, accumulates latency, evaluates against the SLA contract, and flags the maximum latency contributor (bottleneck).
5.  **`cli.py`**: Standard `argparse` interface handling file I/O, triggering the pipeline, and formatting the output (stdout/stderr).

## 3. Architectural and Technical Decisions

*   **Language & Typing:** Python 3.12+. Strict type hints (`-> Token`, `list[ASTNode]`) are mandatory. No untyped interfaces.
*   **Data Structures:** 
    *   `enum.Enum` for `TokenType` and `ErrorType`.
    *   `@dataclass(frozen=True)` for Tokens and AST Nodes to ensure immutability during parsing.
    *   `@dataclass` for Domain models (Component, Connection, Trace).
*   **No External Parser Generators:** We will write the Lexer and Parser from scratch without ANTLR, Lark, or PLY. This minimizes dependencies and provides exact control over custom error messages.
*   **Separation of State:** The AST (Language Layer) and the Simulation Context (Domain Layer) will not mix. The Engine will not mutate the AST; it will read it and mutate its own execution trace.
*   **Error Handling Policy:** We will use a custom exception hierarchy (`SLAFlowError` -> `LexicalError`, `SyntaxError`, `SemanticError`). The Lexer and Semantic Analyzer will attempt error accumulation (finding multiple errors before failing). The Parser will fail-fast (panic mode) on the first syntax error to avoid cascading AST corruption.

## 4. MVP Feature Boundary

**In Scope (MVP):**
*   Component definition with static latency.
*   Connection definition (Component -> Component) with static network latency.
*   Flow definition (sequential steps).
*   SLA contract definition (max total latency).
*   Deterministic sequential latency calculation (Summing).
*   Bottleneck identification (Max time contributor).
*   Command-line interface with formatted text reports.

**Explicitly Out of Scope (Postponed):**
*   Asynchronous/Parallel execution flows (e.g., `async { step A, step B }`).
*   Stochastic/Probabilistic latencies (e.g., `latency: p95 100ms`).
*   Branching logic (`if/else`) inside flows.
*   Generation of Docker/Kubernetes manifests.
*   Visual diagram generation (e.g., Mermaid.js).

## 5. Development Roadmap

### Phase 1: Grammar and Core Data Structures
*   **Objective:** Define the language grammar rules and the foundational Python data structures.
*   **Engineering Work:** Implement Token definitions, AST Node dataclasses, and the custom Error hierarchy.
*   **Deliverable:** `core.py` (or individual `tokens.py`, `ast_nodes.py`, `exceptions.py` modules).
*   **Dependencies:** None.

### Phase 2: Lexical Analysis
*   **Objective:** Convert raw text to valid tokens.
*   **Engineering Work:** Implement the `Lexer` class with character iteration, lookahead, and error tracking.
*   **Deliverable:** `lexer.py` passing unit tests for all token types and lexical edge cases.
*   **Dependencies:** Phase 1 (Tokens, Exceptions).

### Phase 3: Syntactic Analysis (Parser)
*   **Objective:** Convert token streams into an AST.
*   **Engineering Work:** Implement the `Parser` class using Recursive Descent.
*   **Deliverable:** `parser.py` capable of returning a complete, valid AST for a `.slaf` file, passing AST structural unit tests.
*   **Dependencies:** Phase 1 (AST Nodes), Phase 2 (Lexer).

### Phase 4: Semantic Analysis
*   **Objective:** Validate architectural logic (Symbol Table).
*   **Engineering Work:** Implement the `SemanticAnalyzer` to walk the AST, register definitions, and catch missing references.
*   **Deliverable:** `semantic.py` passing integration tests that reject invalid architectures (e.g., undeclared components).
*   **Dependencies:** Phase 3 (Parser).

### Phase 5: Execution Engine & Mathematical Model
*   **Objective:** Perform latency calculation and SLA validation.
*   **Engineering Work:** Implement domain classes (`Component`, `Connection`, `SimulationResult`). Implement the `Engine` to traverse a Flow AST and accumulate time.
*   **Deliverable:** `engine.py` passing unit tests for correct sequential math and bottleneck detection.
*   **Dependencies:** Phase 4 (Semantic Analysis).

### Phase 6: CLI & End-to-End Integration
*   **Objective:** Provide a usable interface.
*   **Engineering Work:** Implement `cli.py` using `argparse`. Wire the pipeline together. Format stdout.
*   **Deliverable:** A working `python -m sla_flow analyze demo.slaf` command.
*   **Dependencies:** Phase 5 (Engine).

