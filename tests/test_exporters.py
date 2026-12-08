from pathlib import Path
from sla_flow.exporters import ArchitectureExporter, ExportFormat
from sla_flow.pipeline import SLAFlowPipeline


PROJECT_ROOT = Path(__file__).resolve().parent.parent

FULL_V3_SOURCE = """
node APIGateway {
    provider: "aws"
    service:  "api-gateway-http"
    port:     443
}
node BackendService {
    provider: "aws"
    service:  "ec2-t3.small"
    runtime:  "docker-nestjs"
    port:     3000
    replicas: 2
}
node Cache {
    provider: "aws"
    service:  "elasticache-redis-cache.t3.micro"
    port:     6379
}
node MainDB {
    provider: "aws"
    service:  "rds-postgres-db.t3.micro"
    port:     5432
    storage:  50GB
}
node MediaStorage {
    provider: "aws"
    service:  "s3-standard"
    storage:  200GB
}
node OrderQueue {
    provider: "aws"
    service:  "sqs-standard"
}
node EmailWorker {
    provider: "aws"
    service:  "ec2-t3.small"
    runtime:  "docker-python"
    port:     8000
}

connection APIGateway -> BackendService   { network: "public-to-vpc" }
connection BackendService -> BackendService { latency: 1ms }
connection BackendService -> Cache        { network: "vpc-internal" }
connection BackendService -> MainDB       { network: "vpc-internal" }
connection BackendService -> MediaStorage { network: "aws-backbone" }
connection BackendService -> OrderQueue   { network: "queue-async-handoff" }
connection OrderQueue -> EmailWorker      { network: "queue-async-handoff" }

flow CheckoutProcess {
    contract SLA max 150ms
    contract Budget max 150$/month
    contract Availability min 99.9%
    traffic: 10M/month

    step APIGateway -> BackendService { payload: 16KB }
    step BackendService -> Cache
    step BackendService -> MainDB
    step BackendService -> OrderQueue
    async step OrderQueue -> EmailWorker
}
"""


def test_exporter_adr_contains_mermaid_async_bottleneck_scorecard_bom_and_findings() -> None:
    bundle = SLAFlowPipeline().analyze_source(FULL_V3_SOURCE)
    artifact = ArchitectureExporter().export(bundle, ExportFormat.ADR)

    assert artifact.format_ == ExportFormat.ADR
    assert artifact.filename == "architecture-decision-record.md"
    assert artifact.content_type == "text/markdown"
    assert "# Architecture Decision Record" in artifact.content
    assert "Proposed — Action Required" in artifact.content
    assert "```mermaid" in artifact.content
    assert "flowchart LR" in artifact.content
    assert 'MainDB["MainDB<br/>rds-postgres-db.t3.micro :5432<br/>$18.89/mo"]' in artifact.content
    assert "OrderQueue -.->|4ms · queue-async-handoff · async| EmailWorker" in artifact.content
    assert "classDef bottleneck" in artifact.content
    assert "class MainDB bottleneck" in artifact.content
    assert "## Flow Performance & Reliability Scorecard" in artifact.content
    assert "## Cloud Bill of Materials (BOM)" in artifact.content
    assert "## Architecture Audit Findings" in artifact.content
    assert "ARCH-002" in artifact.content


def test_exporter_compose_services_ports_replicas_depends_on_and_empty_guard() -> None:
    bundle = SLAFlowPipeline().analyze_source(FULL_V3_SOURCE)
    artifact = ArchitectureExporter().export(bundle, ExportFormat.COMPOSE)

    assert artifact.filename == "docker-compose.generated.yml"
    assert "STARTER SCAFFOLDING ONLY" in artifact.content
    assert "  backend-service:" in artifact.content
    assert "    image: node:20-alpine" in artifact.content
    assert '      - "3000:3000"' in artifact.content
    assert "      replicas: 2" in artifact.content
    assert "      - cache" in artifact.content
    assert "      - main-db" in artifact.content
    assert "  main-db:\n    image: postgres:16-alpine" in artifact.content
    assert "  cache:\n    image: redis:7-alpine" in artifact.content
    assert "  email-worker:\n    image: python:3.12-slim" in artifact.content
    assert "# Managed cloud service omitted from local Compose: MediaStorage" in artifact.content

    # Self-loop BackendService -> BackendService must NOT appear inside backend-service depends_on
    backend_section = artifact.content.split("  backend-service:")[1].split("  cache:")[0]
    assert "- backend-service" not in backend_section

    managed_only = 'node Bucket { provider: "aws" service: "s3-standard" storage: 10GB }'
    empty_bundle = SLAFlowPipeline().analyze_source(managed_only)
    empty_compose = ArchitectureExporter().export(empty_bundle, ExportFormat.COMPOSE)
    assert "services: {}" in empty_compose.content


def test_exporter_prometheus_exact_decimal_thresholds_and_empty_guard() -> None:
    bundle = SLAFlowPipeline().analyze_source(FULL_V3_SOURCE)
    artifact = ArchitectureExporter().export(bundle, ExportFormat.PROMETHEUS)

    assert artifact.filename == "prometheus-rules.yml"
    assert "alert: ArchSimCheckoutProcessLatencyWarning" in artifact.content
    assert "> 0.12" in artifact.content
    assert "alert: ArchSimCheckoutProcessLatencyCritical" in artifact.content
    assert "> 0.15" in artifact.content
    assert "0.1500000" not in artifact.content
    assert "alert: ArchSimCheckoutProcessAvailabilityBurn" in artifact.content
    assert "> 0.001" in artifact.content
    assert "1E-3" not in artifact.content

    budget_only = """
    node Web { cost: 10$/month }
    node DB  { cost: 20$/month }
    connection Web -> DB { latency: 2ms }
    flow CostOnly {
        contract Budget max 50$/month
        step Web -> DB
    }
    """
    empty_prom = ArchitectureExporter().export(
        SLAFlowPipeline().analyze_source(budget_only),
        ExportFormat.PROMETHEUS,
    )
    assert "groups: []" in empty_prom.content


def test_exporter_terraform_disclaimer_multicloud_and_custom_nodes() -> None:
    multicloud_source = """
    node AppAWS {
        provider: "aws"
        service:  "ec2-t3.small"
        replicas: 2
    }
    node DB_Azure {
        provider: "azure"
        service:  "azure-sql-basic"
        storage:  40GB
    }
    node RunGCP {
        provider: "gcp"
        service:  "cloud-run"
    }
    node StripeAPI {
        provider: "saas"
        service:  "stripe-payments"
        cost:     25$/month
    }
    """
    bundle = SLAFlowPipeline().analyze_source(multicloud_source)
    artifact = ArchitectureExporter().export(bundle, ExportFormat.TERRAFORM)

    assert artifact.filename == "main.tf"
    assert "STARTER SKELETON / SCAFFOLDING ONLY" in artifact.content
    assert "VPC networking" in artifact.content
    assert "IAM roles/policies" in artifact.content
    assert 'provider "aws"' in artifact.content
    assert 'provider "azurerm"' in artifact.content
    assert 'provider "google"' in artifact.content
    assert 'resource "aws_instance" "app_aws"' in artifact.content
    assert "count = 2" in artifact.content
    assert 'resource "azurerm_mssql_database" "db_azure"' in artifact.content
    assert 'resource "google_cloud_run_v2_service" "run_gcp"' in artifact.content
    assert "# Custom / external node 'StripeAPI'" in artifact.content

    aws_only = SLAFlowPipeline().analyze_source('node Web { provider: "aws" service: "ec2-t3.small" }')
    aws_tf = ArchitectureExporter().export(aws_only, ExportFormat.TERRAFORM)
    assert 'provider "aws"' in aws_tf.content
    assert 'provider "azurerm"' not in aws_tf.content
    assert 'provider "google"' not in aws_tf.content


def test_exporter_k8s_disclaimer_rfc1123_workloads_and_empty_guard() -> None:
    source = """
    node Core_API_V2 {
        provider: "aws"
        service:  "ec2-t3.small"
        runtime:  "docker-fastapi"
        port:     8000
        replicas: 3
    }
    """
    bundle = SLAFlowPipeline().analyze_source(source)
    artifact = ArchitectureExporter().export(bundle, ExportFormat.K8S)

    assert artifact.filename == "k8s-manifests.yml"
    assert "STARTER SKELETON / SCAFFOLDING ONLY" in artifact.content
    assert "Ingress TLS" in artifact.content
    assert "kind: Deployment" in artifact.content
    assert "kind: Service" in artifact.content
    assert "name: core-api-v2" in artifact.content
    assert "replicas: 3" in artifact.content
    assert "image: python:3.12-slim" in artifact.content
    assert "containerPort: 8000" in artifact.content
    assert "type: ClusterIP" in artifact.content

    storage_only = SLAFlowPipeline().analyze_source('node S3 { provider: "aws" service: "s3-standard" }')
    empty_k8s = ArchitectureExporter().export(storage_only, ExportFormat.K8S)
    assert "No Kubernetes workload nodes declared" in empty_k8s.content


def test_github_actions_pr_gate_workflow_exists_and_valid() -> None:
    workflow_path = PROJECT_ROOT / ".github" / "workflows" / "archsim-check.yml"
    assert workflow_path.exists()
    content = workflow_path.read_text(encoding="utf-8")

    assert "sla_flow analyze" in content
    assert "--strict" in content
    assert "sla_flow export" in content
    assert "--format adr" in content
    assert "GITHUB_STEP_SUMMARY" in content
    assert "sla_flow compare" in content