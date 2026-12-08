from sla_flow.linter import ArchitectureLinter, LintSeverity
from sla_flow.pipeline import SLAFlowPipeline


def run_lint(source: str):
    bundle = SLAFlowPipeline().analyze_source(source)
    return bundle.findings


def test_linter_arch_001_orphaned_paid_resource() -> None:
    source = """
    node ActiveApp {
        provider: "aws"
        service:  "ec2-t3.small"
        replicas: 2
    }
    node ActiveDB {
        provider: "aws"
        service:  "rds-postgres-db.t3.micro"
        replicas: 2
    }
    node UnusedPaidDB {
        provider: "aws"
        service:  "rds-postgres-db.t3.micro"
    }
    node UnusedFreeGW {
        provider: "aws"
        service:  "api-gateway-http"
    }

    connection ActiveApp -> ActiveDB { network: "vpc-internal" }

    flow Read {
        contract SLA max 100ms
        step ActiveApp -> ActiveDB
    }
    """
    findings = run_lint(source)
    arch001 = [f for f in findings if f.rule_id == "ARCH-001"]

    assert len(arch001) == 1
    assert arch001[0].severity == LintSeverity.WARNING
    assert arch001[0].target == "UnusedPaidDB"
    assert "$13.14/month" in arch001[0].message


def test_linter_arch_002_spof_and_managed_legacy_exclusions() -> None:
    source = """
    node Gateway {
        provider: "aws"
        service:  "api-gateway-http"
    }
    node AppSingle {
        provider: "aws"
        service:  "ec2-t3.small"
        replicas: 1
    }
    node AppHA {
        provider: "aws"
        service:  "ec2-t3.small"
        replicas: 2
    }
    node LambdaFn {
        provider: "aws"
        service:  "lambda-standard"
    }
    node Queue {
        provider: "aws"
        service:  "sqs-standard"
    }
    node AsyncWorker {
        provider: "aws"
        service:  "ec2-t3.small"
        replicas: 1
    }
    component LegacyComp { latency: 10ms }

    connection Gateway -> AppSingle     { network: "public-to-vpc" }
    connection AppSingle -> AppHA       { network: "vpc-internal" }
    connection AppHA -> LambdaFn        { network: "aws-backbone" }
    connection LambdaFn -> LegacyComp   { latency: 2ms }
    connection AppHA -> Queue           { network: "queue-async-handoff" }
    connection Queue -> AsyncWorker     { network: "queue-async-handoff" }

    flow SyncAndAsync {
        contract SLA max 300ms
        step Gateway -> AppSingle
        step AppSingle -> AppHA
        step AppHA -> LambdaFn
        step LambdaFn -> LegacyComp
        step AppHA -> Queue
        async step Queue -> AsyncWorker
    }
    """
    findings = run_lint(source)
    arch002 = [f for f in findings if f.rule_id == "ARCH-002"]

    assert len(arch002) == 1
    assert arch002[0].severity == LintSeverity.CRITICAL
    assert arch002[0].target == "AppSingle"


def test_linter_arch_003_sensitive_port_exposure() -> None:
    exposed_source = """
    node Gateway {
        provider: "aws"
        service:  "api-gateway-http"
        port:     443
    }
    node MainDB {
        provider: "aws"
        service:  "rds-postgres-db.t3.micro"
        replicas: 2
        port:     5432
    }
    connection Gateway -> MainDB { network: "public-to-vpc" }
    flow DirectDB {
        contract SLA max 150ms
        step Gateway -> MainDB
    }
    """
    findings = run_lint(exposed_source)
    arch003 = [f for f in findings if f.rule_id == "ARCH-003"]

    assert len(arch003) == 1
    assert arch003[0].severity == LintSeverity.CRITICAL
    assert arch003[0].target == "Gateway -> MainDB"
    assert "5432" in arch003[0].message
    assert "PostgreSQL" in arch003[0].message

    private_source = exposed_source.replace("public-to-vpc", "vpc-internal")
    private_findings = [f for f in run_lint(private_source) if f.rule_id == "ARCH-003"]
    assert private_findings == []


def test_linter_arch_004_retry_storm_and_nested_vs_hub_and_spoke() -> None:
    nested_and_retry_source = """
    node A { cost: 10$/month replicas: 2 latency: 5ms }
    node B { cost: 10$/month replicas: 2 latency: 20ms }
    node C { cost: 10$/month replicas: 2 latency: 20ms }

    connection A -> B { latency: 5ms }
    connection B -> C { latency: 5ms }

    flow NestedChain {
        contract SLA max 200ms
        step A -> B { timeout: 60ms retries: 2 }
        step B -> C { timeout: 80ms }
    }
    """
    findings = run_lint(nested_and_retry_source)
    arch004 = [f for f in findings if f.rule_id == "ARCH-004"]

    assert len(arch004) == 2
    messages = [f.message for f in arch004]
    assert any("worst-case p95 duration (75ms with 2 retries)" in m for m in messages)
    assert any("Timeout inversion: upstream 'A -> B' (60ms) <= downstream 'B -> C' (80ms)" in m for m in messages)

    hub_and_spoke_source = """
    node GW    { cost: 10$/month replicas: 2 latency: 5ms }
    node Auth  { cost: 10$/month replicas: 2 latency: 10ms }
    node Order { cost: 10$/month replicas: 2 latency: 20ms }

    connection GW -> Auth  { latency: 5ms }
    connection GW -> Order { latency: 5ms }

    flow HubSpoke {
        contract SLA max 200ms
        step GW -> Auth  { timeout: 30ms }
        step GW -> Order { timeout: 100ms }
    }
    """
    hub_arch004 = [f for f in run_lint(hub_and_spoke_source) if f.rule_id == "ARCH-004"]
    assert hub_arch004 == []


def test_linter_arch_005_multihop_cross_region_including_parallel() -> None:
    source = """
    node GW      { provider: "aws" service: "api-gateway-http" }
    node AppUS   { provider: "aws" service: "ec2-t3.small" replicas: 2 }
    node AppEU   { provider: "aws" service: "ec2-t3.small" replicas: 2 }
    node CacheUS { provider: "aws" service: "elasticache-redis-cache.t3.micro" replicas: 2 }

    connection GW -> AppUS      { network: "cross-region" }
    connection AppUS -> AppEU   { network: "cross-region" }
    connection AppUS -> CacheUS { network: "vpc-internal" }

    flow GlobalSync {
        contract SLA max 400ms
        step GW -> AppUS
        parallel {
            branch { step AppUS -> AppEU }
            branch { step AppUS -> CacheUS }
        }
    }
    """
    findings = run_lint(source)
    arch005 = [f for f in findings if f.rule_id == "ARCH-005"]

    assert len(arch005) == 1
    assert arch005[0].severity == LintSeverity.WARNING
    assert arch005[0].target == "GlobalSync"
    assert "2 synchronous cross-region WAN hops" in arch005[0].message


def test_linter_arch_006_high_traffic_uncached_db_including_parallel() -> None:
    uncached_source = """
    node GW    { provider: "aws" service: "api-gateway-http" }
    node App   { provider: "aws" service: "ec2-t3.small" replicas: 2 }
    node Cache { provider: "aws" service: "elasticache-redis-cache.t3.micro" replicas: 2 }
    node DB    { provider: "aws" service: "rds-postgres-db.t3.micro" replicas: 2 }

    connection GW -> App    { network: "public-to-vpc" }
    connection App -> Cache { network: "vpc-internal" }
    connection App -> DB    { network: "vpc-internal" }

    flow HotRead {
        contract SLA max 200ms
        traffic: 15M/month
        step GW -> App
        parallel {
            branch { step App -> Cache }
            branch { step App -> DB }
        }
    }
    """
    findings = run_lint(uncached_source)
    arch006 = [f for f in findings if f.rule_id == "ARCH-006"]

    assert len(arch006) == 1
    assert arch006[0].severity == LintSeverity.WARNING
    assert arch006[0].target == "App -> DB"

    cached_source = uncached_source.replace(
        "parallel {\n            branch { step App -> Cache }\n            branch { step App -> DB }\n        }",
        "cached step App -> Cache -> DB { cache_hit: 0.90 }"
    )
    assert [f for f in run_lint(cached_source) if f.rule_id == "ARCH-006"] == []


def test_linter_deterministic_severity_ordering() -> None:
    source = """
    node GW     { provider: "aws" service: "api-gateway-http" }
    node App    { provider: "aws" service: "ec2-t3.small" replicas: 1 }
    node MainDB { provider: "aws" service: "rds-postgres-db.t3.micro" replicas: 1 port: 5432 }
    node Orphan { provider: "aws" service: "ec2-t3.small" }

    connection GW -> App    { network: "public-to-vpc" }
    connection App -> MainDB { network: "public-to-vpc" }

    flow Checkout {
        contract SLA max 300ms
        traffic: 20M/month
        step GW -> App
        step App -> MainDB
    }
    """
    findings = run_lint(source)

    severities = [f.severity for f in findings]
    critical_indices = [i for i, s in enumerate(severities) if s == LintSeverity.CRITICAL]
    warning_indices = [i for i, s in enumerate(severities) if s == LintSeverity.WARNING]

    assert critical_indices and warning_indices
    assert max(critical_indices) < min(warning_indices)
    rule_ids = [f.rule_id for f in findings]
    assert "ARCH-001" in rule_ids
    assert "ARCH-002" in rule_ids
    assert "ARCH-003" in rule_ids
    assert "ARCH-006" in rule_ids
    assert isinstance(ArchitectureLinter(), ArchitectureLinter)