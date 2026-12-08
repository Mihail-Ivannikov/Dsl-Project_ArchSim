import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
import pytest
from sla_flow.cli import ExitCode, ReportFormatter, main
from sla_flow.cost_engine import CostBreakdownItem, CostResult
from sla_flow.engine import ExecutionResult, Percentile, TraceItem, TraceItemType
from sla_flow.exceptions import (
    SLACatalogError,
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

ECOMMERCE_CLOUD_SOURCE = """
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

connection APIGateway -> BackendService   { network: "public-to-vpc" }
connection BackendService -> Cache        { network: "vpc-internal" }
connection BackendService -> MainDB       { network: "vpc-internal" }
connection BackendService -> MediaStorage { network: "aws-backbone" }

flow CheckoutProcess {
    contract SLA max 150ms
    contract Budget max 80$/month

    step APIGateway -> BackendService
    step BackendService -> Cache
    step BackendService -> MainDB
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


def test_pipeline_analyze_source_and_file_bundle(tmp_path: Path) -> None:
    slaf_file = tmp_path / "ecommerce.slaf"
    slaf_file.write_text(ECOMMERCE_CLOUD_SOURCE, encoding="utf-8")

    pipeline = SLAFlowPipeline()
    bundle_p95 = pipeline.analyze_file(slaf_file, percentile=Percentile.P95)

    assert bundle_p95.percentile == Percentile.P95
    assert bundle_p95.is_compliant is True
    assert bundle_p95.cost_result.total_monthly_cost == Decimal("51.08")
    assert bundle_p95.results[0].total_latency == 128

    bundle_p50 = pipeline.analyze_source(ECOMMERCE_CLOUD_SOURCE, percentile=Percentile.P50)
    assert bundle_p50.results[0].total_latency == 64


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


def test_formatter_budget_only_and_dual_contract_and_bom() -> None:
    formatter = ReportFormatter()

    budget_fail_res = ExecutionResult(
        flow_name="CostAudit",
        total_latency=66,
        max_allowed=None,
        is_sla_met=None,
        bottleneck=TraceItem(name="DB", item_type=TraceItemType.COMPONENT, latency=45),
        trace=[TraceItem(name="DB", item_type=TraceItemType.COMPONENT, latency=66)],
        total_latency_p50=20,
        total_latency_p95=66,
        evaluated_percentile=Percentile.P95,
        total_monthly_cost=Decimal("95.00"),
        max_budget=Decimal("80.00"),
        is_budget_met=False
    )
    output = formatter.format_flow_result(budget_fail_res)
    assert "Status     : N/A (No SLA contract, 66ms p95)" in output
    assert "Budget     : FAIL ($95.00 / $80.00 max, exceeded by $15.00)" in output
    assert "Percentile : p95 (p50: 20ms, p95: 66ms)" in output

    item = CostBreakdownItem(
        node_name="MainDB",
        provider="aws",
        service="rds-postgres-db.t3.micro",
        base_cost=Decimal("13.14"),
        storage_gb=50,
        storage_cost=Decimal("5.75"),
        total_cost=Decimal("18.89"),
        is_override=False
    )
    bom_text = formatter.format_bom(
        CostResult(total_monthly_cost=Decimal("18.89"), items=[item], most_expensive_node=item)
    )
    assert "Bill of Materials (Monthly Cloud Cost)" in bom_text
    assert "Total Monthly Cost: $18.89/month" in bom_text
    assert "Top Cost Driver   : MainDB ($18.89/month)" in bom_text


def test_formatter_error_prefixes_and_fallback() -> None:
    formatter = ReportFormatter()

    lex = SLALexicalError("Bad char", 1, 2)
    syn = SLASyntaxError("Missing brace", 2, 3)
    sem = SLASemanticError("Unknown component", 3, 4)
    exe = SLAExecutionError("Flow not found")
    cat = SLACatalogError("Invalid catalog")
    generic = SLAFlowException("Generic failure")

    assert formatter.format_error(lex).startswith("[LEXICAL ERROR]")
    assert formatter.format_error(syn).startswith("[SYNTAX ERROR]")
    assert formatter.format_error(sem).startswith("[SEMANTIC ERROR]")
    assert formatter.format_error(exe).startswith("[EXECUTION ERROR]")
    assert formatter.format_error(cat).startswith("[CATALOG ERROR]")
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

    cloud_inventory = tmp_path / "cloud_inventory.slaf"
    cloud_inventory.write_text('node Web { provider: "aws" service: "ec2-t3.small" }', encoding="utf-8")

    exit_code_cloud = main(["analyze", str(cloud_inventory)])
    captured_cloud = capsys.readouterr()
    assert exit_code_cloud == ExitCode.PASS
    assert "No flows declared in architecture." in captured_cloud.out
    assert "Total Monthly Cost: $15.18/month" in captured_cloud.out


def test_cli_analyze_ecommerce_cloud_and_percentile_flag(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str]
) -> None:
    slaf_file = tmp_path / "ecommerce.slaf"
    slaf_file.write_text(ECOMMERCE_CLOUD_SOURCE, encoding="utf-8")

    exit_p95 = main(["analyze", str(slaf_file)])
    out_p95 = capsys.readouterr()
    assert exit_p95 == ExitCode.PASS
    assert out_p95.err == ""
    assert "Status     : PASS (128ms / 150ms max)" in out_p95.out
    assert "Budget     : PASS ($51.08 / $80.00 max)" in out_p95.out
    assert "Bottleneck : MainDB [component] (45ms)" in out_p95.out
    assert "Total Monthly Cost: $51.08/month" in out_p95.out

    exit_p50 = main(["analyze", str(slaf_file), "--percentile", "p50"])
    out_p50 = capsys.readouterr()
    assert exit_p50 == ExitCode.PASS
    assert "Status     : PASS (64ms / 150ms max)" in out_p50.out
    assert "Bottleneck : APIGateway -> BackendService [connection] (25ms)" in out_p50.out


def test_cli_budget_violation_exits_with_violation_code(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str]
) -> None:
    over_budget = ECOMMERCE_CLOUD_SOURCE.replace("max 80$/month", "max 40$/month")
    slaf_file = tmp_path / "over_budget.slaf"
    slaf_file.write_text(over_budget, encoding="utf-8")

    exit_code = main(["analyze", str(slaf_file)])
    captured = capsys.readouterr()

    assert exit_code == ExitCode.SLA_VIOLATION
    assert captured.err == ""
    assert "Status     : PASS (128ms / 150ms max)" in captured.out
    assert "Budget     : FAIL ($51.08 / $40.00 max, exceeded by $11.08)" in captured.out


def test_cli_json_output_format_pass_fail_and_zero_flows(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str]
) -> None:
    slaf_file = tmp_path / "ecommerce.slaf"
    slaf_file.write_text(ECOMMERCE_CLOUD_SOURCE, encoding="utf-8")

    exit_code = main(["analyze", str(slaf_file), "--json"])
    captured = capsys.readouterr()

    assert exit_code == ExitCode.PASS
    assert captured.err == ""
    data = json.loads(captured.out)
    assert data["percentile"] == "p95"
    assert data["is_compliant"] is True
    assert data["cost"]["total_monthly_cost"] == 51.08
    assert len(data["cost"]["items"]) == 5
    assert data["flows"][0]["total_latency"] == 128
    assert data["flows"][0]["bottleneck"]["name"] == "MainDB"
    assert len(data["graph"]["nodes"]) == 5
    assert len(data["graph"]["edges"]) == 4

    zero_flow_file = tmp_path / "zero.slaf"
    zero_flow_file.write_text('node Web { provider: "aws" service: "ec2-t3.small" }', encoding="utf-8")
    exit_zero = main(["analyze", str(zero_flow_file), "--json"])
    captured_zero = capsys.readouterr()
    assert exit_zero == ExitCode.PASS
    zero_data = json.loads(captured_zero.out)
    assert zero_data["flows"] == []
    assert zero_data["is_compliant"] is True
    assert zero_data["graph"]["nodes"][0]["data"]["is_active_in_flow"] is False


@pytest.mark.parametrize(
    "bad_source, expected_prefix",
    [
        ("component Web # { latency: 10ms }", "[LEXICAL ERROR]"),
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

    proc_v1 = subprocess.run(
        [sys.executable, "-m", "sla_flow", "analyze", str(project_root / "examples" / "checkout.slaf")],
        cwd=str(project_root),
        capture_output=True,
        text=True,
        check=False
    )
    assert proc_v1.returncode == ExitCode.PASS
    assert proc_v1.stderr == ""
    assert "Flow: CheckoutProcess" in proc_v1.stdout
    assert "PASS (127ms / 150ms max)" in proc_v1.stdout
    assert "OrderService [component] (40ms)" in proc_v1.stdout

    proc_v2 = subprocess.run(
        [sys.executable, "-m", "sla_flow", "analyze", str(project_root / "examples" / "ecommerce-cloud.slaf")],
        cwd=str(project_root),
        capture_output=True,
        text=True,
        check=False
    )
    assert proc_v2.returncode == ExitCode.PASS
    assert proc_v2.stderr == ""
    assert "PASS (128ms / 150ms max)" in proc_v2.stdout
    assert "Budget     : PASS ($51.08 / $80.00 max)" in proc_v2.stdout
    assert "Total Monthly Cost: $51.08/month" in proc_v2.stdout

def test_cli_strict_flag_fails_on_critical_linter_findings(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str]
) -> None:
    slaf_file = tmp_path / "spof.slaf"
    slaf_file.write_text(ECOMMERCE_CLOUD_SOURCE, encoding="utf-8")

    # Without --strict: contracts pass -> exit 0, audit findings still displayed
    exit_normal = main(["analyze", str(slaf_file)])
    out_normal = capsys.readouterr()
    assert exit_normal == ExitCode.PASS
    assert "Architecture Audit Findings" in out_normal.out
    assert "ARCH-002" in out_normal.out

    # With --strict: CRITICAL SPOF findings cause exit 2
    exit_strict = main(["analyze", str(slaf_file), "--strict"])
    out_strict = capsys.readouterr()
    assert exit_strict == ExitCode.ERROR
    assert "ARCH-002" in out_strict.out

    # JSON output includes structured findings list
    exit_json = main(["analyze", str(slaf_file), "--json"])
    out_json = capsys.readouterr()
    assert exit_json == ExitCode.PASS
    payload = json.loads(out_json.out)
    assert len(payload["findings"]) >= 1
    assert payload["findings"][0]["rule_id"] == "ARCH-002"

def test_cli_compare_pass_regression_strict_and_json(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str]
) -> None:
    base_src = """
    node Web { provider: "aws" service: "ec2-t3.small" replicas: 1 }
    node DB  { provider: "aws" service: "rds-postgres-db.t3.micro" replicas: 1 }
    connection Web -> DB { network: "vpc-internal" }
    flow Read {
        contract SLA max 100ms
        step Web -> DB
    }
    """
    improved_src = """
    node Web { provider: "aws" service: "ec2-t3.small" replicas: 2 }
    node DB  { provider: "aws" service: "rds-postgres-db.t3.small" replicas: 2 }
    connection Web -> DB { network: "vpc-internal" }
    flow Read {
        contract SLA max 100ms
        step Web -> DB
    }
    """
    regressed_src = base_src.replace("vpc-internal", "cross-region")

    base_file = tmp_path / "base.slaf"
    imp_file = tmp_path / "improved.slaf"
    reg_file = tmp_path / "regressed.slaf"
    bad_file = tmp_path / "broken.slaf"

    base_file.write_text(base_src, encoding="utf-8")
    imp_file.write_text(improved_src, encoding="utf-8")
    reg_file.write_text(regressed_src, encoding="utf-8")
    bad_file.write_text("node Broken { banana: 10ms }", encoding="utf-8")

    # Improved HA candidate -> PASS (0) even with --strict
    exit_imp = main(["compare", str(base_file), str(imp_file), "--strict"])
    out_imp = capsys.readouterr()
    assert exit_imp == ExitCode.PASS
    assert "Architecture What-If Comparison" in out_imp.out
    assert "-17ms" in out_imp.out

    # Regressed candidate -> SLA_VIOLATION (1)
    exit_reg = main(["compare", str(base_file), str(reg_file)])
    out_reg = capsys.readouterr()
    assert exit_reg == ExitCode.SLA_VIOLATION
    assert "REGRESSION DETECTED" in out_reg.out

    # Candidate with SPOF + --strict -> ERROR (2)
    exit_strict = main(["compare", str(base_file), str(base_file), "--strict"])
    capsys.readouterr()
    assert exit_strict == ExitCode.ERROR

    # JSON export
    exit_json = main(["compare", str(base_file), str(imp_file), "--json"])
    out_json = capsys.readouterr()
    assert exit_json == ExitCode.PASS
    data = json.loads(out_json.out)
    assert data["is_regression"] is False
    assert data["flows"][0]["delta_latency"] == -17
    assert data["delta_critical_findings"] == -2

    # Syntax error in candidate -> ERROR (2) on stderr
    exit_bad = main(["compare", str(base_file), str(bad_file)])
    out_bad = capsys.readouterr()
    assert exit_bad == ExitCode.ERROR
    assert "[CANDIDATE]" in out_bad.err

@pytest.mark.parametrize(
    "fmt, expected_snippet",
    [
        ("adr", "```mermaid"),
        ("compose", "services:"),
        ("prometheus", "ArchSimCheckoutProcessLatencyWarning"),
        ("terraform", "STARTER SKELETON / SCAFFOLDING ONLY"),
        ("k8s", "kind: Deployment"),
    ]
)
def test_cli_export_stdout_all_formats(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    fmt: str,
    expected_snippet: str
) -> None:
    slaf_file = tmp_path / "ecommerce.slaf"
    slaf_file.write_text(ECOMMERCE_CLOUD_SOURCE, encoding="utf-8")

    exit_code = main(["export", str(slaf_file), "--format", fmt])
    captured = capsys.readouterr()

    assert exit_code == ExitCode.PASS
    assert captured.err == ""
    assert expected_snippet in captured.out


def test_cli_export_to_file_and_error_guards(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str]
) -> None:
    slaf_file = tmp_path / "ecommerce.slaf"
    slaf_file.write_text(ECOMMERCE_CLOUD_SOURCE, encoding="utf-8")
    out_file = tmp_path / "artifacts" / "adr.md"

    exit_ok = main(["export", str(slaf_file), "--format", "adr", "-o", str(out_file)])
    captured_ok = capsys.readouterr()
    assert exit_ok == ExitCode.PASS
    assert captured_ok.err == ""
    assert out_file.exists()
    assert "# Architecture Decision Record" in out_file.read_text(encoding="utf-8")

    # Passing an existing directory as -o triggers OSError -> exit 2 with [FILE ERROR]
    exit_io_err = main(["export", str(slaf_file), "--format", "adr", "-o", str(tmp_path)])
    captured_io = capsys.readouterr()
    assert exit_io_err == ExitCode.ERROR
    assert "[FILE ERROR]" in captured_io.err

    # Invalid DSL -> exit 2
    bad_file = tmp_path / "bad.slaf"
    bad_file.write_text("node Broken { banana: 10ms }", encoding="utf-8")
    exit_bad = main(["export", str(bad_file), "--format", "terraform"])
    captured_bad = capsys.readouterr()
    assert exit_bad == ExitCode.ERROR
    assert "[SYNTAX ERROR]" in captured_bad.err