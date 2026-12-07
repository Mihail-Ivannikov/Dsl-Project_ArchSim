import type { DiagnosticItem, FlowResult } from "../types/analysis";

const INCOMPLETE_LINE_KEYWORDS = new Set([
  "component",
  "node",
  "connection",
  "flow",
  "contract",
  "step",
]);

export function extractDeclaredNodeNames(source: string): string[] {
  const names: string[] = [];
  const seen = new Set<string>();
  const pattern = /^\s*(?:node|component)\s+([a-zA-Z_]\w*)\b/gm;

  let match: RegExpExecArray | null = pattern.exec(source);
  while (match !== null) {
    const name = match[1];
    if (!seen.has(name)) {
      seen.add(name);
      names.push(name);
    }
    match = pattern.exec(source);
  }
  return names;
}

export function buildUniqueNodeName(base: string, existingNames: string[]): string {
  const existing = new Set(existingNames);
  if (!existing.has(base)) {
    return base;
  }
  let counter = 2;
  while (existing.has(`${base}_${counter}`)) {
    counter += 1;
  }
  return `${base}_${counter}`;
}

export function isSyntaxReadyForFastCompile(source: string): boolean {
  const stripped = source
    .replace(/\/\/.*$/gm, "")
    .replace(/"[^"\r\n]*"/g, '""');

  let depth = 0;
  for (const ch of stripped) {
    if (ch === "{") depth += 1;
    if (ch === "}") depth -= 1;
    if (depth < 0) return true;
  }
  if (depth !== 0) {
    return false;
  }

  const lines = stripped
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line.length > 0);

  if (lines.length === 0) {
    return true;
  }

  const lastLine = lines[lines.length - 1];
  if (
    INCOMPLETE_LINE_KEYWORDS.has(lastLine) ||
    lastLine.endsWith("->") ||
    lastLine.endsWith(":")
  ) {
    return false;
  }

  return true;
}

export function getDiagnosticHint(diag: DiagnosticItem): string | null {
  const msg = diag.message;
  if (msg.includes("Unknown service") || msg.includes("Unknown cloud provider")) {
    return 'Tip: Press Ctrl+Space inside service: "" or open Catalog to browse valid AWS/Azure services.';
  }
  if (msg.includes("Unknown network profile")) {
    return 'Tip: Valid profiles are "vpc-internal", "aws-backbone", "public-to-vpc", or "cross-region".';
  }
  if (msg.includes("undeclared connection")) {
    return "Tip: Drag between node handles or use Catalog -> Networks to connect two declared nodes first.";
  }
  if (msg.includes("must specify both 'provider' and 'service'")) {
    return 'Tip: Add both provider: "aws" and service: "...", or set an explicit cost: 25$/month.';
  }
  if (msg.includes("port must be between")) {
    return "Tip: Use a standard TCP/UDP port integer between 1 and 65535 (e.g., 443, 8080, 5432).";
  }
  if (msg.includes("Expected node name") || msg.includes("Expected component name")) {
    return "Tip: Follow 'node' with an identifier and braces, e.g.: node WebAPI { ... }";
  }
  if (msg.includes("Flow must declare at least one contract")) {
    return "Tip: Add 'contract SLA max 150ms' or 'contract Budget max 80$/month' inside the flow.";
  }
  return null;
}

export function getOptimizationAdvice(flow: FlowResult): string | null {
  const hints: string[] = [];

  if (flow.is_sla_met === false && flow.max_allowed !== null) {
    const overMs = flow.total_latency - flow.max_allowed;
    if (flow.bottleneck.item_type === "connection") {
      hints.push(
        `Latency is ${overMs}ms over SLA. Link '${flow.bottleneck.name}' (${flow.bottleneck.latency}ms) is the top bottleneck — switch to 'vpc-internal' (1ms) or 'aws-backbone' (5ms) if traffic stays regional.`
      );
    } else {
      hints.push(
        `Latency is ${overMs}ms over SLA. '${flow.bottleneck.name}' (${flow.bottleneck.latency}ms) is the bottleneck — upgrade its service tier (e.g., t3.micro -> t3.small) or introduce caching.`
      );
    }
  }

  if (flow.is_budget_met === false && flow.max_budget !== null) {
    const overCost = (flow.total_monthly_cost - flow.max_budget).toFixed(2);
    hints.push(
      `Monthly cost is $${overCost} over budget. Consider smaller instance tiers, reducing provisioned storage GB, or using serverless/Azure B-series options.`
    );
  }

  return hints.length > 0 ? hints.join(" ") : null;
}