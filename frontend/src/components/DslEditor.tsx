import { useEffect, useRef, type FC } from "react";
import Editor, { type BeforeMount, type OnMount } from "@monaco-editor/react";
import type * as Monaco from "monaco-editor";
import { AlertTriangle, Code2, PanelLeftClose, Play } from "lucide-react";
import type { DiagnosticItem, SavedProject } from "../types/analysis";
import { DSL_PRESETS, type DslPreset } from "../data/presets";
import {
  registerSlafLanguage,
  SLAF_LANGUAGE_ID,
  SLAF_THEME_ID,
} from "../utils/slafLanguage";

interface DslEditorProps {
  source: string;
  selectedPresetKey: string;
  savedProjects: SavedProject[];
  diagnostics: DiagnosticItem[];
  isLoading: boolean;
  onChange: (value: string) => void;
  onCompileNow: () => void;
  onSelectPreset: (preset: DslPreset) => void;
  onSelectSavedProject: (project: SavedProject) => void;
  onCollapse: () => void;
}

export const DslEditor: FC<DslEditorProps> = ({
  source,
  selectedPresetKey,
  savedProjects,
  diagnostics,
  isLoading,
  onChange,
  onCompileNow,
  onSelectPreset,
  onSelectSavedProject,
  onCollapse,
}) => {
  const editorRef = useRef<Monaco.editor.IStandaloneCodeEditor | null>(null);
  const monacoRef = useRef<typeof Monaco | null>(null);
  const compileRef = useRef<() => void>(onCompileNow);
  compileRef.current = onCompileNow;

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
    <section className="flex h-full min-h-0 w-[380px] shrink-0 flex-col overflow-hidden border-r border-slate-800 bg-[#0b1120] xl:w-[430px]">
      <div className="shrink-0 space-y-2 border-b border-slate-800 bg-slate-900/95 px-3 py-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 whitespace-nowrap text-xs font-semibold uppercase tracking-wider text-slate-300">
            <Code2 className="h-4 w-4 text-sky-400" />
            <span>DSL Editor</span>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={onCompileNow}
              disabled={isLoading}
              title="Recompile now (Ctrl+Enter)"
              className="flex items-center gap-1 whitespace-nowrap rounded-md bg-sky-500 px-2.5 py-1 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-60"
            >
              <Play className="h-3 w-3 fill-current" />
              <span>Compile</span>
            </button>

            <button
              type="button"
              onClick={onCollapse}
              title="Hide Editor Panel"
              aria-label="Hide Editor Panel"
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
            -- Custom / Unsaved Schema --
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
            fontSize: 13,
            tabSize: 4,
            lineNumbersMinChars: 3,
            padding: { top: 10, bottom: 10 },
          }}
        />
      </div>

      {diagnostics.length > 0 && (
        <div className="max-h-36 shrink-0 overflow-y-auto border-t border-red-900/70 bg-red-950/70 px-3 py-2">
          <div className="mb-1 flex items-center gap-1.5 text-xs font-bold text-red-300">
            <AlertTriangle className="h-3.5 w-3.5" />
            <span>{diagnostics.length} Compiler Diagnostic(s)</span>
          </div>
          <ul className="space-y-1 font-mono text-[11px] text-red-200">
            {diagnostics.map((item, idx) => (
              <li key={`${item.stage}-${item.line ?? "x"}-${idx}`}>
                <span className="font-bold uppercase text-red-400">[{item.stage}]</span>{" "}
                {item.line !== null && item.column !== null ? (
                  <span className="text-red-300">
                    L{item.line}:{item.column} —{" "}
                  </span>
                ) : null}
                {item.message}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
};