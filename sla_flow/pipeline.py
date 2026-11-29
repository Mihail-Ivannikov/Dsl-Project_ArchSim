from pathlib import Path
from sla_flow.lexer import Lexer
from sla_flow.parser import Parser
from sla_flow.semantic import SemanticAnalyzer
from sla_flow.engine import ExecutionEngine, ExecutionResult


class SLAFlowPipeline:
    def __init__(self) -> None:
        self.lexer = Lexer()
        self.parser = Parser()
        self.analyzer = SemanticAnalyzer()
        self.engine = ExecutionEngine()

    def run_source(self, source: str, flow_name: str | None = None) -> list[ExecutionResult]:
        """
        Execute the full compilation and analysis pipeline on raw DSL source text.

        Args:
            source (str): Raw SLA-Flow DSL source text.
            flow_name (str | None): Optional target flow name; evaluates all flows if None.

        Returns:
            list[ExecutionResult]: Evaluation results for the targeted or all declared flows.

        Raises:
            SLAFlowException: If lexical, syntax, semantic, or execution errors occur.
        """
        tokens = self.lexer.tokenize(source)
        ast = self.parser.parse(tokens)
        validated_ast = self.analyzer.analyze(ast)

        if flow_name is not None:
            return [self.engine.evaluate(validated_ast, flow_name)]

        return self.engine.evaluate_all(validated_ast)

    def run_file(self, file_path: Path, flow_name: str | None = None) -> list[ExecutionResult]:
        """
        Read a UTF-8 SLA-Flow source file and execute the analysis pipeline.

        Args:
            file_path (Path): Path to the .slaf source file.
            flow_name (str | None): Optional target flow name; evaluates all flows if None.

        Returns:
            list[ExecutionResult]: Evaluation results for the targeted or all declared flows.

        Raises:
            OSError: If the file cannot be read or does not exist.
            UnicodeDecodeError: If the file is not valid UTF-8 text.
            SLAFlowException: If lexical, syntax, semantic, or execution errors occur.
        """
        content = file_path.read_text(encoding="utf-8")
        return self.run_source(content, flow_name=flow_name)