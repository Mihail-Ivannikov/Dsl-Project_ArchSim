import type {
  AnalyzeRequest,
  AnalyzeResponse,
  CatalogResponse,
  DiagnosticItem,
  ErrorResponse,
  HealthResponse,
  CompareRequest,
  CompareResponse,
  ExportRequest,
  ExportResponse,
} from "../types/analysis";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiDiagnosticsError extends Error {
  public readonly diagnostics: DiagnosticItem[];
  public readonly status: number;

  constructor(message: string, diagnostics: DiagnosticItem[], status: number) {
    super(message);
    this.name = "ApiDiagnosticsError";
    this.diagnostics = diagnostics;
    this.status = status;
  }
}

export async function analyzeArchitecture(
  request: AnalyzeRequest,
  signal?: AbortSignal
): Promise<AnalyzeResponse> {
  const response = await fetch(`${API_BASE}/api/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    signal,
  });

  if (response.status === 422) {
    const body = (await response.json()) as Partial<ErrorResponse>;
    const diagnostics = Array.isArray(body.diagnostics) ? body.diagnostics : [];
    throw new ApiDiagnosticsError(
      body.detail ?? "Architecture compilation failed.",
      diagnostics,
      422
    );
  }

  if (!response.ok) {
    throw new Error(`Backend request failed with HTTP ${response.status}.`);
  }

  return (await response.json()) as AnalyzeResponse;
}

export async function fetchCatalog(signal?: AbortSignal): Promise<CatalogResponse> {
  const response = await fetch(`${API_BASE}/api/catalog`, { signal });
  if (!response.ok) {
    throw new Error(`Failed to fetch cloud catalog (HTTP ${response.status}).`);
  }
  return (await response.json()) as CatalogResponse;
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE}/api/health`, { signal });
  if (!response.ok) {
    throw new Error(`Health check failed (HTTP ${response.status}).`);
  }
  return (await response.json()) as HealthResponse;
}

export async function compareArchitectures(
  request: CompareRequest,
  signal?: AbortSignal
): Promise<CompareResponse> {
  const response = await fetch(`${API_BASE}/api/compare`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    signal,
  });

  if (response.status === 422) {
    const body = (await response.json()) as Partial<ErrorResponse>;
    const diagnostics = Array.isArray(body.diagnostics) ? body.diagnostics : [];
    throw new ApiDiagnosticsError(
      body.detail ?? "Comparison compilation failed.",
      diagnostics,
      422
    );
  }

  if (!response.ok) {
    throw new Error(`Comparison request failed with HTTP ${response.status}.`);
  }

  return (await response.json()) as CompareResponse;
}

export async function exportArtifact(
  request: ExportRequest,
  signal?: AbortSignal
): Promise<ExportResponse> {
  const response = await fetch(`${API_BASE}/api/export`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    signal,
  });

  if (response.status === 422) {
    const body = (await response.json()) as Partial<ErrorResponse>;
    const diagnostics = Array.isArray(body.diagnostics) ? body.diagnostics : [];
    throw new ApiDiagnosticsError(
      body.detail ?? "Cannot export invalid architecture.",
      diagnostics,
      422
    );
  }

  if (!response.ok) {
    throw new Error(`Export request failed with HTTP ${response.status}.`);
  }

  return (await response.json()) as ExportResponse;
}