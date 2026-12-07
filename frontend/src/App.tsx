import { useCallback, useEffect, useRef, useState, type FC } from "react";
import {
  Check,
  Cpu,
  FilePlus2,
  Loader2,
  PanelLeft,
  PanelRight,
  Save,
  WifiOff,
} from "lucide-react";
import {
  analyzeArchitecture,
  ApiDiagnosticsError,
  fetchCatalog,
} from "./api/client";
import { ArchitectureCanvas } from "./components/ArchitectureCanvas";
import { DslEditor } from "./components/DslEditor";
import { MetricsDashboard } from "./components/MetricsDashboard";
import { DSL_PRESETS, NEW_SCHEMA_TEMPLATE, type DslPreset } from "./data/presets";
import type {
  AnalyzeResponse,
  CatalogResponse,
  DiagnosticItem,
  LayoutDirection,
  Percentile,
  SavedProject,
} from "./types/analysis";

const DEBOUNCE_MS = 300;
const STORAGE_KEY = "archsim_saved_projects_v2";

function loadSavedProjects(): SavedProject[] {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    return Array.isArray(parsed) ? (parsed as SavedProject[]) : [];
  } catch {
    return [];
  }
}

export const App: FC = () => {
  const [projectName, setProjectName] = useState<string>(DSL_PRESETS[0].name);
  const [selectedPresetKey, setSelectedPresetKey] = useState<string>(
    `preset:${DSL_PRESETS[0].id}`
  );
  const [savedProjects, setSavedProjects] = useState<SavedProject[]>(() => loadSavedProjects());
  const [justSaved, setJustSaved] = useState<boolean>(false);

  const [source, setSource] = useState<string>(DSL_PRESETS[0].source);
  const [selectedFlow, setSelectedFlow] = useState<string | null>(null);
  const [availableFlows, setAvailableFlows] = useState<string[]>([]);
  const [percentile, setPercentile] = useState<Percentile>("p95");
  const [layoutDirection, setLayoutDirection] = useState<LayoutDirection>("LR");

  const [leftOpen, setLeftOpen] = useState<boolean>(true);
  const [rightOpen, setRightOpen] = useState<boolean>(true);
  const [layoutEpoch, setLayoutEpoch] = useState<number>(0);
  const [compileTick, setCompileTick] = useState<number>(0);

  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null);
  const [diagnostics, setDiagnostics] = useState<DiagnosticItem[]>([]);
  const [networkError, setNetworkError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);

  const prevSourceRef = useRef<string>(source);

  useEffect(() => {
    const controller = new AbortController();
    fetchCatalog(controller.signal)
      .then((data) => setCatalog(data))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setNetworkError("Unable to reach ArchSim API backend.");
      });

    return () => controller.abort();
  }, []);

  useEffect(() => {
    const sourceChanged = prevSourceRef.current !== source;
    prevSourceRef.current = source;

    const delay = sourceChanged ? DEBOUNCE_MS : 0;
    const controller = new AbortController();

    const timer = window.setTimeout(async () => {
      setIsLoading(true);
      try {
        const result = await analyzeArchitecture(
          { source, flow: selectedFlow, percentile },
          controller.signal
        );
        setAnalysis(result);
        setDiagnostics([]);
        setNetworkError(null);

        if (selectedFlow === null) {
          setAvailableFlows(result.flows.map((f) => f.flow_name));
        }
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        if (err instanceof ApiDiagnosticsError) {
          const isMissingSelectedFlow =
            selectedFlow !== null &&
            err.diagnostics.length === 1 &&
            err.diagnostics[0].stage === "execution";
          if (isMissingSelectedFlow) {
            setSelectedFlow(null);
            return;
          }
          setDiagnostics(err.diagnostics);
          setNetworkError(null);
        } else {
          setNetworkError(
            err instanceof Error ? err.message : "Failed to connect to analysis backend."
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }, delay);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [source, selectedFlow, percentile, compileTick]);

  const toggleLeftPanel = useCallback((): void => {
    setLeftOpen((prev) => !prev);
    setLayoutEpoch((n) => n + 1);
  }, []);

  const toggleRightPanel = useCallback((): void => {
    setRightOpen((prev) => !prev);
    setLayoutEpoch((n) => n + 1);
  }, []);

  const handleCompileNow = useCallback((): void => {
    prevSourceRef.current = source;
    setCompileTick((n) => n + 1);
  }, [source]);

  const handleSelectPreset = (preset: DslPreset): void => {
    setProjectName(preset.name);
    setSelectedPresetKey(`preset:${preset.id}`);
    setSelectedFlow(null);
    setAvailableFlows([]);
    setDiagnostics([]);
    setSource(preset.source);
  };

  const handleSelectSavedProject = (project: SavedProject): void => {
    setProjectName(project.name);
    setSelectedPresetKey(`saved:${project.id}`);
    setSelectedFlow(null);
    setAvailableFlows([]);
    setDiagnostics([]);
    setSource(project.source);
  };

  const handleNewSchema = (): void => {
    const newName = `schema-${savedProjects.length + 1}`;
    setProjectName(newName);
    setSelectedPresetKey("custom");
    setSelectedFlow(null);
    setAvailableFlows([]);
    setDiagnostics([]);
    setSource(NEW_SCHEMA_TEMPLATE);
    setLeftOpen(true);
  };

  const handleSaveProject = (): void => {
    const cleanName = projectName.trim().replace(/[^a-zA-Z0-9_-]+/g, "-") || "architecture";
    setProjectName(cleanName);

    const entry: SavedProject = {
      id: cleanName,
      name: cleanName,
      source,
      updatedAt: new Date().toISOString(),
    };

    const updated = [entry, ...savedProjects.filter((p) => p.id !== cleanName)];
    setSavedProjects(updated);
    setSelectedPresetKey(`saved:${entry.id}`);
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
    } catch {
      // Ignore storage quota errors
    }

    const blob = new Blob([source], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${cleanName}.slaf`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);

    setJustSaved(true);
    window.setTimeout(() => setJustSaved(false), 1800);
  };

  const handleInsertSnippet = (snippet: string): void => {
    setSource((prev) => `${prev.trimEnd()}\n${snippet}\n`);
    setLeftOpen(true);
  };

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-950 text-slate-100">
      <header className="flex h-12 shrink-0 items-center justify-between gap-3 border-b border-slate-800 bg-slate-900 px-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-sky-500/20 text-sky-400">
            <Cpu className="h-4 w-4" />
          </div>
          <span className="whitespace-nowrap text-sm font-bold tracking-tight text-white">
            ArchSim
          </span>

          <div className="h-4 w-px bg-slate-700" />

          <input
            type="text"
            aria-label="Project Name"
            value={projectName}
            onChange={(e) => setProjectName(e.target.value)}
            placeholder="project-name"
            className="w-44 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={toggleLeftPanel}
            className={`flex items-center gap-1 whitespace-nowrap rounded-md border px-2 py-1 font-medium transition ${
              leftOpen
                ? "border-sky-500/60 bg-sky-500/15 text-sky-200"
                : "border-slate-700 bg-slate-800 text-slate-400 hover:text-white"
            }`}
          >
            <PanelLeft className="h-3.5 w-3.5" />
            <span>Editor</span>
          </button>
          <button
            type="button"
            onClick={handleNewSchema}
            className="flex shrink-0 items-center gap-1 whitespace-nowrap rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-sky-500 hover:text-white"
          >
            <FilePlus2 className="h-3.5 w-3.5 text-sky-400" />
            <span>New</span>
          </button>

          <button
            type="button"
            onClick={handleSaveProject}
            className="flex shrink-0 items-center gap-1 whitespace-nowrap rounded-md border border-emerald-600/60 bg-emerald-500/15 px-2.5 py-1 text-xs font-medium text-emerald-200 hover:bg-emerald-500/25"
          >
            {justSaved ? (
              <>
                <Check className="h-3.5 w-3.5 text-emerald-400" />
                <span>Saved</span>
              </>
            ) : (
              <>
                <Save className="h-3.5 w-3.5 text-emerald-400" />
                <span>Save .slaf</span>
              </>
            )}
          </button>
        </div>

        <div className="flex shrink-0 items-center gap-2 text-xs">
          {isLoading && (
            <span className="flex items-center gap-1 whitespace-nowrap text-sky-400">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>Analyzing</span>
            </span>
          )}
          {networkError && (
            <span className="flex items-center gap-1 whitespace-nowrap rounded-md border border-red-800 bg-red-950/70 px-2 py-1 text-red-300">
              <WifiOff className="h-3.5 w-3.5" />
              <span>{networkError}</span>
            </span>
          )}

          <button
            type="button"
            onClick={toggleLeftPanel}
            className={`flex items-center gap-1 whitespace-nowrap rounded-md border px-2 py-1 font-medium transition ${
              leftOpen
                ? "border-sky-500/60 bg-sky-500/15 text-sky-200"
                : "border-slate-700 bg-slate-800 text-slate-400 hover:text-white"
            }`}
          >
            <PanelLeft className="h-3.5 w-3.5" />
            <span>Editor</span>
          </button>

          <button
            type="button"
            onClick={toggleRightPanel}
            className={`flex items-center gap-1 whitespace-nowrap rounded-md border px-2 py-1 font-medium transition ${
              rightOpen
                ? "border-emerald-500/60 bg-emerald-500/15 text-emerald-200"
                : "border-slate-700 bg-slate-800 text-slate-400 hover:text-white"
            }`}
          >
            <PanelRight className="h-3.5 w-3.5" />
            <span>Metrics</span>
          </button>
        </div>
      </header>

      <main className="flex min-h-0 flex-1 overflow-hidden">
        {leftOpen && (
          <DslEditor
            source={source}
            selectedPresetKey={selectedPresetKey}
            savedProjects={savedProjects}
            diagnostics={diagnostics}
            isLoading={isLoading}
            onChange={(val) => {
              setSource(val);
              setSelectedPresetKey("custom");
            }}
            onCompileNow={handleCompileNow}
            onSelectPreset={handleSelectPreset}
            onSelectSavedProject={handleSelectSavedProject}
            onCollapse={toggleLeftPanel}
          />
        )}

        <ArchitectureCanvas
          graph={analysis?.graph ?? null}
          percentile={percentile}
          direction={layoutDirection}
          layoutEpoch={layoutEpoch}
          isStale={diagnostics.length > 0 && analysis !== null}
          catalog={catalog}
          leftOpen={leftOpen}
          rightOpen={rightOpen}
          onToggleLeft={toggleLeftPanel}
          onToggleRight={toggleRightPanel}
          onToggleDirection={() =>
            setLayoutDirection((prev) => (prev === "LR" ? "TB" : "LR"))
          }
          onInsertSnippet={handleInsertSnippet}
        />

        {rightOpen && (
          <MetricsDashboard
            analysis={analysis}
            availableFlows={availableFlows}
            selectedFlow={selectedFlow}
            percentile={percentile}
            onSelectFlow={setSelectedFlow}
            onSelectPercentile={setPercentile}
            onCollapse={toggleRightPanel}
          />
        )}
      </main>
    </div>
  );
};

export default App;