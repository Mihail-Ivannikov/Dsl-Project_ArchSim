export type Percentile = "p50" | "p95";
export type LayoutDirection = "LR" | "TB";
export type DiagnosticStage =
  | "lexical"
  | "syntax"
  | "semantic"
  | "execution"
  | "catalog"
  | "unknown";

export interface AnalyzeRequest {
  source: string;
  flow?: string | null;
  percentile: Percentile;
}

export interface TraceItem {
  name: string;
  item_type: "component" | "connection";
  latency: number;
}

export interface CostBreakdownItem {
  node_name: string;
  provider: string;
  service: string;
  base_cost: number;
  storage_gb: number;
  storage_cost: number;
  total_cost: number;
  is_override: boolean;
  replicas: number;
  request_cost: number;
  egress_cost: number;
}

export interface CostSummary {
  total_monthly_cost: number;
  most_expensive_node: CostBreakdownItem | null;
  items: CostBreakdownItem[];
  total_request_cost: number;
  total_egress_cost: number;
}

export interface FlowResult {
  flow_name: string;
  total_latency: number;
  total_latency_p50: number;
  total_latency_p95: number;
  evaluated_percentile: Percentile;
  max_allowed: number | null;
  is_sla_met: boolean | null;
  total_monthly_cost: number;
  max_budget: number | null;
  is_budget_met: boolean | null;
  is_compliant: boolean;
  bottleneck: TraceItem;
  trace: TraceItem[];
  cold_miss_latency_p50: number;
  cold_miss_latency_p95: number;
  async_lag_ms: number;
  availability_pct: number;
  min_availability_pct: number | null;
  is_availability_met: boolean | null;
  downtime_minutes_per_month: number;
  traffic_millions: number;
}

export interface GraphPosition {
  x: number;
  y: number;
}

export interface GraphNodeData {
  label: string;
  kind: "node" | "component";
  provider: string;
  service: string;
  category: string;
  icon: string;
  runtime: string | null;
  port?: number | null;
  replicas?: number;
  availability_pct?: number;
  specs: string;
  storage_gb: number;
  monthly_cost: number;
  is_cost_override: boolean;
  latency_p50: number;
  latency_p95: number;
  is_active_in_flow: boolean;
  is_bottleneck: boolean;
}

export type LintSeverity = "info" | "warning" | "critical";

export interface LintFinding {
  rule_id: string;
  severity: LintSeverity;
  message: string;
  remediation: string;
  line: number;
  column: number;
  target: string;
}

export interface GraphNodePayload {
  id: string;
  type: string;
  position: GraphPosition;
  data: GraphNodeData;
}

export interface GraphEdgeData {
  network: string | null;
  latency_ms: number;
  is_active_in_flow: boolean;
  is_bottleneck: boolean;
  is_async?: boolean;
  is_cached?: boolean;
}

export interface GraphEdgePayload {
  id: string;
  source: string;
  target: string;
  type: string;
  animated: boolean;
  data: GraphEdgeData;
}

export interface GraphPayload {
  nodes: GraphNodePayload[];
  edges: GraphEdgePayload[];
}

export interface AnalyzeResponse {
  percentile: Percentile;
  is_compliant: boolean;
  active_flow: string | null;
  cost: CostSummary;
  flows: FlowResult[];
  graph: GraphPayload;
  findings?: LintFinding[];
}

export interface DiagnosticItem {
  stage: DiagnosticStage;
  message: string;
  line: number | null;
  column: number | null;
}

export interface ErrorResponse {
  detail: string;
  diagnostics: DiagnosticItem[];
}

export interface ServiceProfile {
  category: string;
  icon: string;
  monthly_base_cost: number;
  storage_cost_per_gb: number;
  cost_per_million_requests: number;
  base_latency_p50: number;
  base_latency_p95: number;
  specs: string;
  availability_pct: number;
}

export interface NetworkProfile {
  latency_ms: number;
  description: string;
  egress_cost_per_gb: number;
}

export interface CatalogResponse {
  providers: Record<string, Record<string, ServiceProfile>>;
  networks: Record<string, NetworkProfile>;
}

export interface HealthResponse {
  status: "ok";
  version: string;
}

export interface SavedProject {
  id: string;
  name: string;
  source: string;
  updatedAt: string;
}

export type DiffStatus = "added" | "removed" | "modified" | "unchanged";

export interface CompareRequest {
  baseline_source: string;
  candidate_source: string;
  flow?: string | null;
  percentile: Percentile;
}

export interface NodeCostDiff {
  node_name: string;
  status: DiffStatus;
  provider: string;
  service: string;
  baseline_cost: number;
  candidate_cost: number;
  delta_cost: number;
  baseline_replicas: number;
  candidate_replicas: number;
  delta_replicas: number;
  is_override: boolean;
}

export interface FlowComparisonItem {
  flow_name: string;
  status: DiffStatus;
  baseline_latency: number | null;
  candidate_latency: number | null;
  delta_latency: number | null;
  baseline_latency_p50: number | null;
  candidate_latency_p50: number | null;
  delta_latency_p50: number | null;
  baseline_latency_p95: number | null;
  candidate_latency_p95: number | null;
  delta_latency_p95: number | null;
  baseline_cold_miss_p95: number | null;
  candidate_cold_miss_p95: number | null;
  delta_cold_miss_p95: number | null;
  baseline_availability_pct: number | null;
  candidate_availability_pct: number | null;
  delta_availability_pct: number | null;
  baseline_downtime_minutes: number | null;
  candidate_downtime_minutes: number | null;
  delta_downtime_minutes: number | null;
  baseline_bottleneck: TraceItem | null;
  candidate_bottleneck: TraceItem | null;
  bottleneck_shifted: boolean;
  baseline_compliant: boolean | null;
  candidate_compliant: boolean | null;
  compliance_improved: boolean;
  compliance_regressed: boolean;
}

export interface CompareResponse {
  percentile: Percentile;
  baseline_total_cost: number;
  candidate_total_cost: number;
  delta_total_cost: number;
  baseline_critical_findings: number;
  candidate_critical_findings: number;
  delta_critical_findings: number;
  baseline_warning_findings: number;
  candidate_warning_findings: number;
  delta_warning_findings: number;
  is_regression: boolean;
  flows: FlowComparisonItem[];
  node_diffs: NodeCostDiff[];
}

export type ExportFormat = "adr" | "compose" | "prometheus" | "terraform" | "k8s";

export interface ExportRequest {
  source: string;
  format: ExportFormat;
  flow?: string | null;
  percentile: Percentile;
}

export interface ExportResponse {
  format: ExportFormat;
  filename: string;
  content_type: string;
  content: string;
}