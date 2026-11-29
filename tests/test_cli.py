import subprocess
import sys
from pathlib import Path
import pytest
from sla_flow.cli import ExitCode, ReportFormatter, main
from sla_flow.engine import ExecutionResult, TraceItem, TraceItemType
from sla_flow.exceptions import (
    SLAErrorCollection,
    SLAExecutionError,
    SLAFlowException,
    SLALexicalError,
    SLASemanticError,
    SLASyntaxError
)
from sla_flow.pipeline import SLAFlowPipeline


CANONICAL_SOURCE = """
component APIGateway { latency: 15ms }
component Auth { latency: 35ms }
component OrderService { latency: 40ms }
component PostgresDB { latency: 10ms }

connection APIGateway -> Auth { latency: 10ms }
connection APIGateway -> OrderService { latency: 12ms }
connection OrderService -> PostgresDB { latency: 5ms }

flow CheckoutProcess {
    contract SLA max 150ms
    step APIGateway -> Auth
    step APIGateway -> OrderService
    step OrderService -> PostgresDB
}
"""

MIXED_FLOWS_SOURCE = """
component Web { latency: 10ms }
component Cache { latency: 2ms }
component DB { latency: 80ms }

connection Web -> Cache { latency: 1ms }
connection Web -> DB { latency: 5ms }

flow FastRead {
    contract SLA max 20ms
    step Web -> Cache
}

flow SlowRead {
    contract SLA max 50ms
    step Web -> DB
}
"""


def test_pipeline_run_source_all_and_filtered() -> None:
    pipeline = SLAFlowPipeline()

    all_results = pipeline.run_source(MIXED_FLOWS_SOURCE)
    assert len(all_results) == 2
    assert all_results[0].flow_name == "FastRead"
    assert all_results[1].flow_name == "SlowRead"

    single_results = pipeline.run_source(MIXED_FLOWS_SOURCE, flow_name="FastRead")
    assert len(single_results) == 1
    assert single_results[0].total_latency == 13
    assert single_results[0].is_sla_met is True


def test_pipeline_run_file(tmp_path: Path) -> None:
    slaf_file = tmp_path / "arch.slaf"
    slaf_file.write_text(CANONICAL_SOURCE, encoding="utf-8")

    pipeline = SLAFlowPipeline()
    results = pipeline.run_file(slaf_file)

    assert len(results) == 1
    assert results[0].total_latency == 127
    assert results[0].is_sla_met is True


def test_formatter_pass_and_fail_reports() -> None:
    formatter = ReportFormatter()

    pass_res = ExecutionResult(
        flow_name="PassFlow",
        total_latency=30,
        max_allowed=50,
        is_sla_met=True,
        bottleneck=TraceItem(name="B", item_type=TraceItemType.COMPONENT, latency=15),
        trace=[
            TraceItem(name="A", item_type=TraceItemType.COMPONENT, latency=10),
            TraceItem(name="A -> B", item_type=TraceItemType.CONNECTION, latency=5),
            TraceItem(name="B", item_type=TraceItemType.COMPONENT, latency=15),
        ]
    )
    pass_output = formatter.format_flow_result(pass_res)
    assert "Flow: PassFlow" in pass_output
    assert "Status     : PASS (30ms / 50ms max)" in pass_output
    assert "Bottleneck : B [component] (15ms)" in pass_output
    assert "cumulative: 10ms" in pass_output
    assert "cumulative: 15ms" in pass_output
    assert "cumulative: 30ms" in pass_output

    fail_res = ExecutionResult(
        flow_name="FailFlow",
        total_latency=165,
        max_allowed=150,
        is_sla_met=False,
        bottleneck=TraceItem(name="A -> B", item_type=TraceItemType.CONNECTION, latency=100),
        trace=[
            TraceItem(name="A", item_type=TraceItemType.COMPONENT, latency=30),
            TraceItem(name="A -> B", item_type=TraceItemType.CONNECTION, latency=100),
            TraceItem(name="B", item_type=TraceItemType.COMPONENT, latency=35),
        ]
    )
    fail_output = formatter.format_flow_result(fail_res)
    assert "Status     : FAIL (165ms / 150ms max, exceeded by 15ms)" in fail_output
    assert "Bottleneck : A -> B [connection] (100ms)" in fail_output


def test_formatter_error_prefixes_and_fallback() -> None:
    formatter = ReportFormatter()

    lex = SLALexicalError("Bad char", 1, 2)
    syn = SLASyntaxError("Missing brace", 2, 3)
    sem = SLASemanticError("Unknown component", 3, 4)
    exe = SLAExecutionError("Flow not found")
    generic = SLAFlowException("Generic failure")

    assert formatter.format_error(lex).startswith("[LEXICAL ERROR]")
    assert formatter.format_error(syn).startswith("[SYNTAX ERROR]")
    assert formatter.format_error(sem).startswith("[SEMANTIC ERROR]")
    assert formatter.format_error(exe).startswith("[EXECUTION ERROR]")
    assert formatter.format_error(generic) == "[ERROR] Generic failure"

    collection = SLAErrorCollection([lex, sem])
    formatted_collection = formatter.format_error(collection)
    assert "[LEXICAL ERROR] Line 1, column 2: Bad char" in formatted_collection
    assert "[SEMANTIC ERROR] Line 3, column 4: Unknown component" in formatted_collection


def test_cli_analyze_pass(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    slaf_file = tmp_path / "checkout.slaf"
    slaf_file.write_text(CANONICAL_SOURCE, encoding="utf-8")

    exit_code = main(["analyze", str(slaf_file)])
    captured = capsys.readouterr()

    assert exit_code == ExitCode.PASS
    assert captured.err == ""
    assert "Flow: CheckoutProcess" in captured.out
    assert "PASS (127ms / 150ms max)" in captured.out
    assert "OrderService [component] (40ms)" in captured.out


def test_cli_analyze_mixed_flows_and_filter(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    slaf_file = tmp_path / "mixed.slaf"
    slaf_file.write_text(MIXED_FLOWS_SOURCE, encoding="utf-8")

    exit_code_all = main(["analyze", str(slaf_file)])
    captured_all = capsys.readouterr()

    assert exit_code_all == ExitCode.SLA_VIOLATION
    assert captured_all.err == ""
    assert "Flow: FastRead" in captured_all.out
    assert "Flow: SlowRead" in captured_all.out
    assert "FAIL (95ms / 50ms max, exceeded by 45ms)" in captured_all.out

    exit_code_fast = main(["analyze", str(slaf_file), "--flow", "FastRead"])
    captured_fast = capsys.readouterr()

    assert exit_code_fast == ExitCode.PASS
    assert captured_fast.err == ""
    assert "Flow: FastRead" in captured_fast.out
    assert "Flow: SlowRead" not in captured_fast.out


def test_cli_analyze_zero_flows(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    slaf_file = tmp_path / "empty_flows.slaf"
    slaf_file.write_text("component Web { latency: 10ms }", encoding="utf-8")

    exit_code = main(["analyze", str(slaf_file)])
    captured = capsys.readouterr()

    assert exit_code == ExitCode.PASS
    assert captured.err == ""
    assert "No flows declared in architecture." in captured.out


@pytest.mark.parametrize(
    "bad_source, expected_prefix",
    [
        ("component Web $ { latency: 10ms }", "[LEXICAL ERROR]"),
        ("component Web { banana: 10ms }", "[SYNTAX ERROR]"),
        ("connection Ghost -> DB { latency: 5ms }", "[SEMANTIC ERROR]"),
    ]
)
def test_cli_compilation_errors(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    bad_source: str,
    expected_prefix: str
) -> None:
    slaf_file = tmp_path / "invalid.slaf"
    slaf_file.write_text(bad_source, encoding="utf-8")

    exit_code = main(["analyze", str(slaf_file)])
    captured = capsys.readouterr()

    assert exit_code == ExitCode.ERROR
    assert captured.out == ""
    assert expected_prefix in captured.err


def test_cli_non_existent_flow_flag(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    slaf_file = tmp_path / "checkout.slaf"
    slaf_file.write_text(CANONICAL_SOURCE, encoding="utf-8")

    exit_code = main(["analyze", str(slaf_file), "--flow", "UnknownFlow"])
    captured = capsys.readouterr()

    assert exit_code == ExitCode.ERROR
    assert captured.out == ""
    assert "[EXECUTION ERROR]" in captured.err
    assert "UnknownFlow" in captured.err


def test_cli_file_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    missing_file = tmp_path / "does_not_exist.slaf"
    exit_code_missing = main(["analyze", str(missing_file)])
    captured_missing = capsys.readouterr()

    assert exit_code_missing == ExitCode.ERROR
    assert captured_missing.out == ""
    assert "[FILE ERROR]" in captured_missing.err

    invalid_utf8 = tmp_path / "binary.slaf"
    invalid_utf8.write_bytes(b"\xff\xfe\x00\x01")
    exit_code_bin = main(["analyze", str(invalid_utf8)])
    captured_bin = capsys.readouterr()

    assert exit_code_bin == ExitCode.ERROR
    assert captured_bin.out == ""
    assert "[FILE ERROR]" in captured_bin.err


def test_cli_end_to_end_subprocess() -> None:
    project_root = Path(__file__).resolve().parent.parent
    example_file = project_root / "examples" / "checkout.slaf"

    proc = subprocess.run(
        [sys.executable, "-m", "sla_flow", "analyze", str(example_file)],
        cwd=str(project_root),
        capture_output=True,
        text=True,
        check=False
    )

    assert proc.returncode == ExitCode.PASS
    assert proc.stderr == ""
    assert "Flow: CheckoutProcess" in proc.stdout
    assert "PASS (127ms / 150ms max)" in proc.stdout
    assert "OrderService [component] (40ms)" in proc.stdout