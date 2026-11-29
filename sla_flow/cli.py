import argparse
import sys
from enum import IntEnum
from pathlib import Path
from sla_flow.engine import ExecutionResult
from sla_flow.exceptions import (
    SLAErrorCollection,
    SLAExecutionError,
    SLAFlowException,
    SLALexicalError,
    SLASemanticError,
    SLASyntaxError
)
from sla_flow.pipeline import SLAFlowPipeline


class ExitCode(IntEnum):
    PASS = 0
    SLA_VIOLATION = 1
    ERROR = 2


class ReportFormatter:
    PREFIX_MAP: dict[type[SLAFlowException], str] = {
        SLALexicalError: "[LEXICAL ERROR]",
        SLASyntaxError: "[SYNTAX ERROR]",
        SLASemanticError: "[SEMANTIC ERROR]",
        SLAExecutionError: "[EXECUTION ERROR]",
    }

    def format_flow_result(self, result: ExecutionResult) -> str:
        """
        Format a single flow execution result into a readable terminal report block.

        Args:
            result (ExecutionResult): Computed execution metrics and trace for a flow.

        Returns:
            str: Formatted multi-line report string for the flow.
        """
        divider = "=" * 60

        if result.is_sla_met:
            status_line = f"Status     : PASS ({result.total_latency}ms / {result.max_allowed}ms max)"
        else:
            exceeded = result.total_latency - result.max_allowed
            status_line = (
                f"Status     : FAIL ({result.total_latency}ms / {result.max_allowed}ms max, "
                f"exceeded by {exceeded}ms)"
            )

        bottleneck_line = (
            f"Bottleneck : {result.bottleneck.name} "
            f"[{result.bottleneck.item_type.value}] ({result.bottleneck.latency}ms)"
        )

        lines = [
            divider,
            f"Flow: {result.flow_name}",
            divider,
            status_line,
            bottleneck_line,
            "",
            "Execution Trace:"
        ]

        max_name_len = max((len(item.name) for item in result.trace), default=1)
        max_lat_width = len(str(max((item.latency for item in result.trace), default=0)))
        max_cum_width = len(str(result.total_latency))

        cumulative = 0
        for idx, item in enumerate(result.trace, start=1):
            cumulative += item.latency
            type_tag = f"[{item.item_type.value:<10}]"
            lines.append(
                f"  {idx}. {type_tag} {item.name:<{max_name_len}}  "
                f"{item.latency:>{max_lat_width}}ms (cumulative: {cumulative:>{max_cum_width}}ms)"
            )

        return "\n".join(lines)

    def format_report(self, results: list[ExecutionResult]) -> str:
        """
        Format a list of flow execution results into a complete terminal report.

        Args:
            results (list[ExecutionResult]): List of evaluated flow results.

        Returns:
            str: Complete formatted report or an empty-architecture notice.
        """
        if not results:
            return "No flows declared in architecture."

        return "\n\n".join(self.format_flow_result(result) for result in results)

    def format_error(self, error: SLAFlowException) -> str:
        """
        Format a single SLA-Flow exception or error collection with stage prefixes.

        Args:
            error (SLAFlowException): The raised domain exception or error collection.

        Returns:
            str: Prefixed human-readable error message(s).
        """
        if isinstance(error, SLAErrorCollection):
            formatted_errors = [
                f"{self.PREFIX_MAP.get(type(sub_err), '[ERROR]')} {sub_err}"
                for sub_err in error.errors
            ]
            return "\n".join(formatted_errors)

        prefix = self.PREFIX_MAP.get(type(error), "[ERROR]")
        return f"{prefix} {error}"

    def format_file_error(self, file_path: Path, error: Exception) -> str:
        """
        Format a file I/O or decoding failure message.

        Args:
            file_path (Path): Path to the file that failed to load.
            error (Exception): The underlying I/O or encoding exception.

        Returns:
            str: Prefixed file error message.
        """
        return f"[FILE ERROR] Cannot read '{file_path}': {error}"


def build_parser() -> argparse.ArgumentParser:
    """
    Construct the CLI argument parser for SLA-Flow commands.

    Returns:
        argparse.ArgumentParser: Configured argument parser with subcommands.
    """
    parser = argparse.ArgumentParser(
        prog="sla-flow",
        description="Static software architecture modeling and SLA latency analysis tool."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Analyze an SLA-Flow (.slaf) architecture file."
    )
    analyze_parser.add_argument(
        "file",
        type=Path,
        help="Path to the .slaf architecture file."
    )
    analyze_parser.add_argument(
        "-f",
        "--flow",
        type=str,
        default=None,
        help="Optional name of a specific flow to evaluate."
    )

    return parser


def handle_analyze(
    args: argparse.Namespace,
    pipeline: SLAFlowPipeline,
    formatter: ReportFormatter
) -> int:
    """
    Execute the 'analyze' subcommand, writing output to stdout or errors to stderr.

    Args:
        args (argparse.Namespace): Parsed CLI arguments containing 'file' and 'flow'.
        pipeline (SLAFlowPipeline): Orchestrator instance for running the analysis.
        formatter (ReportFormatter): Formatter instance for terminal output.

    Returns:
        int: Process exit code matching ExitCode contract (0, 1, or 2).
    """
    try:
        results = pipeline.run_file(args.file, flow_name=args.flow)
    except SLAFlowException as err:
        print(formatter.format_error(err), file=sys.stderr)
        return int(ExitCode.ERROR)
    except (OSError, UnicodeDecodeError) as err:
        print(formatter.format_file_error(args.file, err), file=sys.stderr)
        return int(ExitCode.ERROR)

    print(formatter.format_report(results), file=sys.stdout)

    if not results or all(result.is_sla_met for result in results):
        return int(ExitCode.PASS)

    return int(ExitCode.SLA_VIOLATION)


def main(argv: list[str] | None = None) -> int:
    """
    Run the SLA-Flow CLI entry point and return an integer process exit code.

    Args:
        argv (list[str] | None): Optional list of CLI arguments; defaults to sys.argv[1:].

    Returns:
        int: Exit code (0 = pass, 1 = SLA violation, 2 = error).
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    pipeline = SLAFlowPipeline()
    formatter = ReportFormatter()

    command_handlers = {
        "analyze": handle_analyze,
    }

    handler = command_handlers.get(args.command)
    if handler is None:
        print(f"[ERROR] Unknown command '{args.command}'.", file=sys.stderr)
        return int(ExitCode.ERROR)

    return handler(args, pipeline, formatter)