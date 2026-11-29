# SLA-Flow — Detailed Module and Algorithm Implementation Reference

This document provides a file-by-file technical reference of all classes, data structures, functions, and algorithms implemented in **SLA-Flow**.

---

## 1. `sla_flow/tokens.py`

Defines the lexical vocabulary and immutable token representation emitted by the lexer and consumed by the parser.

### `TokenType(Enum)`
Enumerates every token category in the language using `enum.auto()`:
- **Keywords:** `COMPONENT`, `CONNECTION`, `FLOW`, `CONTRACT`, `STEP`, `SLA`, `MAX`
- **Symbols:** `LBRACE` (`{`), `RBRACE` (`}`), `ARROW` (`->`), `COLON` (`:`)
- **Literals / Names:** `IDENTIFIER`, `NUMBER`
- **Sentinel:** `EOF`

### `Token` (`@dataclass(frozen=True)`)
Immutable value object representing a single scanned lexeme:
- `type_: TokenType` — Token classification.
- `lexeme: str` — Exact substring captured from source text.
- `line: int` — 1-based line number where the token begins.
- `column: int` — 1-based column number where the token begins.

---

## 2. `sla_flow/exceptions.py`

Implements the unified domain exception hierarchy. All exception constructors invoke `super().__init__(...)` so `BaseException.args` is properly populated for logging and traceback tooling.

### Classes and Methods

- **`SLAFlowException(Exception)`**: Top-level abstract base exception for all SLA-Flow errors.
- **`SLAFlowError(SLAFlowException)`**: Base class for source-located errors.
  - `__init__(self, message: str, line: int, column: int) -> None`: Stores `message`, `line`, `column`, and initializes `super().__init__` with `"Line {line}, column {column}: {message}"`.
  - `__str__(self) -> str`: Returns `"Line {self.line}, column {self.column}: {self.message}"`.
- **`SLALexicalError(SLAFlowError)`**: Raised or accumulated on unrecognized characters during tokenization.
- **`SLASyntaxError(SLAFlowError)`**: Raised immediately by the parser on grammatical violations.
- **`SLASemanticError(SLAFlowError)`**: Accumulated by the semantic analyzer on duplicate declarations, invalid numeric domains, or unresolved references.
- **`SLAExecutionError(SLAFlowException)`**: Runtime error without source coordinates (e.g., querying an unknown flow name).
  - `__init__(self, message: str) -> None`: Stores `message` and passes it to `super().__init__(message)`.
  - `__str__(self) -> str`: Returns `self.message`.
- **`SLAErrorCollection(SLAFlowException)`**: Wrapper for raising multiple accumulated `SLAFlowError` objects simultaneously.
  - `__init__(self, errors: list[SLAFlowError]) -> None`: Stores `errors` and initializes `super().__init__` with newline-joined error strings.
  - `__str__(self) -> str`: Returns `"\n".join(str(err) for err in self.errors)`.

---

## 3. `sla_flow/ast_nodes.py`

Defines the immutable Abstract Syntax Tree schema. Every node is decorated with `@dataclass(frozen=True, kw_only=True)`, enforcing immutability and keyword-only instantiation so child classes can safely inherit base coordinate fields without field-ordering conflicts.

### Node Hierarchy

- **`ASTNode`**: Base node carrying `line: int` and `column: int` (captured from the leading keyword of each declaration).
- **`ComponentDefNode(ASTNode)`**: `name: str`, `latency: int`.
- **`ConnectionDefNode(ASTNode)`**: `source: str`, `target: str`, `latency: int`.
- **`StepNode(ASTNode)`**: `source: str`, `target: str`.
- **`ContractNode(ASTNode)`**: `max_latency: int`.
- **`FlowDefNode(ASTNode)`**: `name: str`, `contract: ContractNode`, `steps: list[StepNode]`.
- **`ArchitectureNode(ASTNode)`**: Root node aggregating `components: list[ComponentDefNode]`, `connections: list[ConnectionDefNode]`, and `flows: list[FlowDefNode]`.

---

## 4. `sla_flow/lexer.py`

Implements character-by-character lexical analysis in $O(N)$ time and $O(M)$ space (where $N$ is character count and $M$ is token count).

### `Lexer`

**Class Constants:**
- `KEYWORDS: dict[str, TokenType]`: Exact case-sensitive lookup mapping `"component"`, `"connection"`, `"flow"`, `"contract"`, `"step"`, `"SLA"`, and `"max"` to their `TokenType` enum members.

**Instance State:**
- `source: str`, `pos: int`, `line: int`, `column: int`, `current_char: str | None`, `errors: list[SLALexicalError]`, `tokens: list[Token]`.

**Methods and Algorithms:**

1. **`__init__(self) -> None`**: Initializes empty default scanner state.
2. **`tokenize(self, source: str) -> list[Token]`**:
   - **Algorithm:** Resets all internal pointers (`pos=0`, `line=1`, `column=1`, `errors=[]`, `tokens=[]`) for re-entrancy and sets `current_char = source[0]` (or `None` if empty). Loops while `current_char is not None`, dispatching by character class:
     - `isspace()` → `_skip_whitespace()`
     - `'/'` with `_peek() == '/'` → `_skip_comment()`
     - `isalpha()` or `'_'` → `_scan_identifier()`
     - `isdigit()` → `_scan_number()`
     - `'{'`, `'}'`, `':'` → emits single-character symbol token and calls `_advance()`
     - `'-'` with `_peek() == '>'` → emits `TokenType.ARROW` at current column and advances twice
     - Any other character → appends `SLALexicalError` at `(self.line, self.column)` and advances (error recovery)
   - Appends terminal `Token(TokenType.EOF, "", self.line, self.column)`.
   - If `self.errors` is non-empty, raises `SLAErrorCollection(self.errors)`; otherwise returns `self.tokens`.
3. **`_advance(self) -> None`**:
   - **Algorithm:** If `current_char == '\n'`, increments `line` and resets `column = 0`. Increments `pos` and `column` by 1, then updates `current_char` to `source[pos]` or `None` at EOF. Because `\r` does not increment `line`, Windows `\r\n` endings advance `line` strictly once on `\n`.
4. **`_peek(self) -> str | None`**: Returns `source[pos + 1]` if within bounds, else `None`, without mutating scanner state.
5. **`_skip_whitespace(self) -> None`**: Loops calling `_advance()` while `current_char` is non-null whitespace.
6. **`_skip_comment(self) -> None`**: Loops calling `_advance()` while `current_char is not None` and `current_char != '\n'`, safely terminating on comments at EOF without trailing newlines.
7. **`_scan_identifier(self) -> None`**:
   - **Algorithm:** Captures `start_column = self.column` before consumption. Collects characters while `current_char` is alphanumeric or `'_'`. Joins characters into `lexeme`, resolves `token_type = self.KEYWORDS.get(lexeme, TokenType.IDENTIFIER)`, and appends the `Token` with `start_column`.
8. **`_scan_number(self) -> None`**:
   - **Algorithm:** Captures `start_column = self.column`. Collects consecutive digits via `isdigit()`. Stops immediately at non-digits (so `15ms` terminates at `'m'`, leaving `'m'` for `_scan_identifier`), emitting `TokenType.NUMBER`.

---

## 5. `sla_flow/parser.py`

Implements a hand-written LL(1) recursive-descent parser operating in $O(N)$ time (single token pass, zero backtracking) and $O(D + T)$ space (bounded recursion depth $D \le 4$, $T$ created AST nodes).

### `Parser`

**Instance State:**
- `tokens: list[Token]`, `pos: int`, `current_token: Token | None`.

**Methods and Algorithms:**

1. **`__init__(self) -> None`**: Initializes empty parser state.
2. **`parse(self, tokens: list[Token]) -> ArchitectureNode`**:
   - **Algorithm:** Returns an empty `ArchitectureNode(line=1, column=1, ...)` if `tokens` is empty. Resets `tokens`, `pos=0`, and `current_token = tokens[0]`. Records `root_line` and `root_column`. Loops while `current_token.type_ != TokenType.EOF`, inspecting `current_token.type_` without consuming it and dispatching to `_parse_component()`, `_parse_connection()`, or `_parse_flow()`. Any unexpected top-level token raises `SLASyntaxError` immediately. Returns the constructed `ArchitectureNode`.
3. **`_advance(self) -> None`**: Increments `pos` and updates `current_token` to `tokens[pos]` or `None`.
4. **`_consume(self, expected_type: TokenType, expected_lexeme: str | None = None, error_message: str | None = None) -> Token`**:
   - **Algorithm:** Guards against `current_token is None`. Verifies `token.type_ == expected_type` and (if specified) `token.lexeme == expected_lexeme`. On mismatch, immediately raises `SLASyntaxError` with `token.line` and `token.column`. Otherwise advances the cursor and returns the consumed token.
5. **`_parse_component(self) -> ComponentDefNode`**:
   - **Algorithm:** Consumes `COMPONENT` (capturing start coordinates), `IDENTIFIER` (name), `LBRACE`, `IDENTIFIER("latency")`, `COLON`, `NUMBER` (cast via `int()`), `IDENTIFIER("ms")`, and `RBRACE`. Returns `ComponentDefNode`.
6. **`_parse_connection(self) -> ConnectionDefNode`**:
   - **Algorithm:** Consumes `CONNECTION` (start coordinates), `IDENTIFIER` (source), `ARROW`, `IDENTIFIER` (target), `LBRACE`, `IDENTIFIER("latency")`, `COLON`, `NUMBER` (cast via `int()`), `IDENTIFIER("ms")`, and `RBRACE`. Returns `ConnectionDefNode`.
7. **`_parse_flow(self) -> FlowDefNode`**:
   - **Algorithm:** Consumes `FLOW` (start coordinates), `IDENTIFIER` (name), and `LBRACE`. Calls `_parse_contract()`. Loops calling `_parse_step()` while `current_token.type_ == TokenType.STEP`. If `steps` is empty, raises `SLASyntaxError` using defensive fallback coordinates (`current_token` if available, else `start_token`). Consumes `RBRACE` and returns `FlowDefNode`.
8. **`_parse_contract(self) -> ContractNode`**:
   - **Algorithm:** Consumes `CONTRACT` (start coordinates), `SLA`, `MAX`, `NUMBER` (cast via `int()`), and `IDENTIFIER("ms")`. Returns `ContractNode`.
9. **`_parse_step(self) -> StepNode`**:
   - **Algorithm:** Consumes `STEP` (start coordinates), `IDENTIFIER` (source), `ARROW`, and `IDENTIFIER` (target). Returns `StepNode`.

---

## 6. `sla_flow/semantic.py`

Performs multi-pass static semantic analysis on the immutable AST in $O(V + E + F + S)$ time.

### `SemanticAnalyzer`

**Instance State:**
- `components: dict[str, ComponentDefNode]`
- `connections: dict[tuple[str, str], ConnectionDefNode]`
- `flows: dict[str, FlowDefNode]`
- `errors: list[SLASemanticError]`

**Methods and Algorithms:**

1. **`__init__(self) -> None`**: Initializes empty symbol tables and error list.
2. **`analyze(self, ast: ArchitectureNode) -> ArchitectureNode`**:
   - **Algorithm:** Clears all internal dictionaries and `self.errors` for re-entrancy. Executes `_register_components`, `_register_connections`, and `_register_and_validate_flows` sequentially. If `self.errors` is non-empty, raises `SLAErrorCollection(self.errors)`. Returns the unmodified `ast`.
3. **`_register_components(self, components: list[ComponentDefNode]) -> None`**:
   - **Algorithm:** For each component, validates `comp.latency >= 0` (recording an error if negative) and checks uniqueness in `self.components` (recording a duplicate error if already registered, otherwise storing `self.components[comp.name] = comp`).
4. **`_register_connections(self, connections: list[ConnectionDefNode]) -> None`**:
   - **Algorithm:** For each connection, validates `conn.latency >= 0`, checks that both `conn.source` and `conn.target` exist in `self.components`, and checks uniqueness of the directed key `(conn.source, conn.target)` in `self.connections`.
5. **`_register_and_validate_flows(self, flows: list[FlowDefNode]) -> None`**:
   - **Algorithm:** For each flow:
     - Checks uniqueness of `flow.name` in `self.flows`.
     - Validates `flow.contract.max_latency > 0` (reporting coordinates from `flow.contract.line`, `flow.contract.column`).
     - For each step, independently checks `source_exists = step.source in self.components` and `target_exists = step.target in self.components`, logging missing-component errors as needed.
     - **Cascading Error Suppression:** Only checks `(step.source, step.target) in self.connections` when `source_exists and target_exists` is `True`, preventing redundant missing-connection diagnostics when an endpoint is already undeclared.

---

## 7. `sla_flow/engine.py`

Implements the domain simulation model, sequential latency calculation, SLA check, and bottleneck resolution in $O(V + E + F + S)$ time and space.

### Domain Data Structures

- **`TraceItemType(Enum)`**: `COMPONENT = "component"`, `CONNECTION = "connection"`.
- **`TraceItem` (`@dataclass(frozen=True)`)**: `name: str`, `item_type: TraceItemType`, `latency: int`.
- **`ExecutionResult` (`@dataclass(frozen=True)`)**: `flow_name: str`, `total_latency: int`, `max_allowed: int`, `is_sla_met: bool`, `bottleneck: TraceItem`, `trace: list[TraceItem]`.

### `ExecutionEngine`

**Instance State:**
- `components: dict[str, ComponentDefNode]`
- `connections: dict[tuple[str, str], ConnectionDefNode]`
- `flows: dict[str, FlowDefNode]`

**Methods and Algorithms:**

1. **`__init__(self) -> None`**: Initializes empty context maps.
2. **`evaluate(self, ast: ArchitectureNode, flow_name: str) -> ExecutionResult`**: Calls `_build_context(ast)` and returns `_execute_flow(flow_name)`.
3. **`evaluate_all(self, ast: ArchitectureNode) -> list[ExecutionResult]`**: Calls `_build_context(ast)` and returns `[_execute_flow(flow.name) for flow in ast.flows]`, preserving declaration order.
4. **`_build_context(self, ast: ArchitectureNode) -> None`**: Rebuilds `self.components`, `self.connections`, and `self.flows` via dictionary comprehensions for $O(1)$ lookups and full re-entrancy.
5. **`_execute_flow(self, flow_name: str) -> ExecutionResult`**:
   - **Algorithm:**
     1. Guards that `flow_name` exists in `self.flows` and `flow.steps` is non-empty, raising `SLAExecutionError` otherwise.
     2. Initializes `total_latency` with `initial_latency = _get_component_latency(flow.steps[0].source)` and seeds `trace` with the initial `TraceItemType.COMPONENT` entry.
     3. Iterates through every `step` in `flow.steps`: adds `_get_connection_latency(step.source, step.target)` and appends a `TraceItemType.CONNECTION` entry (`"{source} -> {target}"`), then adds `_get_component_latency(step.target)` and appends a `TraceItemType.COMPONENT` entry (`target`).
     4. Computes `is_sla_met = total_latency <= flow.contract.max_latency`.
     5. Resolves `bottleneck = max(trace, key=lambda item: item.latency)`.
     6. Returns the frozen `ExecutionResult`.
6. **`_get_component_latency(self, component_name: str) -> int`**: Defensive lookup returning component latency or raising `SLAExecutionError` if absent.
7. **`_get_connection_latency(self, source: str, target: str) -> int`**: Defensive lookup returning connection latency or raising `SLAExecutionError` if absent.

---

## 8. `sla_flow/pipeline.py`

Orchestrator facade decoupling the multi-stage processing chain from CLI I/O.

### `SLAFlowPipeline`

- **`__init__(self) -> None`**: Instantiates `Lexer`, `Parser`, `SemanticAnalyzer`, and `ExecutionEngine`.
- **`run_source(self, source: str, flow_name: str | None = None) -> list[ExecutionResult]`**:
  - **Algorithm:** Executes `lexer.tokenize(source)` → `parser.parse(tokens)` → `analyzer.analyze(ast)`. If `flow_name is not None`, returns `[engine.evaluate(validated_ast, flow_name)]`; otherwise returns `engine.evaluate_all(validated_ast)`.
- **`run_file(self, file_path: Path, flow_name: str | None = None) -> list[ExecutionResult]`**:
  - **Algorithm:** Reads `file_path.read_text(encoding="utf-8")` with explicit UTF-8 encoding and delegates to `run_source(...)`.

---

## 9. `sla_flow/cli.py` and `sla_flow/__main__.py`

Provides the command-line interface, terminal formatting, stream separation, and process exit codes.

### `ExitCode(IntEnum)`
- `PASS = 0`
- `SLA_VIOLATION = 1`
- `ERROR = 2`

### `ReportFormatter`
- **`PREFIX_MAP`**: Dispatch dictionary mapping `SLALexicalError`, `SLASyntaxError`, `SLASemanticError`, and `SLAExecutionError` to `[LEXICAL ERROR]`, `[SYNTAX ERROR]`, `[SEMANTIC ERROR]`, and `[EXECUTION ERROR]`.
- **`format_flow_result(self, result: ExecutionResult) -> str`**:
  - **Algorithm:** Builds a 60-character header, formats `PASS` or `FAIL` status (including exact excess `total_latency - max_allowed` on violation), formats the bottleneck line, computes dynamic column padding widths (`max_name_len`, `max_lat_width`, `max_cum_width`), and iterates over `result.trace` accumulating a running `cumulative` latency total per step.
- **`format_report(self, results: list[ExecutionResult]) -> str`**: Returns `"No flows declared in architecture."` if `results` is empty; otherwise joins individual flow reports with blank lines.
- **`format_error(self, error: SLAFlowException) -> str`**: If `error` is an `SLAErrorCollection`, maps each nested error through `PREFIX_MAP.get(type(sub_err), "[ERROR]")` and joins with newlines; otherwise prefixes the single error with polymorphic fallback `"[ERROR]"`.
- **`format_file_error(self, file_path: Path, error: Exception) -> str`**: Formats `"[FILE ERROR] Cannot read '{file_path}': {error}"`.

### CLI Functions and Entrypoint

- **`build_parser() -> argparse.ArgumentParser`**: Configures `sla-flow` with a required subparser (`analyze`), positional `file: Path`, and optional `-f`/`--flow: str`.
- **`handle_analyze(args, pipeline, formatter) -> int`**:
  - **Algorithm:** Invokes `pipeline.run_file(args.file, flow_name=args.flow)`. Catches `SLAFlowException` (formatted via `format_error`) and `(OSError, UnicodeDecodeError)` (formatted via `format_file_error`), writing diagnostics strictly to `sys.stderr` and returning `int(ExitCode.ERROR)`. On success, writes `format_report(results)` to `sys.stdout` and returns `int(ExitCode.PASS)` if `not results or all(r.is_sla_met for r in results)`, else `int(ExitCode.SLA_VIOLATION)`.
- **`main(argv: list[str] | None = None) -> int`**: Parses `argv`, instantiates `SLAFlowPipeline` and `ReportFormatter`, dispatches `args.command` via `command_handlers`, and returns an integer exit code without terminating the process directly.
- **`sla_flow/__main__.py`**: Executes `raise SystemExit(main())` when invoked via `python -m sla_flow`.

---

## 10. Automated Verification Suite (`tests/`)

The project includes **57 automated `pytest` tests** across 8 test modules with 100% pass rate:

| Test Module | Tests | Verified Behavior |
| :--- | :---: | :--- |
| `tests/test_tokens.py` | 3 | Token instantiation, `FrozenInstanceError` immutability, complete `TokenType` vocabulary coverage |
| `tests/test_exceptions.py` | 4 | Coordinate formatting, `BaseException.args` population, unified `SLAFlowException` hierarchy, `SLAErrorCollection` raising and formatting |
| `tests/test_ast_nodes.py` | 4 | AST node instantiation, `frozen=True` immutability, `kw_only=True` enforcement, nested `ArchitectureNode` composition |
| `tests/test_lexer.py` | 8 | Empty input, full component tokenization with exact start columns, `15ms` splitting, CRLF/comment handling, arrows, keyword case sensitivity (`SLA`/`max`), underscores in identifiers, multi-error accumulation, re-entrancy |
| `tests/test_parser.py` | 7 | Full valid architecture parsing with coordinate checks, empty input root node, invalid attribute/unit lexeme rejection, empty flow rejection, unclosed brace detection, invalid root token rejection |
| `tests/test_semantic.py` | 6 | Valid AST pass-through, duplicate component/connection/flow rejection, negative latency and non-positive SLA domain enforcement, undeclared endpoints/connections, cascading error suppression, re-entrancy |
| `tests/test_engine.py` | 12 | Canonical `checkout.slaf` exact 127ms/7-item trace/`OrderService` bottleneck, single-step flow, zero-latency elements, exact SLA boundary (`==`), SLA violation, connection bottleneck attribution, multi-flow `evaluate_all`, missing flow error, empty steps guard, unvalidated AST guard, result immutability, re-entrancy |
| `tests/test_cli.py` | 13 | Pipeline `run_source`/`run_file`, PASS/FAIL report formatting, error prefix dispatch and fallback, CLI exit codes `0`/`1`/`2`, `stdout`/`stderr` isolation, `--flow` filtering, empty-flow notice, parametrized lexical/syntax/semantic CLI errors, missing/binary file errors, isolated subprocess execution of `python -m sla_flow analyze examples/checkout.slaf` |