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