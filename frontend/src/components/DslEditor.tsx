import { useEffect, useRef, useState, type FC } from "react";
import Editor, { type BeforeMount, type OnMount } from "@monaco-editor/react";
import type * as Monaco from "monaco-editor";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Code2,
  HelpCircle,
  PanelLeftClose,
  Play,
  Zap,
} from "lucide-react";
import type { CatalogResponse, DiagnosticItem, SavedProject } from "../types/analysis";
import { DSL_PRESETS, type DslPreset } from "../data/presets";
import { getDiagnosticHint } from "../utils/slafHints";
import {
  registerSlafLanguage,
  setCatalogForAutocomplete,
  SLAF_LANGUAGE_ID,
  SLAF_THEME_ID,
} from "../utils/slafLanguage";

interface DslEditorProps {
  source: string;
  selectedPresetKey: string;
  savedProjects: SavedProject[];
  diagnostics: DiagnosticItem[];
  catalog: CatalogResponse | null;
  autoCompile: boolean;
  isWaitingToCompile: boolean;
  isLoading: boolean;
  onChange: (value: string) => void;
  onToggleAutoCompile: () => void;
  onCompileNow: () => void;
  onInsertSnippet: (snippet: string) => void;
  onSelectPreset: (preset: DslPreset) => void;
  onSelectSavedProject: (project: SavedProject) => void;
  onCollapse: () => void;
}

export const DslEditor: FC<DslEditorProps> = ({
  source,
  selectedPresetKey,
  savedProjects,
  diagnostics,
  catalog,
  autoCompile,
  isWaitingToCompile,
  isLoading,
  onChange,
  onToggleAutoCompile,
  onCompileNow,
  onInsertSnippet,
  onSelectPreset,
  onSelectSavedProject,
  onCollapse,
}) => {
  const editorRef = useRef<Monaco.editor.IStandaloneCodeEditor | null>(null);
  const monacoRef = useRef<typeof Monaco | null>(null);
  const compileRef = useRef<() => void>(onCompileNow);
  compileRef.current = onCompileNow;

  const [showHintsBar, setShowHintsBar] = useState(false);
  const [diagExpanded, setDiagExpanded] = useState(true);

  useEffect(() => {
    setCatalogForAutocomplete(catalog);
  }, [catalog]);

  const handleBeforeMount: BeforeMount = (monaco) => {
    registerSlafLanguage(monaco);
  };

  const handleMount: OnMount = (editor, monaco) => {
    editorRef.current = editor;
    monacoRef.current = monaco;
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => {
      compileRef.current();
    });
  };

  useEffect(() => {
    const editor = editorRef.current;
    const monaco = monacoRef.current;
    if (!editor || !monaco) {
      return;
    }

    const model = editor.getModel();
    if (!model) {
      return;
    }

    const markers: Monaco.editor.IMarkerData[] = diagnostics
      .filter(
        (d): d is DiagnosticItem & { line: number; column: number } =>
          d.line !== null && d.column !== null
      )
      .map((d) => {
        const lineCount = model.getLineCount();
        const startLineNumber = Math.max(1, Math.min(d.line, lineCount));
        const maxCol = model.getLineMaxColumn(startLineNumber);
        const startColumn = Math.max(1, Math.min(d.column, maxCol));
        const word = model.getWordAtPosition({
          lineNumber: startLineNumber,
          column: startColumn,
        });
        const endColumn = word ? word.endColumn : Math.min(startColumn + 1, maxCol);

        return {
          severity: monaco.MarkerSeverity.Error,
          message: `[${d.stage.toUpperCase()}] ${d.message}`,
          startLineNumber,
          startColumn,
          endLineNumber: startLineNumber,
          endColumn,
        };
      });

    monaco.editor.setModelMarkers(model, "sla-flow", markers);
  }, [diagnostics, source]);

  return (
    <section className="flex h-full min-h-0 w-[360px] shrink-0 flex-col overflow-hidden border-r border-slate-800 bg-[#0b1120] xl:w-[420px]">
      <div className="shrink-0 space-y-2 border-b border-slate-800 bg-slate-900/95 px-3 py-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 whitespace-nowrap text-xs font-semibold uppercase tracking-wider text-slate-300">
            <Code2 className="h-4 w-4 text-sky-400" />
            <span>DSL Editor</span>
            {isWaitingToCompile && (
              <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-medium normal-case text-amber-300">
                Editing...
              </span>
            )}
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={onToggleAutoCompile}
              title="Toggle automatic compilation while typing"
              className={`flex items-center gap-1 whitespace-nowrap rounded-md border px-2 py-1 text-[11px] font-semibold transition ${
                autoCompile
                  ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-300"
                  : "border-slate-700 bg-slate-800 text-slate-400 hover:text-white"
              }`}
            >
              <Zap className="h-3 w-3" />
              <span>{autoCompile ? "Auto" : "Manual"}</span>
            </button>

            <button
              type="button"
              onClick={onCompileNow}
              disabled={isLoading}
              title="Compile & Analyze now (Ctrl+Enter)"
              className="flex items-center gap-1 whitespace-nowrap rounded-md bg-sky-500 px-2.5 py-1 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-60"
            >
              <Play className="h-3 w-3 fill-current" />
              <span>Compile</span>
            </button>

            <button
              type="button"
              onClick={() => setShowHintsBar((prev) => !prev)}
              title="Syntax Hints & Quick Snippets"
              aria-label="Syntax Hints"
              className={`rounded-md border p-1 transition ${
                showHintsBar
                  ? "border-sky-500 bg-sky-500/20 text-sky-300"
                  : "border-slate-700 bg-slate-800 text-slate-300 hover:border-sky-500"
              }`}
            >
              <HelpCircle className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={onCollapse}
              title="Fold Editor Panel"
              aria-label="Fold Editor Panel"
              className="rounded-md border border-slate-700 bg-slate-800 p-1 text-slate-300 hover:border-sky-500 hover:text-white"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          </div>
        </div>

        <select
          aria-label="Load Preset or Saved Schema"
          value={selectedPresetKey}
          onChange={(e) => {
            const val = e.target.value;
            if (val.startsWith("preset:")) {
              const id = val.slice("preset:".length);
              const preset = DSL_PRESETS.find((item) => item.id === id);
              if (preset) onSelectPreset(preset);
            } else if (val.startsWith("saved:")) {
              const id = val.slice("saved:".length);
              const proj = savedProjects.find((item) => item.id === id);
              if (proj) onSelectSavedProject(proj);
            }
          }}
          className="w-full rounded-md border border-slate-700 bg-slate-800 px-2 py-1 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
        >
          <option value="custom" disabled>
            -- Blank / Custom Schema --
          </option>
          <optgroup label="Built-in Presets">
            {DSL_PRESETS.map((preset) => (
              <option key={preset.id} value={`preset:${preset.id}`}>
                {preset.label}
              </option>
            ))}
          </optgroup>
          {savedProjects.length > 0 && (
            <optgroup label="Saved Projects (Browser)">
              {savedProjects.map((proj) => (
                <option key={proj.id} value={`saved:${proj.id}`}>
                  {proj.name}.slaf
                </option>
              ))}
            </optgroup>
          )}
        </select>

        {showHintsBar && (
          <div className="rounded-lg border border-slate-700 bg-slate-950/90 p-2 text-[11px] text-slate-300">
            <div className="mb-1.5 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-sky-400">
              <span>Quick Snippets & Shortcuts</span>
              <span className="font-mono text-slate-400">Ctrl+Space · Ctrl+Enter</span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                onClick={() =>
                  onInsertSnippet(
                    'node NewService {\n    provider: "aws"\n    service:  "ec2-t3.small"\n    port:     8080\n}'
                  )
                }
                className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-[10px] hover:border-sky-500 hover:text-white"
              >
                + node
              </button>
              <button
                type="button"
                onClick={() =>
                  onInsertSnippet(
                    'node CustomSaaS {\n    provider: "saas"\n    service:  "external-api"\n    port:     443\n    latency:  35ms\n    cost:     20$/month\n}'
                  )
                }
                className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-[10px] hover:border-sky-500 hover:text-white"
              >
                + custom SaaS
              </button>
              <button
                type="button"
                onClick={() =>
                  onInsertSnippet(
                    "flow MainFlow {\n    contract SLA max 150ms\n    contract Budget max 80$/month\n\n    step NodeA -> NodeB\n}"
                  )
                }
                className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-[10px] hover:border-sky-500 hover:text-white"
              >
                + flow
              </button>
            </div>
          </div>
        )}
      </div>

      <div className="min-h-0 flex-1 overflow-hidden">
        <Editor
          height="100%"
          language={SLAF_LANGUAGE_ID}
          theme={SLAF_THEME_ID}
          value={source}
          beforeMount={handleBeforeMount}
          onMount={handleMount}
          onChange={(value) => onChange(value ?? "")}
          options={{
            automaticLayout: true,
            minimap: { enabled: false },
            scrollBeyondLastLine: false,
            wordWrap: "on",
            quickSuggestions: { other: true, strings: true, comments: false },
            fontSize: 13,
            tabSize: 4,
            lineNumbersMinChars: 3,
            padding: { top: 10, bottom: 10 },
          }}
        />
      </div>

      {diagnostics.length > 0 && (
        <div className="shrink-0 border-t border-red-900/70 bg-red-950/70">
          <button
            type="button"
            onClick={() => setDiagExpanded((prev) => !prev)}
            className="flex w-full items-center justify-between px-3 py-1.5 text-xs font-bold text-red-300 hover:bg-red-950"
          >
            <span className="flex items-center gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5" />
              <span>{diagnostics.length} Compiler Diagnostic(s)</span>
            </span>
            {diagExpanded ? (
              <ChevronDown className="h-3.5 w-3.5" />
            ) : (
              <ChevronUp className="h-3.5 w-3.5" />
            )}
          </button>

          {diagExpanded && (
            <ul className="max-h-36 space-y-1.5 overflow-y-auto px-3 pb-2.5 font-mono text-[11px] text-red-200">
              {diagnostics.map((item, idx) => {
                const hint = getDiagnosticHint(item);
                return (
                  <li key={`${item.stage}-${item.line ?? "x"}-${idx}`}>
                    <div>
                      <span className="font-bold uppercase text-red-400">[{item.stage}]</span>{" "}
                      {item.line !== null && item.column !== null ? (
                        <span className="text-red-300">
                          L{item.line}:{item.column} —{" "}
                        </span>
                      ) : null}
                      {item.message}
                    </div>
                    {hint && (
                      <div className="mt-0.5 font-sans text-[10px] text-amber-300">{hint}</div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </section>
  );
};