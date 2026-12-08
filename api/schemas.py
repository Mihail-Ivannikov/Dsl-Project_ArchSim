from typing import Literal
from pydantic import BaseModel, Field



class AnalyzeRequest(BaseModel):
    source: str
    flow: str | None = None
    percentile: Literal["p50", "p95"] = "p95"


class TraceItemSchema(BaseModel):
    name: str
    item_type: Literal["component", "connection"]
    latency: int


class CostBreakdownItemSchema(BaseModel):
    node_name: str
    provider: str
    service: str
    base_cost: float
    storage_gb: int
    storage_cost: float
    total_cost: float
    is_override: bool
    replicas: int = 1
    request_cost: float = 0.0
    egress_cost: float = 0.0


class CostSummarySchema(BaseModel):
    total_monthly_cost: float
    most_expensive_node: CostBreakdownItemSchema | None
    items: list[CostBreakdownItemSchema]
    total_request_cost: float = 0.0
    total_egress_cost: float = 0.0


class FlowResultSchema(BaseModel):
    flow_name: str
    total_latency: int
    total_latency_p50: int
    total_latency_p95: int
    evaluated_percentile: Literal["p50", "p95"]
    max_allowed: int | None
    is_sla_met: bool | None
    total_monthly_cost: float
    max_budget: float | None
    is_budget_met: bool | None
    is_compliant: bool
    bottleneck: TraceItemSchema
    trace: list[TraceItemSchema]
    cold_miss_latency_p50: int = 0
    cold_miss_latency_p95: int = 0
    async_lag_ms: int = 0
    availability_pct: float = 100.0
    min_availability_pct: float | None = None
    is_availability_met: bool | None = None
    downtime_minutes_per_month: float = 0.0
    traffic_millions: float = 0.0


class GraphPositionSchema(BaseModel):
    x: float
    y: float


class GraphNodeDataSchema(BaseModel):
    label: str
    kind: Literal["node", "component"]
    provider: str
    service: str
    category: str
    icon: str
    runtime: str | None
    port: int | None = None
    replicas: int = 1
    availability_pct: float = 99.9
    specs: str
    storage_gb: int
    monthly_cost: float
    is_cost_override: bool
    latency_p50: int
    latency_p95: int
    is_active_in_flow: bool
    is_bottleneck: bool


class GraphNodeSchema(BaseModel):
    id: str
    type: str
    position: GraphPositionSchema
    data: GraphNodeDataSchema


class GraphEdgeDataSchema(BaseModel):
    network: str | None
    latency_ms: int
    is_active_in_flow: bool
    is_bottleneck: bool
    is_async: bool = False
    is_cached: bool = False


class GraphEdgeSchema(BaseModel):
    id: str
    source: str
    target: str
    type: str
    animated: bool
    data: GraphEdgeDataSchema


class GraphPayloadSchema(BaseModel):
    nodes: list[GraphNodeSchema]
    edges: list[GraphEdgeSchema]


class LintFindingSchema(BaseModel):
    rule_id: str
    severity: Literal["info", "warning", "critical"]
    message: str
    remediation: str
    line: int
    column: int
    target: str


class AnalyzeResponse(BaseModel):
    percentile: Literal["p50", "p95"]
    is_compliant: bool
    active_flow: str | None
    cost: CostSummarySchema
    flows: list[FlowResultSchema]
    graph: GraphPayloadSchema
    findings: list[LintFindingSchema] = Field(default_factory=list)


class DiagnosticItem(BaseModel):
    stage: Literal["lexical", "syntax", "semantic", "execution", "catalog", "unknown"]
    message: str
    line: int | None = None
    column: int | None = None


class ErrorResponse(BaseModel):
    detail: str
    diagnostics: list[DiagnosticItem]


class ServiceProfileSchema(BaseModel):
    category: str
    icon: str
    monthly_base_cost: float
    storage_cost_per_gb: float
    cost_per_million_requests: float
    base_latency_p50: int
    base_latency_p95: int
    specs: str
    availability_pct: float = 99.9


class NetworkProfileSchema(BaseModel):
    latency_ms: int
    description: str
    egress_cost_per_gb: float = 0.0


class CatalogResponse(BaseModel):
    providers: dict[str, dict[str, ServiceProfileSchema]]
    networks: dict[str, NetworkProfileSchema]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str




DiffStatusLiteral = Literal["added", "removed", "modified", "unchanged"]


class CompareRequest(BaseModel):
    baseline_source: str
    candidate_source: str
    flow: str | None = None
    percentile: Literal["p50", "p95"] = "p95"


class NodeCostDiffSchema(BaseModel):
    node_name: str
    status: DiffStatusLiteral
    provider: str
    service: str
    baseline_cost: float
    candidate_cost: float
    delta_cost: float
    baseline_replicas: int
    candidate_replicas: int
    delta_replicas: int
    is_override: bool


class FlowComparisonSchema(BaseModel):
    flow_name: str
    status: DiffStatusLiteral
    baseline_latency: int | None
    candidate_latency: int | None
    delta_latency: int | None
    baseline_latency_p50: int | None
    candidate_latency_p50: int | None
    delta_latency_p50: int | None
    baseline_latency_p95: int | None
    candidate_latency_p95: int | None
    delta_latency_p95: int | None
    baseline_cold_miss_p95: int | None
    candidate_cold_miss_p95: int | None
    delta_cold_miss_p95: int | None
    baseline_availability_pct: float | None
    candidate_availability_pct: float | None
    delta_availability_pct: float | None
    baseline_downtime_minutes: float | None
    candidate_downtime_minutes: float | None
    delta_downtime_minutes: float | None
    baseline_bottleneck: TraceItemSchema | None
    candidate_bottleneck: TraceItemSchema | None
    bottleneck_shifted: bool
    baseline_compliant: bool | None
    candidate_compliant: bool | None
    compliance_improved: bool
    compliance_regressed: bool


class CompareResponse(BaseModel):
    percentile: Literal["p50", "p95"]
    baseline_total_cost: float
    candidate_total_cost: float
    delta_total_cost: float
    baseline_critical_findings: int
    candidate_critical_findings: int
    delta_critical_findings: int
    baseline_warning_findings: int
    candidate_warning_findings: int
    delta_warning_findings: int
    is_regression: bool
    flows: list[FlowComparisonSchema]
    node_diffs: list[NodeCostDiffSchema]

ExportFormatLiteral = Literal["adr", "compose", "prometheus", "terraform", "k8s"]


class ExportRequest(BaseModel):
    source: str
    format: ExportFormatLiteral
    flow: str | None = None
    percentile: Literal["p50", "p95"] = "p95"


class ExportResponse(BaseModel):
    format: ExportFormatLiteral
    filename: str
    content_type: str
    content: str