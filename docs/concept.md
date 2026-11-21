### 1. Project overview

**SLA-Flow** is a static architecture analysis tool driven by a custom Domain-Specific Language (DSL). It allows software architects and engineers to logically model system components, network boundaries, and business workflows to calculate theoretical latency and validate Service Level Agreements (SLAs) before any actual code is written or infrastructure is provisioned. 

Its primary value is providing a fast, deterministic way to establish "latency budgets" and find theoretical bottlenecks in proposed architectures (e.g., verifying if a microservice chain is too deep to meet a 200ms response requirement).

### 2. Problem Definition
**Why not YAML or JSON?** 
YAML and JSON are excellent for data serialization, but they are terrible for expressing *control flow* or *directed graphs* in a human-readable way. If you use JSON to describe a request flow (A → B → C), you end up writing verbose array structures that are difficult to read and lack semantic constraints. 
A custom DSL allows us to define a language grammar where a syntax like `Backend -> Database` is a native language construct. The parser natively understands the directionality and sequence, allowing us to build an engine that evaluates architectural rules at the compiler level, rather than writing complex Python validators for unstructured JSON dicts.

### 3. Main Use Cases
*   **Architecture Decision Records (ADRs):** Attaching an SLA-Flow script to an ADR to prove theoretically that a new microservice won't break latency requirements.
*   **Latency Budgeting:** Distributing an SLA (e.g., 500ms total) across 4 different teams (Frontend, Auth, API, DB) and verifying the math.
*   **Bottleneck Identification:** Quickly seeing that replacing a 50ms REST connection with a 5ms gRPC connection is necessary to pass an SLA.

### 4. DSL Language Design
The language must be LL(1) parsable (easy for a custom recursive descent parser) and highly declarative.

**Syntax Rules:**
*   Keywords: `component`, `connection`, `flow`, `contract`, `step`.
*   Blocks use `{ }`.
*   Time units are mandatory (e.g., `ms`).

**Example Script (`checkout.slaf`):**
```text
// 1. Component Declarations
component APIGateway { latency: 15ms }
component Auth { latency: 35ms }
component OrderService { latency: 40ms }
component PostgresDB { latency: 10ms }

// 2. Connection Definitions (Network overhead)
connection APIGateway -> Auth { latency: 10ms }
connection APIGateway -> OrderService { latency: 12ms }
connection OrderService -> PostgresDB { latency: 5ms }

// 3. Flow and SLA Definition
flow CheckoutProcess {
    contract SLA max 150ms
    
    // Sequential execution steps
    step APIGateway -> Auth
    step APIGateway -> OrderService
    step OrderService -> PostgresDB
}
```

### 5. Interpreter Architecture
The processing pipeline follows standard compiler design principles:

1.  **Lexer (Tokenizer):** Reads the raw text character by character. Converts `component` into a `TOKEN_COMPONENT`, `->` into `TOKEN_ARROW`, and strips out whitespace and comments. Tracks line/column numbers for errors.
2.  **Parser:** Consumes tokens and builds the Abstract Syntax Tree (AST). It enforces grammar rules (e.g., ensuring a `connection` block has a source and target).
3.  **Semantic Analyzer (Symbol Table):** Traverses the AST. Pass 1: Registers all components. Pass 2: Ensures that a `connection` or `step` does not reference a component that hasn't been defined.
4.  **Interpreter (Engine):** Takes the validated AST and a specific `flow` to evaluate. It transitions from "language processing" to "domain simulation."
5.  **Analysis/Math Engine:** Calculates the numerical values, detects the slowest node (bottleneck), and compares the final sum against the `contract SLA` node.

### 6. Internal Data Structures
There is a strict boundary between Language structures and Domain structures.

**Language Layer (AST):**
*   `Token(type, lexeme, line, col)`
*   `ASTNode` (Base class)
*   `ComponentDefNode(name, attributes_dict)`
*   `FlowDefNode(name, sla_node, steps_list)`

**Domain Layer (Simulation State):**
*   `Component(name: str, latency: int)`
*   `Connection(source: str, target: str, latency: int)`
*   `SimulationContext` (holds the registered components/connections during runtime)
*   `ExecutionTrace` (tracks the accumulated time and identifies the max latency contributor).

### 7. Performance Analysis (Mathematical Model)
**The Model:** Strictly synchronous, sequential execution.
**Formula:** 
Total Latency = $C_{initial} + \sum_{i=1}^{n} (Net_{i} + C_{target\_i})$

**Assumptions & Limitations:**
*   The MVP assumes all network calls block the thread (no parallel async scatter-gather). 
*   Latency is static (representing the p95 or average, not a stochastic distribution).
*   No retry logic or exponential backoff modeling.

**Bottleneck Detection:** The Analysis Engine sorts the evaluated steps by `(Network Latency + Target Component Latency)` and flags the highest integer value as the primary bottleneck.

### 8. Error Handling
A strong DSL project is defined by its errors.
*   **Lexical Error:** `[Line 2:15] Unrecognized character '$'.`
*   **Syntax Error:** `[Line 5:2] Expected '{' after component definition, got 'latency'.`
*   **Semantic Error:** `[Semantic] Flow 'Checkout' references connection 'Auth -> DB', but no such connection was defined.`
*   **Analysis Result (Not a code error, a domain failure):** 
    `❌ SLA Violation in Flow 'Checkout'. Total latency 127ms exceeds max contract of 100ms. Bottleneck: Component 'OrderService' (40ms).`

### 9. Software Architecture (Python Project Structure)
```text
sla_flow/
├── sla_flow/
│   ├── __init__.py
│   ├── lexer.py         # Token definitions and scanner
│   ├── parser.py        # Recursive descent parser and AST dataclasses
│   ├── semantic.py      # Symbol table and AST validation
│   ├── engine.py        # Runtime execution and math calculation
│   ├── cli.py           # argparse entrypoint for python -m sla_flow
│   └── exceptions.py    # Custom SLAFlowError exceptions
├── tests/
│   ├── test_lexer.py
│   ├── test_parser.py
│   └── test_engine.py
├── examples/
│   └── e-commerce.slaf
├── requirements.txt     # (Only pytest, ruff, etc. No core dependencies)
└── README.md
```

### 10. Testing Strategy
*   **Unit Tests:** 
    *   Lexer: Feed it a string with all tokens, assert the exact list of output tokens.
    *   Parser: Feed it tokens, assert the AST tree structure (using `pytest` and `dataclasses.asdict`).
*   **Integration Tests:** Feed the Engine a complete valid AST and assert the final latency calculation matches manual math.
*   **Edge Cases:** Missing SLAs, circular flow references (if supported), zero-latency components.
*   **End-to-End:** A shell script that runs `python -m sla_flow run examples/test.slaf` and checks the exit code (0 for pass, 1 for SLA fail, 2 for compilation error).

### 11. Example Demonstration (End-to-End Workflow)
1. **Input:** The `checkout.slaf` file from Section 4.
2. **CLI Command:** `sla-flow analyze checkout.slaf --flow CheckoutProcess`
3. **Lexer/Parser:** Converts to AST.
4. **Semantic:** Validates `APIGateway`, `Auth`, `OrderService`, `PostgresDB` exist.
5. **Engine Trace:**
   * Step 1: `APIGateway` starts = 15ms.
   * Step 2: `APIGateway -> Auth` = +10ms (net), +35ms (Auth) = 60ms total.
   * Step 3: Return to Gateway. `APIGateway -> OrderService` = +12ms, +40ms = 112ms total.
   * Step 4: `OrderService -> PostgresDB` = +5ms, +10ms = 127ms total.
6. **SLA Evaluation:** 127ms <= 150ms. (Pass).
7. **Bottleneck:** `OrderService` (40ms).
8. **Output:** A formatted terminal report.

### 12. Development Roadmap (1-2 Weeks)
*   **Phase 1 (Days 1-3): Foundation.** Define the exact grammar on paper. Implement `lexer.py` and `exceptions.py`. Write lexer tests.
*   **Phase 2 (Days 4-7): The Tree.** Define AST dataclasses. Write the `parser.py` using recursive descent. Test that text correctly translates to Python objects.
*   **Phase 3 (Days 8-10): Meaning.** Write `semantic.py` to walk the tree, build the Symbol Table, and catch missing references.
*   **Phase 4 (Days 11-13): Execution.** Write `engine.py`. Implement the mathematical model.
*   **Phase 5 (Day 14): Interface.** Wire up `cli.py`. Write final documentation and the presentation report.

### 13. Future Development (Not MVP)
*   **Concurrent Flows:** Adding an `async { step A, step B }` block to the grammar, where the Math Engine uses `Max(A, B)` instead of `Sum(A, B)`.
*   **Docker-Compose Generation:** A new module that reads the AST components and generates a dummy `docker-compose.yml` to actually deploy the theoretical architecture.
*   **Mermaid.js Export:** Converting the AST into a Mermaid graph string for visual rendering.

### 14. Technical Evaluation (Critical Assessment)
**Strengths:** This is a fantastic engineering project. It requires mastering string processing, tree data structures, recursion, and separation of concerns. It is purely logical, meaning you don't have to fight with flaky cloud providers or Docker daemon issues to prove your code works. 

**Weaknesses & Limitations:** 
The mathematical model is overly simplistic. Real microservices utilize connection pooling, parallel downstream calls, database caching, and network jitter. A static `latency: 10ms` is a fiction in real distributed systems. 

**Defense Strategy (Crucial for your presentation):**
If a professor asks, *"Why not use Jaeger/OpenTelemetry to measure real latency instead of guessing in a DSL?"*
Your answer must be: *"SLA-Flow is a **capacity planning and design validation tool**, not a telemetry tool. Telemetry tells you if your code is slow. SLA-Flow tells you if your architecture is fundamentally incapable of being fast before you spend a month writing code. It shifts architectural analysis entirely to the left."*

