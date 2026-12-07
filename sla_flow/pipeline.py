from dataclasses import dataclass, field
from pathlib import Path
from sla_flow.ast_nodes import ArchitectureNode
from sla_flow.catalog import CloudCatalog
from sla_flow.cost_engine import CostEngine, CostResult
from sla_flow.engine import ExecutionEngine, ExecutionResult, Percentile
from sla_flow.lexer import Lexer
from sla_flow.linter import ArchitectureLinter, LintFinding
from sla_flow.parser import Parser
from sla_flow.semantic import SemanticAnalyzer


@dataclass(frozen=True)
class AnalysisBundle:
    ast: ArchitectureNode
    results: list[ExecutionResult]
    cost_result: CostResult
    percentile: Percentile
    findings: list[LintFinding] = field(default_factory=list)

    @property
    def is_compliant(self) -> bool:
        """
        Determine whether all evaluated flows satisfy every declared contract.

        Returns:
            bool: True if no flows were evaluated or all flows passed SLA, Budget, and Availability contracts.
        """
        return all(result.is_compliant for result in self.results) if self.results else True


class SLAFlowPipeline:
    def __init__(self, catalog: CloudCatalog | None = None) -> None:
        self.catalog = catalog if catalog is not None else CloudCatalog.default()
        self.lexer = Lexer()
        self.parser = Parser()
        self.analyzer = SemanticAnalyzer(catalog=self.catalog)
        self.cost_engine = CostEngine(catalog=self.catalog)
        self.engine = ExecutionEngine(catalog=self.catalog, cost_engine=self.cost_engine)
        self.linter = ArchitectureLinter(catalog=self.catalog)

    def analyze_source(
        self,
        source: str,
        flow_name: str | None = None,
        percentile: Percentile = Percentile.P95
    ) -> AnalysisBundle:
        """
        Execute the full compilation, cost, latency, availability, and linter pipeline on raw DSL text.

        Args:
            source (str): Raw SLA-Flow DSL source text.
            flow_name (str | None): Optional target flow name; evaluates all flows if None.
            percentile (Percentile): Latency percentile used for SLA evaluation.

        Returns:
            AnalysisBundle: Validated AST, flow results, cost breakdown, percentile, and lint findings.

        Raises:
            SLAFlowException: If lexical, syntax, semantic, or execution errors occur.
        """
        tokens = self.lexer.tokenize(source)
        ast = self.parser.parse(tokens)
        validated_ast = self.analyzer.analyze(ast)

        if flow_name is not None:
            results = [self.engine.evaluate(validated_ast, flow_name, percentile=percentile)]
        else:
            results = self.engine.evaluate_all(validated_ast, percentile=percentile)

        if results and results[0].cost_breakdown:
            cost_result = CostResult(
                total_monthly_cost=results[0].total_monthly_cost,
                items=results[0].cost_breakdown,
                most_expensive_node=max(results[0].cost_breakdown, key=lambda item: item.total_cost)
            )
        else:
            cost_result = self.cost_engine.calculate(validated_ast)

        findings = self.linter.lint(validated_ast, cost_result, results)

        return AnalysisBundle(
            ast=validated_ast,
            results=results,
            cost_result=cost_result,
            percentile=percentile,
            findings=findings,
        )

    def analyze_file(
        self,
        file_path: Path,
        flow_name: str | None = None,
        percentile: Percentile = Percentile.P95
    ) -> AnalysisBundle:
        """
        Read a UTF-8 SLA-Flow source file and return a complete AnalysisBundle.

        Args:
            file_path (Path): Path to the .slaf source file.
            flow_name (str | None): Optional target flow name; evaluates all flows if None.
            percentile (Percentile): Latency percentile used for SLA evaluation.

        Returns:
            AnalysisBundle: Validated AST, flow results, cost breakdown, percentile, and lint findings.

        Raises:
            OSError: If the file cannot be read or does not exist.
            UnicodeDecodeError: If the file is not valid UTF-8 text.
            SLAFlowException: If lexical, syntax, semantic, or execution errors occur.
        """
        content = file_path.read_text(encoding="utf-8")
        return self.analyze_source(content, flow_name=flow_name, percentile=percentile)

    def run_source(
        self,
        source: str,
        flow_name: str | None = None,
        percentile: Percentile = Percentile.P95
    ) -> list[ExecutionResult]:
        """
        Execute the pipeline on raw DSL source text and return flow execution results.

        Args:
            source (str): Raw SLA-Flow DSL source text.
            flow_name (str | None): Optional target flow name; evaluates all flows if None.
            percentile (Percentile): Latency percentile used for SLA evaluation.

        Returns:
            list[ExecutionResult]: Evaluation results for the targeted or all declared flows.

        Raises:
            SLAFlowException: If lexical, syntax, semantic, or execution errors occur.
        """
        return self.analyze_source(source, flow_name=flow_name, percentile=percentile).results

    def run_file(
        self,
        file_path: Path,
        flow_name: str | None = None,
        percentile: Percentile = Percentile.P95
    ) -> list[ExecutionResult]:
        """
        Read a UTF-8 SLA-Flow source file and return flow execution results.

        Args:
            file_path (Path): Path to the .slaf source file.
            flow_name (str | None): Optional target flow name; evaluates all flows if None.
            percentile (Percentile): Latency percentile used for SLA evaluation.

        Returns:
            list[ExecutionResult]: Evaluation results for the targeted or all declared flows.

        Raises:
            OSError: If the file cannot be read or does not exist.
            UnicodeDecodeError: If the file is not valid UTF-8 text.
            SLAFlowException: If lexical, syntax, semantic, or execution errors occur.
        """
        return self.analyze_file(file_path, flow_name=flow_name, percentile=percentile).results