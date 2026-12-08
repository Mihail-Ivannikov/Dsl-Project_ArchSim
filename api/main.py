import os
from typing import Any, Literal
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from api.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    CatalogResponse,
    CostBreakdownItemSchema,
    CostSummarySchema,
    DiagnosticItem,
    ErrorResponse,
    FlowResultSchema,
    GraphPayloadSchema,
    HealthResponse,
    TraceItemSchema,
    LintFindingSchema,
    CompareRequest,
    CompareResponse,
    FlowComparisonSchema,
    NodeCostDiffSchema,
    ExportRequest,
    ExportResponse,
)
from sla_flow.exporters import ArchitectureExporter, ExportFormat
from sla_flow.linter import LintFinding
from sla_flow.catalog import CloudCatalog
from sla_flow.cost_engine import CostBreakdownItem, CostResult
from sla_flow.engine import ExecutionResult, Percentile
from sla_flow.exceptions import (
    SLACatalogError,
    SLAErrorCollection,
    SLAExecutionError,
    SLAFlowError,
    SLAFlowException,
    SLALexicalError,
    SLASemanticError,
    SLASyntaxError
)
from sla_flow.graph import GraphSerializer
from sla_flow.pipeline import AnalysisBundle, SLAFlowPipeline
from sla_flow.comparator import (
    ArchitectureComparator,
    ComparisonReport,
    FlowComparisonItem,
    NodeCostDiff,
)

DiagnosticStage = Literal["lexical", "syntax", "semantic", "execution", "catalog", "unknown"]

STAGE_MAP: dict[type[SLAFlowException], DiagnosticStage] = {
    SLALexicalError: "lexical",
    SLASyntaxError: "syntax",
    SLASemanticError: "semantic",
    SLAExecutionError: "execution",
    SLACatalogError: "catalog",
}

DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def _get_cors_origins() -> list[str]:
    """
    Resolve allowed CORS origins from the environment or fall back to local frontend defaults.

    Returns:
        list[str]: Allowed origin URLs for CORS middleware.
    """
    raw_origins = os.environ.get("SLAFLOW_CORS_ORIGINS", "").strip()
    if not raw_origins:
        return list(DEFAULT_CORS_ORIGINS)
    return [origin.strip() for origin in raw_origins.split(",") if origin.strip()]


def _exception_to_error_response(error: SLAFlowException) -> ErrorResponse:
    """
    Convert a domain SLAFlowException or error collection into a structured API ErrorResponse.

    Args:
        error (SLAFlowException): Raised compilation, catalog, or execution exception.

    Returns:
        ErrorResponse: Structured payload containing summary detail and diagnostics list.
    """
    if isinstance(error, SLAErrorCollection):
        diagnostics = [
            DiagnosticItem(
                stage=STAGE_MAP.get(type(sub_err), "unknown"),
                message=sub_err.message,
                line=sub_err.line,
                column=sub_err.column,
            )
            for sub_err in error.errors
        ]
        return ErrorResponse(
            detail=f"Compilation failed with {len(diagnostics)} error(s).",
            diagnostics=diagnostics,
        )

    if isinstance(error, SLAFlowError):
        diagnostic = DiagnosticItem(
            stage=STAGE_MAP.get(type(error), "unknown"),
            message=error.message,
            line=error.line,
            column=error.column,
        )
        return ErrorResponse(detail=str(error), diagnostics=[diagnostic])

    diagnostic = DiagnosticItem(
        stage=STAGE_MAP.get(type(error), "unknown"),
        message=str(error),
        line=None,
        column=None,
    )
    return ErrorResponse(detail=str(error), diagnostics=[diagnostic])


def _map_cost_item(item: CostBreakdownItem) -> CostBreakdownItemSchema:
    """
    Map a domain CostBreakdownItem to its Pydantic response schema.

    Args:
        item (CostBreakdownItem): Domain BOM line item.

    Returns:
        CostBreakdownItemSchema: Serialized BOM line item.
    """
    return CostBreakdownItemSchema(
        node_name=item.node_name,
        provider=item.provider,
        service=item.service,
        base_cost=float(item.base_cost),
        storage_gb=item.storage_gb,
        storage_cost=float(item.storage_cost),
        total_cost=float(item.total_cost),
        is_override=item.is_override,
        replicas=item.replicas,
        request_cost=float(item.request_cost),
        egress_cost=float(item.egress_cost),
    )


def _map_cost_summary(cost_result: CostResult) -> CostSummarySchema:
    """
    Map a domain CostResult to its Pydantic summary schema.

    Args:
        cost_result (CostResult): Architecture-wide cost result.

    Returns:
        CostSummarySchema: Serialized cost summary and BOM items.
    """
    most_expensive = (
        _map_cost_item(cost_result.most_expensive_node)
        if cost_result.most_expensive_node is not None
        else None
    )
    return CostSummarySchema(
        total_monthly_cost=float(cost_result.total_monthly_cost),
        most_expensive_node=most_expensive,
        items=[_map_cost_item(item) for item in cost_result.items],
        total_request_cost=float(cost_result.total_request_cost),
        total_egress_cost=float(cost_result.total_egress_cost),
    )


def _map_flow_result(result: ExecutionResult) -> FlowResultSchema:
    """
    Map a domain ExecutionResult to its Pydantic flow result schema.

    Args:
        result (ExecutionResult): Flow evaluation result.

    Returns:
        FlowResultSchema: Serialized flow metrics, compliance flags, bottleneck, and trace.
    """
    eval_pct: Literal["p50", "p95"] = "p50" if result.evaluated_percentile == Percentile.P50 else "p95"
    return FlowResultSchema(
        flow_name=result.flow_name,
        total_latency=result.total_latency,
        total_latency_p50=result.total_latency_p50,
        total_latency_p95=result.total_latency_p95,
        evaluated_percentile=eval_pct,
        max_allowed=result.max_allowed,
        is_sla_met=result.is_sla_met,
        total_monthly_cost=float(result.total_monthly_cost),
        max_budget=float(result.max_budget) if result.max_budget is not None else None,
        is_budget_met=result.is_budget_met,
        is_compliant=result.is_compliant,
        cold_miss_latency_p50=result.cold_miss_latency_p50,
        cold_miss_latency_p95=result.cold_miss_latency_p95,
        async_lag_ms=result.async_lag_ms,
        availability_pct=float(result.availability_pct),
        min_availability_pct=(
            float(result.min_availability_pct)
            if result.min_availability_pct is not None
            else None
        ),
        is_availability_met=result.is_availability_met,
        downtime_minutes_per_month=float(result.downtime_minutes_per_month),
        traffic_millions=float(result.traffic_millions),
        bottleneck=TraceItemSchema(
            name=result.bottleneck.name,
            item_type="component" if result.bottleneck.item_type.value == "component" else "connection",
            latency=result.bottleneck.latency,
        ),
        trace=[
            TraceItemSchema(
                name=item.name,
                item_type="component" if item.item_type.value == "component" else "connection",
                latency=item.latency,
            )
            for item in result.trace
        ],
    )



def _map_lint_finding(finding: LintFinding) -> LintFindingSchema:
    """
    Map a domain LintFinding to its Pydantic response schema.

    Args:
        finding (LintFinding): Architecture linter finding.

    Returns:
        LintFindingSchema: Serialized finding schema.
    """
    sev: Literal["info", "warning", "critical"] = (
        "critical"
        if finding.severity.value == "critical"
        else ("warning" if finding.severity.value == "warning" else "info")
    )
    return LintFindingSchema(
        rule_id=finding.rule_id,
        severity=sev,
        message=finding.message,
        remediation=finding.remediation,
        line=finding.line,
        column=finding.column,
        target=finding.target,
    )

def _map_bundle_to_response(
    bundle: AnalysisBundle,
    graph_payload: dict[str, Any]
) -> AnalyzeResponse:
    """
    Assemble a complete AnalyzeResponse from an AnalysisBundle and graph topology payload.

    Args:
        bundle (AnalysisBundle): Validated pipeline evaluation bundle.
        graph_payload (dict[str, Any]): Serialized React Flow nodes and edges.

    Returns:
        AnalyzeResponse: Validated API response model.
    """
    active_flow = bundle.results[0].flow_name if bundle.results else None
    pct: Literal["p50", "p95"] = "p50" if bundle.percentile == Percentile.P50 else "p95"

    return AnalyzeResponse(
        percentile=pct,
        is_compliant=bundle.is_compliant,
        active_flow=active_flow,
        cost=_map_cost_summary(bundle.cost_result),
        flows=[_map_flow_result(result) for result in bundle.results],
        graph=GraphPayloadSchema.model_validate(graph_payload),
        findings=[_map_lint_finding(f) for f in bundle.findings]
    )

def _map_diff_status(value: str) -> Literal["added", "removed", "modified", "unchanged"]:
    """
    Narrow a DiffStatus string value to its Literal schema type.

    Args:
        value (str): DiffStatus enum value.

    Returns:
        Literal["added", "removed", "modified", "unchanged"]: Typed diff status.
    """
    if value == "added":
        return "added"
    if value == "removed":
        return "removed"
    if value == "modified":
        return "modified"
    return "unchanged"


def _map_node_cost_diff(diff: NodeCostDiff) -> NodeCostDiffSchema:
    """
    Map a domain NodeCostDiff to its Pydantic schema.

    Args:
        diff (NodeCostDiff): Per-node cost diff.

    Returns:
        NodeCostDiffSchema: Serialized node diff schema.
    """
    return NodeCostDiffSchema(
        node_name=diff.node_name,
        status=_map_diff_status(diff.status.value),
        provider=diff.provider,
        service=diff.service,
        baseline_cost=float(diff.baseline_cost),
        candidate_cost=float(diff.candidate_cost),
        delta_cost=float(diff.delta_cost),
        baseline_replicas=diff.baseline_replicas,
        candidate_replicas=diff.candidate_replicas,
        delta_replicas=diff.delta_replicas,
        is_override=diff.is_override,
    )


def _map_flow_comparison(flow: FlowComparisonItem) -> FlowComparisonSchema:
    """
    Map a domain FlowComparisonItem to its Pydantic schema.

    Args:
        flow (FlowComparisonItem): Per-flow comparison item.

    Returns:
        FlowComparisonSchema: Serialized flow comparison schema.
    """
    return FlowComparisonSchema(
        flow_name=flow.flow_name,
        status=_map_diff_status(flow.status.value),
        baseline_latency=flow.baseline_latency,
        candidate_latency=flow.candidate_latency,
        delta_latency=flow.delta_latency,
        baseline_latency_p50=flow.baseline_latency_p50,
        candidate_latency_p50=flow.candidate_latency_p50,
        delta_latency_p50=flow.delta_latency_p50,
        baseline_latency_p95=flow.baseline_latency_p95,
        candidate_latency_p95=flow.candidate_latency_p95,
        delta_latency_p95=flow.delta_latency_p95,
        baseline_cold_miss_p95=flow.baseline_cold_miss_p95,
        candidate_cold_miss_p95=flow.candidate_cold_miss_p95,
        delta_cold_miss_p95=flow.delta_cold_miss_p95,
        baseline_availability_pct=(
            float(flow.baseline_availability_pct)
            if flow.baseline_availability_pct is not None
            else None
        ),
        candidate_availability_pct=(
            float(flow.candidate_availability_pct)
            if flow.candidate_availability_pct is not None
            else None
        ),
        delta_availability_pct=(
            float(flow.delta_availability_pct)
            if flow.delta_availability_pct is not None
            else None
        ),
        baseline_downtime_minutes=(
            float(flow.baseline_downtime_minutes)
            if flow.baseline_downtime_minutes is not None
            else None
        ),
        candidate_downtime_minutes=(
            float(flow.candidate_downtime_minutes)
            if flow.candidate_downtime_minutes is not None
            else None
        ),
        delta_downtime_minutes=(
            float(flow.delta_downtime_minutes)
            if flow.delta_downtime_minutes is not None
            else None
        ),
        baseline_bottleneck=(
            TraceItemSchema(
                name=flow.baseline_bottleneck.name,
                item_type="component" if flow.baseline_bottleneck.item_type.value == "component" else "connection",
                latency=flow.baseline_bottleneck.latency,
            )
            if flow.baseline_bottleneck is not None
            else None
        ),
        candidate_bottleneck=(
            TraceItemSchema(
                name=flow.candidate_bottleneck.name,
                item_type="component" if flow.candidate_bottleneck.item_type.value == "component" else "connection",
                latency=flow.candidate_bottleneck.latency,
            )
            if flow.candidate_bottleneck is not None
            else None
        ),
        bottleneck_shifted=flow.bottleneck_shifted,
        baseline_compliant=flow.baseline_compliant,
        candidate_compliant=flow.candidate_compliant,
        compliance_improved=flow.compliance_improved,
        compliance_regressed=flow.compliance_regressed,
    )


def _map_comparison_report(report: ComparisonReport) -> CompareResponse:
    """
    Map a domain ComparisonReport to a CompareResponse Pydantic model.

    Args:
        report (ComparisonReport): Computed architecture comparison report.

    Returns:
        CompareResponse: Validated API comparison response.
    """
    pct: Literal["p50", "p95"] = "p50" if report.percentile == Percentile.P50 else "p95"
    return CompareResponse(
        percentile=pct,
        baseline_total_cost=float(report.baseline_total_cost),
        candidate_total_cost=float(report.candidate_total_cost),
        delta_total_cost=float(report.delta_total_cost),
        baseline_critical_findings=report.baseline_critical_findings,
        candidate_critical_findings=report.candidate_critical_findings,
        delta_critical_findings=report.delta_critical_findings,
        baseline_warning_findings=report.baseline_warning_findings,
        candidate_warning_findings=report.candidate_warning_findings,
        delta_warning_findings=report.delta_warning_findings,
        is_regression=report.is_regression,
        flows=[_map_flow_comparison(f) for f in report.flows],
        node_diffs=[_map_node_cost_diff(n) for n in report.node_diffs],
    )

def create_app(catalog: CloudCatalog | None = None) -> FastAPI:
    """
    Create and configure the FastAPI application instance with an immutable CloudCatalog.

    Args:
        catalog (CloudCatalog | None): Optional catalog override for testing or custom environments.

    Returns:
        FastAPI: Configured FastAPI application.
    """
    active_catalog = catalog if catalog is not None else CloudCatalog.default()

    app = FastAPI(
        title="ArchSim (SLA-Flow v2) API",
        version="2.0.0",
        description="HTTP API for SLA-Flow architecture modeling, latency analysis, FinOps cost estimation, and graph topology export.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_get_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """
        Return service liveness status and API version.

        Returns:
            HealthResponse: Liveness payload.
        """
        return HealthResponse(status="ok", version="2.0.0")

    @app.get("/api/catalog", response_model=CatalogResponse)
    def get_catalog() -> CatalogResponse:
        """
        Return the active offline cloud pricing and network latency catalog.

        Returns:
            CatalogResponse: Providers, service tiers, and network profiles.
        """
        return CatalogResponse.model_validate(active_catalog.to_dict())

    @app.post(
        "/api/analyze",
        response_model=AnalyzeResponse,
        responses={422: {"model": ErrorResponse}},
    )
    def analyze(request: AnalyzeRequest) -> AnalyzeResponse | JSONResponse:
        """
        Compile, validate, and simulate an SLA-Flow DSL source script.

        Args:
            request (AnalyzeRequest): DSL source text, optional flow filter, and target percentile.

        Returns:
            AnalyzeResponse | JSONResponse: Full simulation and graph payload (200) or structured diagnostics (422).
        """
        pipeline = SLAFlowPipeline(catalog=active_catalog)
        graph_serializer = GraphSerializer(catalog=active_catalog)
        percentile = Percentile(request.percentile)

        try:
            bundle = pipeline.analyze_source(
                request.source,
                flow_name=request.flow,
                percentile=percentile,
            )
        except SLAFlowException as err:
            error_payload = _exception_to_error_response(err)
            return JSONResponse(status_code=422, content=error_payload.model_dump())

        active_result = bundle.results[0] if bundle.results else None
        graph_payload = graph_serializer.serialize(
            ast=bundle.ast,
            cost_result=bundle.cost_result,
            active_result=active_result,
        )
        return _map_bundle_to_response(bundle, graph_payload)

    @app.post(
        "/api/compare",
        response_model=CompareResponse,
        responses={422: {"model": ErrorResponse}},
    )
    def compare_architectures(request: CompareRequest) -> CompareResponse | JSONResponse:
        """
        Compare a baseline SLA-Flow DSL source against a candidate DSL source.

        Args:
            request (CompareRequest): Baseline source, candidate source, optional flow, and percentile.

        Returns:
            CompareResponse | JSONResponse: Structured comparison deltas (200) or compilation diagnostics (422).
        """
        pipeline = SLAFlowPipeline(catalog=active_catalog)
        percentile = Percentile(request.percentile)

        try:
            baseline_bundle = pipeline.analyze_source(
                request.baseline_source,
                flow_name=request.flow,
                percentile=percentile,
            )
        except SLAFlowException as err:
            error_payload = _exception_to_error_response(err)
            prefixed = ErrorResponse(
                detail=f"Baseline error: {error_payload.detail}",
                diagnostics=error_payload.diagnostics,
            )
            return JSONResponse(status_code=422, content=prefixed.model_dump())

        try:
            candidate_bundle = pipeline.analyze_source(
                request.candidate_source,
                flow_name=request.flow,
                percentile=percentile,
            )
        except SLAFlowException as err:
            error_payload = _exception_to_error_response(err)
            prefixed = ErrorResponse(
                detail=f"Candidate error: {error_payload.detail}",
                diagnostics=error_payload.diagnostics,
            )
            return JSONResponse(status_code=422, content=prefixed.model_dump())

        report = ArchitectureComparator().compare(baseline_bundle, candidate_bundle)
        return _map_comparison_report(report)

    @app.post(
        "/api/export",
        response_model=ExportResponse,
        responses={422: {"model": ErrorResponse}},
    )
    def export_artifact(request: ExportRequest) -> ExportResponse | JSONResponse:
        """
        Compile an SLA-Flow DSL source and export a DevOps artifact (ADR, Compose, Prometheus, Terraform, K8s).

        Args:
            request (ExportRequest): DSL source, target format, optional flow filter, and percentile.

        Returns:
            ExportResponse | JSONResponse: Generated artifact payload (200) or structured diagnostics (422).
        """
        pipeline = SLAFlowPipeline(catalog=active_catalog)
        exporter = ArchitectureExporter(catalog=active_catalog)
        percentile = Percentile(request.percentile)
        export_format = ExportFormat(request.format)

        try:
            bundle = pipeline.analyze_source(
                request.source,
                flow_name=request.flow,
                percentile=percentile,
            )
        except SLAFlowException as err:
            error_payload = _exception_to_error_response(err)
            return JSONResponse(status_code=422, content=error_payload.model_dump())

        artifact = exporter.export(bundle, export_format)
        return ExportResponse(
            format=request.format,
            filename=artifact.filename,
            content_type=artifact.content_type,
            content=artifact.content,
        )
    
    return app


app = create_app()