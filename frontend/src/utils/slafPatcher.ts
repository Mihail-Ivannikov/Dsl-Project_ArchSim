export interface InsertNodeParams {
  name: string;
  provider?: string;
  service?: string;
  runtime?: string | null;
  port?: number | null;
  storage_gb?: number;
  latency?: number | null;
  cost?: number | null;
}

export interface InsertConnectionParams {
  source: string;
  target: string;
  network?: string;
  latency?: number;
  addStepToFlow?: string | null;
}

export interface InsertFlowParams {
  name: string;
  maxLatency?: number | null;
  maxBudget?: number | null;
  steps: Array<{ source: string; target: string }>;
}

export function escapeRegex(literal: string): string {
  return literal.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export interface BlockSpan {
  start: number;
  openBrace: number;
  closeBrace: number;
  end: number;
  header: string;
  body: string;
  raw: string;
}

/**
 * Locate a block by kind and name using exact token boundaries and balanced-brace counting.
 * Avoids non-greedy regex truncation when comments or strings contain braces.
 */
export function findBlockSpan(
  source: string,
  kind: "node" | "component" | "flow" | "connection",
  nameOrPattern: string
): BlockSpan | null {
  const headerRegex = new RegExp(
    `(?:^|\\n)[ \\t]*(${kind}\\s+${nameOrPattern})\\s*\\{`,
    "m"
  );
  const match = headerRegex.exec(source);
  if (!match) return null;

  const matchIndex = match.index;
  // If matched with leading newline, advance start index past newline
  const start = source[matchIndex] === "\n" ? matchIndex + 1 : matchIndex;
  const openBrace = source.indexOf("{", start);
  if (openBrace === -1) return null;

  let depth = 0;
  let inString = false;
  let inLineComment = false;
  let closeBrace = -1;

  for (let i = openBrace; i < source.length; i++) {
    const ch = source[i];
    const next = i + 1 < source.length ? source[i + 1] : "";

    if (inLineComment) {
      if (ch === "\n") inLineComment = false;
      continue;
    }
    if (inString) {
      if (ch === '"' && source[i - 1] !== "\\") inString = false;
      continue;
    }

    if (ch === "/" && next === "/") {
      inLineComment = true;
      i++;
      continue;
    }
    if (ch === '"') {
      inString = true;
      continue;
    }

    if (ch === "{") depth++;
    if (ch === "}") {
      depth--;
      if (depth === 0) {
        closeBrace = i;
        break;
      }
    }
  }

  if (closeBrace === -1) return null;

  let end = closeBrace + 1;
  while (end < source.length && (source[end] === " " || source[end] === "\t")) {
    end++;
  }
  if (end < source.length && source[end] === "\n") {
    end++;
  }

  const raw = source.slice(start, end);
  const header = match[1];
  const body = source.slice(openBrace + 1, closeBrace);

  return { start, openBrace, closeBrace, end, header, body, raw };
}

export function findNodeBlockSpan(source: string, nodeName: string): BlockSpan | null {
  return (
    findBlockSpan(source, "node", escapeRegex(nodeName)) ||
    findBlockSpan(source, "component", escapeRegex(nodeName))
  );
}

export function findFlowBlockSpan(source: string, flowName: string): BlockSpan | null {
  return findBlockSpan(source, "flow", escapeRegex(flowName));
}

export function findConnectionBlockSpan(
  source: string,
  fromNode: string,
  toNode: string
): BlockSpan | null {
  const pattern = `${escapeRegex(fromNode)}\\s*->\\s*${escapeRegex(toNode)}`;
  return findBlockSpan(source, "connection", pattern);
}

/**
 * Insert a new node block into source text cleanly without corrupting other sections.
 */
export function insertNode(source: string, params: InsertNodeParams): string {
  const lines: string[] = [`node ${params.name} {`];
  if (params.provider) lines.push(`    provider: "${params.provider}"`);
  if (params.service) lines.push(`    service:  "${params.service}"`);
  if (params.runtime) lines.push(`    runtime:  "${params.runtime}"`);
  if (params.port !== undefined && params.port !== null) {
    lines.push(`    port:     ${params.port}`);
  }
  if (params.storage_gb && params.storage_gb > 0) {
    lines.push(`    storage:  ${params.storage_gb}GB`);
  }
  if (params.latency !== undefined && params.latency !== null) {
    lines.push(`    latency:  ${params.latency}ms`);
  }
  if (params.cost !== undefined && params.cost !== null) {
    lines.push(`    cost:     ${params.cost}$/month`);
  }
  lines.push("}");
  const blockText = lines.join("\n");

  if (!source.trim()) {
    return blockText + "\n";
  }

  // Insert after the last existing node or component block
  const lastBlockRegex = /^(?:[ \t]*(?:node|component)\s+[a-zA-Z_]\w*\s*\{[\s\S]*?\n[ \t]*\})/gm;
  let lastMatch: RegExpExecArray | null = null;
  let match: RegExpExecArray | null;
  while ((match = lastBlockRegex.exec(source)) !== null) {
    lastMatch = match;
  }

  if (lastMatch) {
    const insertPos = lastMatch.index + lastMatch[0].length;
    return (
      source.slice(0, insertPos).trimEnd() +
      "\n\n" +
      blockText +
      "\n" +
      source.slice(insertPos).replace(/^\n*/, "\n")
    );
  }

  // Prepend before first connection or flow if present
  const firstConnOrFlow = /^(?:[ \t]*(?:connection|flow)\b)/m.exec(source);
  if (firstConnOrFlow) {
    const insertPos = firstConnOrFlow.index;
    return (
      source.slice(0, insertPos).trimEnd() +
      "\n\n" +
      blockText +
      "\n\n" +
      source.slice(insertPos).trimStart()
    );
  }

  return source.trimEnd() + "\n\n" + blockText + "\n";
}

/**
 * Upsert or remove an attribute within a specific node or component block.
 */
export function updateNodeAttribute(
  source: string,
  nodeName: string,
  attrName: string,
  value: string | number | null
): string {
  const span = findNodeBlockSpan(source, nodeName);
  if (!span) return source;

  const attrLineRegex = new RegExp(
    `^[ \\t]*${escapeRegex(attrName)}\\s*:[^\\n]*\\n?`,
    "m"
  );
  const existingLine = attrLineRegex.exec(span.body);

  let formattedValue: string | null = null;
  if (value !== null && value !== undefined) {
    if (attrName === "provider" || attrName === "service" || attrName === "runtime") {
      formattedValue = `"${value}"`;
    } else if (attrName === "storage") {
      formattedValue = `${value}GB`;
    } else if (attrName === "latency") {
      formattedValue = `${value}ms`;
    } else if (attrName === "cost") {
      formattedValue = `${value}$/month`;
    } else {
      formattedValue = `${value}`;
    }
  }

  let newBody = span.body;
  const indent = "    ";

  if (formattedValue !== null) {
    const newLine = `${indent}${attrName}: ${formattedValue}\n`;
    if (existingLine) {
      newBody =
        newBody.slice(0, existingLine.index) +
        newLine +
        newBody.slice(existingLine.index + existingLine[0].length);
    } else {
      newBody = newBody.trimEnd() + "\n" + newLine;
    }
  } else {
    // Delete attribute if set to null
    if (existingLine) {
      newBody =
        newBody.slice(0, existingLine.index) +
        newBody.slice(existingLine.index + existingLine[0].length);
    }
  }

  const updatedBlock = `${span.header} {${newBody}}`;
  return source.slice(0, span.start) + updatedBlock + source.slice(span.closeBrace + 1);
}

/**
 * Rename a node across its declaration, connections, and flow steps without sub-string collision.
 */
export function renameNode(source: string, oldName: string, newName: string): string {
  if (oldName === newName || !oldName.trim() || !newName.trim()) return source;

  let text = source;

  // 1. Rename declaration header
  const declRegex = new RegExp(
    `((?:^|\\n)[ \\t]*(?:node|component)\\s+)${escapeRegex(oldName)}(\\s*\\{)`,
    "g"
  );
  text = text.replace(declRegex, `$1${newName}$2`);

  // 2. Rename connection source and target
  const connSourceRegex = new RegExp(
    `(\\bconnection\\s+)${escapeRegex(oldName)}(\\s*->)`,
    "g"
  );
  text = text.replace(connSourceRegex, `$1${newName}$2`);

  const connTargetRegex = new RegExp(
    `(\\bconnection\\s+[a-zA-Z_]\\w*\\s*->\\s*)${escapeRegex(oldName)}(?=[\\s{]|$)`,
    "g"
  );
  text = text.replace(connTargetRegex, `$1${newName}`);

  // 3. Rename step source and target
  const stepSourceRegex = new RegExp(
    `(\\bstep\\s+)${escapeRegex(oldName)}(\\s*->)`,
    "g"
  );
  text = text.replace(stepSourceRegex, `$1${newName}$2`);

  const stepTargetRegex = new RegExp(
    `(\\bstep\\s+[a-zA-Z_]\\w*\\s*->\\s*)${escapeRegex(oldName)}(?=[\\s{]|$)`,
    "g"
  );
  text = text.replace(stepTargetRegex, `$1${newName}`);

  return text;
}

/**
 * Cascade-delete a node: removes the node block, all its connections, and all flow steps
 * referencing it. If any flow is left with zero steps, deletes that flow completely to avoid
 * the HTTP 422 empty-flow syntax trap.
 */
export function deleteNodeCascade(source: string, nodeName: string): string {
  let text = source;

  // 1. Remove node block
  const nodeSpan = findNodeBlockSpan(text, nodeName);
  if (nodeSpan) {
    text = text.slice(0, nodeSpan.start) + text.slice(nodeSpan.end);
  }

  // 2. Cascade delete connection blocks referencing node (Global Collection to prevent premature exit)
  const connHeaderRegex = /(?:^|\n)[ \t]*connection\s+([a-zA-Z_]\w*)\s*->\s*([a-zA-Z_]\w*)/g;
  let m: RegExpExecArray | null;
  const connsToDelete: Array<{ src: string; tgt: string }> = [];

  while ((m = connHeaderRegex.exec(text)) !== null) {
    const src = m[1];
    const tgt = m[2];
    if (src === nodeName || tgt === nodeName) {
      connsToDelete.push({ src, tgt });
    }
  }

  for (const conn of connsToDelete) {
    const span = findConnectionBlockSpan(text, conn.src, conn.tgt);
    if (span) {
      text = text.slice(0, span.start) + text.slice(span.end);
    }
  }

  // 3. Cascade delete flow steps referencing node
  const stepLineRegex = new RegExp(
    `^[ \\t]*step\\s+(?:${escapeRegex(nodeName)}\\s*->|.*->\\s*${escapeRegex(nodeName)}(?=[\\s{]|$))[^\\n]*\\n?`,
    "gm"
  );
  text = text.replace(stepLineRegex, "");

  // 4. Prune flows left with zero remaining steps (avoids parser syntax trap)
  const flowSearchRegex = /(?:^|\n)[ \t]*flow\s+([a-zA-Z_]\w*)\s*\{/g;
  let flowMatch: RegExpExecArray | null;
  const flowNames: string[] = [];
  while ((flowMatch = flowSearchRegex.exec(text)) !== null) {
    flowNames.push(flowMatch[1]);
  }

  for (const fName of flowNames) {
    const fSpan = findFlowBlockSpan(text, fName);
    if (fSpan) {
      const hasStep = /^[ \t]*step\s+[a-zA-Z_]\w*\s*->/m.test(fSpan.body);
      if (!hasStep) {
        text = text.slice(0, fSpan.start) + text.slice(fSpan.end);
      }
    }
  }

  return cleanExtraBlankLines(text);
}


/**
 * Insert a connection declaration, with optional automatic step insertion into a target flow.
 */
export function insertConnection(source: string, params: InsertConnectionParams): string {
  // Check if connection already exists
  if (findConnectionBlockSpan(source, params.source, params.target)) {
    return source;
  }

  const connLines: string[] = [];
  if (params.network) {
    connLines.push(`connection ${params.source} -> ${params.target} { network: "${params.network}" }`);
  } else if (params.latency !== undefined && params.latency !== null) {
    connLines.push(`connection ${params.source} -> ${params.target} { latency: ${params.latency}ms }`);
  } else {
    connLines.push(`connection ${params.source} -> ${params.target} { network: "vpc-internal" }`);
  }
  const connText = connLines.join("\n");

  let text = source;

  // Insert in connection section or after last node
  const lastConnSpan = findLastBlockSpan(text, "connection");
  if (lastConnSpan) {
    text =
      text.slice(0, lastConnSpan.end).trimEnd() +
      "\n" +
      connText +
      "\n\n" +
      text.slice(lastConnSpan.end).trimStart();
  } else {
    const lastNodeSpan = findLastBlockSpan(text, "node") || findLastBlockSpan(text, "component");
    if (lastNodeSpan) {
      text =
        text.slice(0, lastNodeSpan.end).trimEnd() +
        "\n\n" +
        connText +
        "\n\n" +
        text.slice(lastNodeSpan.end).trimStart();
    } else {
      text = text.trimEnd() + "\n\n" + connText + "\n";
    }
  }

  // Optionally append step to active flow
  if (params.addStepToFlow) {
    const fSpan = findFlowBlockSpan(text, params.addStepToFlow);
    if (fSpan) {
      const stepLine = `    step ${params.source} -> ${params.target}\n`;
      const updatedBody = fSpan.body.trimEnd() + "\n" + stepLine;
      const updatedFlow = `${fSpan.header} {${updatedBody}}`;
      text = text.slice(0, fSpan.start) + updatedFlow + text.slice(fSpan.closeBrace + 1);
    }
  }

  return cleanExtraBlankLines(text);
}

/**
 * Delete a connection and optionally remove matching steps from all flows.
 */
export function deleteConnection(
  source: string,
  fromNode: string,
  toNode: string,
  removeSteps = true
): string {
  let text = source;
  const span = findConnectionBlockSpan(text, fromNode, toNode);
  if (span) {
    text = text.slice(0, span.start) + text.slice(span.end);
  }

  if (removeSteps) {
    const stepRegex = new RegExp(
      `^[ \\t]*step\\s+${escapeRegex(fromNode)}\\s*->\\s*${escapeRegex(toNode)}[^\\n]*\\n?`,
      "gm"
    );
    text = text.replace(stepRegex, "");
  }

  return cleanExtraBlankLines(text);
}

/**
 * Append a newly authored flow block.
 */
export function insertFlow(source: string, params: InsertFlowParams): string {
  const lines: string[] = [`flow ${params.name} {`];
  if (params.maxLatency) {
    lines.push(`    contract SLA max ${params.maxLatency}ms`);
  }
  if (params.maxBudget) {
    lines.push(`    contract Budget max ${params.maxBudget}$/month`);
  }
  lines.push("");
  for (const s of params.steps) {
    lines.push(`    step ${s.source} -> ${s.target}`);
  }
  lines.push("}");
  const blockText = lines.join("\n");

  return source.trimEnd() + "\n\n" + blockText + "\n";
}

function findLastBlockSpan(
  source: string,
  kind: "node" | "component" | "connection" | "flow"
): BlockSpan | null {
  const regex = new RegExp(`(?:^|\\n)[ \\t]*${kind}\\s+[a-zA-Z_]`, "g");
  let lastMatch: RegExpExecArray | null = null;
  let m: RegExpExecArray | null;
  while ((m = regex.exec(source)) !== null) {
    lastMatch = m;
  }
  if (!lastMatch) return null;

  // Extract block name or connection pattern
  const headerSub = source.slice(lastMatch.index, lastMatch.index + 120);
  const nameMatch = new RegExp(`^[ \\t]*${kind}\\s+([^\\{\\n]+)`).exec(
    headerSub.replace(/^\n/, "")
  );
  if (!nameMatch) return null;

  return findBlockSpan(source, kind, escapeRegex(nameMatch[1].trim()));
}

function cleanExtraBlankLines(text: string): string {
  return text.replace(/\n{3,}/g, "\n\n").trimEnd() + "\n";
}