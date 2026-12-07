import type * as Monaco from "monaco-editor";
import type { CatalogResponse } from "../types/analysis";

export const SLAF_LANGUAGE_ID = "slaf";
export const SLAF_THEME_ID = "slaf-dark";

let cachedCatalog: CatalogResponse | null = null;
let completionRegistered = false;

export function setCatalogForAutocomplete(catalog: CatalogResponse | null): void {
  cachedCatalog = catalog;
}

export function registerSlafLanguage(monaco: typeof Monaco): void {
  const alreadyRegistered = monaco.languages
    .getLanguages()
    .some((lang) => lang.id === SLAF_LANGUAGE_ID);

  if (!alreadyRegistered) {
    monaco.languages.register({ id: SLAF_LANGUAGE_ID });

    monaco.languages.setLanguageConfiguration(SLAF_LANGUAGE_ID, {
      comments: { lineComment: "//" },
      brackets: [["{", "}"]],
      autoClosingPairs: [
        { open: "{", close: "}" },
        { open: '"', close: '"' },
      ],
    });

    monaco.languages.setMonarchTokensProvider(SLAF_LANGUAGE_ID, {
      keywords: [
        "component",
        "node",
        "connection",
        "flow",
        "contract",
        "step",
        "parallel",
        "branch",
        "async",
        "cached",
      ],
      contractKeywords: ["SLA", "Budget", "Availability", "max", "min", "month"],
      attributes: [
        "provider",
        "service",
        "runtime",
        "port",
        "storage",
        "latency",
        "cost",
        "network",
        "replicas",
        "availability",
        "cache_hit",
        "traffic",
        "timeout",
        "retries",
        "payload",
      ],
      tokenizer: {
        root: [
          [/\/\/.*$/, "comment"],
          [/"[^"\r\n]*"/, "string"],
          [/->/, "operator.arrow"],
          [/(?:\$|M)\/month\b/, "keyword.unit"],
          [/\b\d+(?:\.\d+)?(?:ms|GB|KB|%)/, "number.unit"],
          [/\b\d+(?:\.\d+)?\b/, "number"],
          [/[$:/{}%]/, "delimiter"],
          [
            /[a-zA-Z_][\w]*/,
            {
              cases: {
                "@keywords": "keyword",
                "@contractKeywords": "keyword.contract",
                "@attributes": "attribute.name",
                "@default": "identifier",
              },
            },
          ],
          [/\s+/, "white"],
        ],
      },
    });
  }

  if (!completionRegistered) {
    completionRegistered = true;
    monaco.languages.registerCompletionItemProvider(SLAF_LANGUAGE_ID, {
      provideCompletionItems: (model, position) => {
        const word = model.getWordUntilPosition(position);
        const range: Monaco.IRange = {
          startLineNumber: position.lineNumber,
          endLineNumber: position.lineNumber,
          startColumn: word.startColumn,
          endColumn: word.endColumn,
        };

        const suggestions: Monaco.languages.CompletionItem[] = [
          ...[
            "node",
            "component",
            "connection",
            "flow",
            "contract",
            "step",
            "parallel",
            "branch",
            "async",
            "cached",
            "SLA",
            "Budget",
            "Availability",
            "max",
            "min",
            "month",
          ].map((kw) => ({
            label: kw,
            kind: monaco.languages.CompletionItemKind.Keyword,
            insertText: kw,
            range,
          })),
          ...[
            "provider",
            "service",
            "runtime",
            "port",
            "storage",
            "latency",
            "cost",
            "network",
            "replicas",
            "availability",
            "cache_hit",
            "traffic",
            "timeout",
            "retries",
            "payload",
          ].map((attr) => ({
            label: `${attr}:`,
            kind: monaco.languages.CompletionItemKind.Property,
            insertText: `${attr}: `,
            range,
          })),
        ];

        if (cachedCatalog) {
          for (const [provider, services] of Object.entries(cachedCatalog.providers)) {
            suggestions.push({
              label: `"${provider}"`,
              kind: monaco.languages.CompletionItemKind.Value,
              insertText: `"${provider}"`,
              detail: `Cloud Provider (${provider.toUpperCase()})`,
              range,
            });
            for (const [svcName, profile] of Object.entries(services)) {
              suggestions.push({
                label: `"${svcName}"`,
                kind: monaco.languages.CompletionItemKind.Value,
                insertText: `"${svcName}"`,
                detail: `${provider.toUpperCase()} ${profile.category} ($${profile.monthly_base_cost}/mo · ${profile.availability_pct}% SLA)`,
                range,
              });
            }
          }
          for (const [netName, net] of Object.entries(cachedCatalog.networks)) {
            suggestions.push({
              label: `"${netName}"`,
              kind: monaco.languages.CompletionItemKind.Value,
              insertText: `"${netName}"`,
              detail: `Network (${net.latency_ms}ms · $${net.egress_cost_per_gb}/GB) - ${net.description}`,
              range,
            });
          }
        }

        return { suggestions };
      },
    });
  }

  monaco.editor.defineTheme(SLAF_THEME_ID, {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "comment", foreground: "64748b", fontStyle: "italic" },
      { token: "keyword", foreground: "38bdf8", fontStyle: "bold" },
      { token: "keyword.contract", foreground: "f472b6", fontStyle: "bold" },
      { token: "keyword.unit", foreground: "34d399", fontStyle: "bold" },
      { token: "attribute.name", foreground: "c084fc" },
      { token: "string", foreground: "fbbf24" },
      { token: "number", foreground: "34d399" },
      { token: "number.unit", foreground: "34d399", fontStyle: "bold" },
      { token: "operator.arrow", foreground: "f97316", fontStyle: "bold" },
      { token: "identifier", foreground: "e2e8f0" },
    ],
    colors: {
      "editor.background": "#0b1120",
      "editor.lineHighlightBackground": "#1e293b80",
      "editorLineNumber.foreground": "#475569",
      "editorLineNumber.activeForeground": "#94a3b8",
    },
  });
}