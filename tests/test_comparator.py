from decimal import Decimal
from sla_flow.comparator import ArchitectureComparator, DiffStatus
from sla_flow.engine import Percentile
from sla_flow.pipeline import SLAFlowPipeline


BASE_ARCH = """
node Web {
    provider: "aws"
    service:  "ec2-t3.small"
    replicas: 1
}
node MainDB {
    provider: "aws"
    service:  "rds-postgres-db.t3.micro"
    replicas: 1
}
connection Web -> MainDB { network: "vpc-internal" }

flow ReadOrder {
    contract SLA max 50ms
    contract Budget max 100$/month
    contract Availability min 99.9%
    step Web -> MainDB
}
"""


def run_compare(baseline_src: str, candidate_src: str, percentile: Percentile = Percentile.P95):
    pipeline = SLAFlowPipeline()
    base_bundle = pipeline.analyze_source(baseline_src, percentile=percentile)
    cand_bundle = pipeline.analyze_source(candidate_src, percentile=percentile)
    return ArchitectureComparator().compare(base_bundle, cand_bundle)


def test_comparator_identical_architectures_are_unchanged() -> None:
    report = run_compare(BASE_ARCH, BASE_ARCH)

    assert report.delta_total_cost == Decimal("0.00")
    assert report.delta_critical_findings == 0
    assert report.delta_warning_findings == 0
    assert report.is_regression is False
    assert all(n.status == DiffStatus.UNCHANGED for n in report.node_diffs)
    assert all(f.status == DiffStatus.UNCHANGED for f in report.flows)
    assert report.flows[0].delta_latency == 0
    assert report.flows[0].bottleneck_shifted is False


def test_comparator_same_bottleneck_node_lower_latency_is_modified() -> None:
    upgraded_db = BASE_ARCH.replace("rds-postgres-db.t3.micro", "rds-postgres-db.t3.small")
    report = run_compare(BASE_ARCH, upgraded_db)

    flow = report.flows[0]
    assert flow.status == DiffStatus.MODIFIED
    assert flow.bottleneck_shifted is False
    assert flow.baseline_bottleneck is not None and flow.baseline_bottleneck.name == "MainDB"
    assert flow.candidate_bottleneck is not None and flow.candidate_bottleneck.name == "MainDB"
    assert flow.baseline_latency == 66
    assert flow.candidate_latency == 49
    assert flow.delta_latency == -17
    assert flow.delta_latency_p95 == -17
    assert report.delta_total_cost == Decimal("13.14")


def test_comparator_added_and_removed_nodes_and_flows() -> None:
    baseline = """
    node Web   { provider: "aws" service: "ec2-t3.small" replicas: 2 }
    node OldDB { provider: "aws" service: "rds-postgres-db.t3.micro" replicas: 2 }
    connection Web -> OldDB { network: "vpc-internal" }

    flow LegacyFlow {
        contract SLA max 100ms
        step Web -> OldDB
    }
    """
    candidate = """
    node Web   { provider: "aws" service: "ec2-t3.small" replicas: 2 }
    node NewDB { provider: "aws" service: "rds-postgres-db.t3.small" replicas: 2 }
    node Cache { provider: "aws" service: "elasticache-redis-cache.t3.micro" replicas: 2 }
    connection Web -> Cache { network: "vpc-internal" }
    connection Web -> NewDB { network: "vpc-internal" }

    flow ModernFlow {
        contract SLA max 100ms
        cached step Web -> Cache -> NewDB { cache_hit: 0.90 }
    }
    """
    report = run_compare(baseline, candidate)

    nodes_by_name = {n.node_name: n for n in report.node_diffs}
    assert nodes_by_name["Web"].status == DiffStatus.UNCHANGED
    assert nodes_by_name["OldDB"].status == DiffStatus.REMOVED
    assert nodes_by_name["OldDB"].delta_cost == Decimal("-26.28")
    assert nodes_by_name["Cache"].status == DiffStatus.ADDED
    assert nodes_by_name["Cache"].baseline_cost == Decimal("0.00")
    assert nodes_by_name["Cache"].delta_cost == Decimal("24.82")
    assert nodes_by_name["NewDB"].status == DiffStatus.ADDED

    flows_by_name = {f.flow_name: f for f in report.flows}
    assert flows_by_name["LegacyFlow"].status == DiffStatus.REMOVED
    assert flows_by_name["LegacyFlow"].candidate_latency is None
    assert flows_by_name["ModernFlow"].status == DiffStatus.ADDED
    assert flows_by_name["ModernFlow"].baseline_latency is None


def test_comparator_ha_scaling_caching_bottleneck_shift_and_improvement() -> None:
    ha_cached = """
    node Web {
        provider: "aws"
        service:  "ec2-t3.small"
        replicas: 2
    }
    node Cache {
        provider: "aws"
        service:  "elasticache-redis-cache.t3.micro"
        replicas: 2
    }
    node MainDB {
        provider: "aws"
        service:  "rds-postgres-db.t3.micro"
        replicas: 2
    }
    connection Web -> Cache  { network: "vpc-internal" }
    connection Web -> MainDB { network: "vpc-internal" }

    flow ReadOrder {
        contract SLA max 50ms
        contract Budget max 100$/month
        contract Availability min 99.9%
        cached step Web -> Cache -> MainDB { cache_hit: 0.90 }
    }
    """
    report = run_compare(BASE_ARCH, ha_cached)

    flow = report.flows[0]
    assert flow.baseline_compliant is False
    assert flow.candidate_compliant is True
    assert flow.compliance_improved is True
    assert flow.compliance_regressed is False
    assert flow.bottleneck_shifted is True
    assert flow.baseline_bottleneck is not None and flow.baseline_bottleneck.name == "MainDB"
    assert flow.candidate_bottleneck is not None and flow.candidate_bottleneck.name == "Web"
    assert flow.delta_latency is not None and flow.delta_latency < 0
    assert flow.delta_availability_pct is not None and flow.delta_availability_pct > Decimal("0")
    assert flow.delta_downtime_minutes is not None and flow.delta_downtime_minutes < Decimal("0")
    assert report.delta_critical_findings == -2
    assert report.is_regression is False


def test_comparator_detects_compliance_and_critical_audit_regressions() -> None:
    good_base = """
    node Web { provider: "aws" service: "ec2-t3.small" replicas: 2 }
    node DB  { provider: "aws" service: "rds-postgres-db.t3.small" replicas: 2 port: 5432 }
    connection Web -> DB { network: "vpc-internal" }
    flow Read {
        contract SLA max 60ms
        step Web -> DB
    }
    """
    regressed_cand = """
    node Web { provider: "aws" service: "ec2-t3.small" replicas: 2 }
    node DB  { provider: "aws" service: "rds-postgres-db.t3.micro" replicas: 2 port: 5432 }
    connection Web -> DB { network: "public-to-vpc" }
    flow Read {
        contract SLA max 60ms
        step Web -> DB
    }
    """
    report = run_compare(good_base, regressed_cand)

    assert report.is_regression is True
    assert report.delta_critical_findings == 1
    assert report.flows[0].compliance_regressed is True