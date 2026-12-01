import { useEffect, useRef, type FC } from "react";
import Editor, { type BeforeMount, type OnMount } from "@monaco-editor/react";
import type * as Monaco from "monaco-editor";
import { AlertTriangle, Code2 } from "lucide-react";
import type { DiagnosticItem } from "../types/analysis";
import { DSL_PRESETS, type DslPreset } from "../data/presets";
import {
  registerSlafLanguage,
  SLAF_LANGUAGE_ID,
  SLAF_THEME_ID,
} from "../utils/slafLanguage";

interface DslEditorProps {
  source: string;
  diagnostics: DiagnosticItem[];
  onChange: (value: string) => void;
  onSelectPreset: (preset: DslPreset) => void;
}

export const DslEditor: FC<DslEditorProps> = ({
  source,
  diagnostics,
  onChange,
  onSelectPreset,
}) => {
  const editorRef = useRef<Monaco.editor.IStandaloneCodeEditor | null>(null);
  const monacoRef = useRef<typeof Monaco | null>(null);

  const handleBeforeMount: BeforeMount = (monaco) => {
    registerSlafLanguage(monaco);
  };

  const handleMount: OnMount = (editor, monaco) => {
    editorRef.current = editor;
    monacoRef.current = monaco;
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
      .filter((d): d is DiagnosticItem & { line: number; column: number } => d.line !== null && d.column !== null)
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
    <section className="flex h-full flex-col border-r border-slate-800 bg-[#0b1120]">
      <div className="flex items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/90 px-3 py-2">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
          <Code2 className="h-4 w-4 text-sky-400" />
          <span>DSL Editor (.slaf)</span>
        </div>

        <select
          aria-label="Load DSL Preset"
          defaultValue={DSL_PRESETS[0].id}
          onChange={(e) => {
            const preset = DSL_PRESETS.find((item) => item.id === e.target.value);
            if (preset) {
              onSelectPreset(preset);
            }
          }}
          className="rounded-md border border-slate-700 bg-slate-800 px-2 py-1 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
        >
          {DSL_PRESETS.map((preset) => (
            <option key={preset.id} value={preset.id}>
              {preset.label}
            </option>
          ))}
        </select>
      </div>

      <div className="min-h-0 flex-1">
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
            fontSize: 13,
            tabSize: 4,
            lineNumbersMinChars: 3,
            padding: { top: 12, bottom: 12 },
          }}
        />
      </div>

      {diagnostics.length > 0 && (
        <div className="max-h-36 overflow-y-auto border-t border-red-900/70 bg-red-950/60 px-3 py-2">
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