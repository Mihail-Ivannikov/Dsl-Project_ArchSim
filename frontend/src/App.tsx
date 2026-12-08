import { useCallback, useEffect, useRef, useState, type FC } from "react";
import {
  Check,
  Cpu,
  Download,
  FilePlus2,
  Loader2,
  PanelLeft,
  PanelRight,
  Pin,
  PinOff,
  Save,
  WifiOff,
} from "lucide-react";
import {
  analyzeArchitecture,
  ApiDiagnosticsError,
  compareArchitectures,
  fetchCatalog,
} from "./api/client";
import { ArchitectureCanvas } from "./components/ArchitectureCanvas";
import { DslEditor } from "./components/DslEditor";
import { ExportModal } from "./components/ExportModal";
import { MetricsDashboard } from "./components/MetricsDashboard";
import { DSL_PRESETS, type DslPreset } from "./data/presets";
import type {
  AnalyzeResponse,
  CatalogResponse,
  CompareResponse,
  DiagnosticItem,
  LayoutDirection,
  Percentile,
  SavedProject,
} from "./types/analysis";
import {
  buildUniqueNodeName,
  extractDeclaredNodeNames,
  isSyntaxReadyForFastCompile,
} from "./utils/slafHints";
import * as slafPatcher from "./utils/slafPatcher";

const FAST_DEBOUNCE_MS = 600;
const GRACE_DEBOUNCE_MS = 2200;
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

  // Manual canvas coordinates mapping to coexist with Dagre
  const [userPositions, setUserPositions] = useState<Record<string, { x: number; y: number }>>({});

  const [leftOpen, setLeftOpen] = useState<boolean>(true);
  const [rightOpen, setRightOpen] = useState<boolean>(true);
  const [layoutEpoch, setLayoutEpoch] = useState<number>(0);

  const [autoCompile, setAutoCompile] = useState<boolean>(true);
  const [compileTick, setCompileTick] = useState<number>(0);
  const [isWaitingToCompile, setIsWaitingToCompile] = useState<boolean>(false);

  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null);
  const [diagnostics, setDiagnostics] = useState<DiagnosticItem[]>([]);
  const [networkError, setNetworkError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);

  const [pinnedBaseline, setPinnedBaseline] = useState<{ name: string; source: string } | null>(
    null
  );
  const [comparison, setComparison] = useState<CompareResponse | null>(null);
  const [showExportModal, setShowExportModal] = useState<boolean>(false);

  const latestValidSourceRef = useRef<string>(source);
  const isFirstMountRef = useRef<boolean>(true);
  const prevCompileTickRef = useRef<number>(compileTick);
  const prevFlowRef = useRef<string | null>(selectedFlow);
  const prevPctRef = useRef<Percentile>(percentile);

  useEffect(() => {
    const controller = new AbortController();
    fetchCatalog(controller.signal)
      .then((data) => setCatalog(data))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setNetworkError("Unable to reach ArchSim API backend.");
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const isInitial = isFirstMountRef.current;
    isFirstMountRef.current = false;

    const immediateTrigger =
      isInitial ||
      compileTick !== prevCompileTickRef.current ||
      selectedFlow !== prevFlowRef.current ||
      percentile !== prevPctRef.current;

    prevCompileTickRef.current = compileTick;
    prevFlowRef.current = selectedFlow;
    prevPctRef.current = percentile;

    if (!immediateTrigger && !autoCompile) {
      setIsWaitingToCompile(false);
      return;
    }

    let delay = 0;
    if (!immediateTrigger) {
      const ready = isSyntaxReadyForFastCompile(source);
      delay = ready ? FAST_DEBOUNCE_MS : GRACE_DEBOUNCE_MS;
      setIsWaitingToCompile(!ready);
    } else {
      setIsWaitingToCompile(false);
    }

    const controller = new AbortController();

    const timer = window.setTimeout(async () => {
      setIsWaitingToCompile(false);
      setIsLoading(true);
      try {
        const result = await analyzeArchitecture(
          { source, flow: selectedFlow, percentile },
          controller.signal
        );
        setAnalysis(result);
        latestValidSourceRef.current = source;
        setDiagnostics([]);
        setNetworkError(null);

        if (selectedFlow === null) {
          setAvailableFlows(result.flows.map((f) => f.flow_name));
        }
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === "AbortError") return;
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
  }, [source, selectedFlow, percentile, compileTick, autoCompile]);

  useEffect(() => {
    if (!pinnedBaseline || !analysis) {
      setComparison(null);
      return;
    }

    const controller = new AbortController();
    compareArchitectures(
      {
        baseline_source: pinnedBaseline.source,
        candidate_source: latestValidSourceRef.current,
        flow: selectedFlow,
        percentile,
      },
      controller.signal
    )
      .then((res) => setComparison(res))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
      });

    return () => controller.abort();
  }, [pinnedBaseline, analysis, selectedFlow, percentile]);

  const toggleLeftPanel = useCallback((): void => {
    setLeftOpen((prev) => !prev);
    setLayoutEpoch((n) => n + 1);
  }, []);

  const toggleRightPanel = useCallback((): void => {
    setRightOpen((prev) => !prev);
    setLayoutEpoch((n) => n + 1);
  }, []);

  const handleCompileNow = useCallback((): void => {
    setCompileTick((n) => n + 1);
  }, []);

  const handleResetLayout = useCallback((): void => {
    setUserPositions({});
    setLayoutEpoch((n) => n + 1);
  }, []);

  const handleNodePositionChange = useCallback(
    (id: string, pos: { x: number; y: number }): void => {
      setUserPositions((prev) => ({ ...prev, [id]: pos }));
    },
    []
  );

  // Bi-directional Visual Patching Operations
  const handleDropService = useCallback(
    (params: {
      provider: string;
      service: string;
      category: string;
      x: number;
      y: number;
    }): void => {
      const declared = extractDeclaredNodeNames(source);
      const baseName = `${params.provider.toUpperCase()}_${params.service.replace(/[^a-zA-Z0-9]+/g, "_")}`;
      const uniqueName = buildUniqueNodeName(baseName, declared);

      setUserPositions((prev) => ({ ...prev, [uniqueName]: { x: params.x, y: params.y } }));
      const updated = slafPatcher.insertNode(source, {
        name: uniqueName,
        provider: params.provider,
        service: params.service,
        port: params.category === "gateway" ? 443 : params.category === "compute" ? 8080 : null,
      });
      setSource(updated);
      setSelectedPresetKey("custom");
      setCompileTick((n) => n + 1);
    },
    [source]
  );

  const handleConnectEdge = useCallback(
    (params: {
      source: string;
      target: string;
      network?: string;
      latency?: number;
      addStepToFlow?: string | null;
    }): void => {
      const updated = slafPatcher.insertConnection(source, params);
      setSource(updated);
      setSelectedPresetKey("custom");
      setCompileTick((n) => n + 1);
    },
    [source]
  );

  const handleUpdateNodeAttr = useCallback(
    (nodeName: string, attr: string, value: string | number | null): void => {
      const updated = slafPatcher.updateNodeAttribute(source, nodeName, attr, value);
      setSource(updated);
      setSelectedPresetKey("custom");
      setCompileTick((n) => n + 1);
    },
    [source]
  );

  const handleRenameNode = useCallback(
    (oldName: string, newName: string): void => {
      const updated = slafPatcher.renameNode(source, oldName, newName);
      setUserPositions((prev) => {
        const next = { ...prev };
        if (next[oldName]) {
          next[newName] = next[oldName];
          delete next[oldName];
        }
        return next;
      });
      setSource(updated);
      setSelectedPresetKey("custom");
      setCompileTick((n) => n + 1);
    },
    [source]
  );

  const handleDeleteNode = useCallback(
    (nodeName: string): void => {
      const updated = slafPatcher.deleteNodeCascade(source, nodeName);
      setUserPositions((prev) => {
        const next = { ...prev };
        delete next[nodeName];
        return next;
      });
      setSource(updated);
      setSelectedPresetKey("custom");
      setCompileTick((n) => n + 1);
    },
    [source]
  );

  const handleUpdateEdge = useCallback(
    (
      sourceNode: string,
      targetNode: string,
      network: string | null,
      latency: number | null
    ): void => {
      const stripped = slafPatcher.deleteConnection(source, sourceNode, targetNode, false);
      const updated = slafPatcher.insertConnection(stripped, {
        source: sourceNode,
        target: targetNode,
        network: network ?? undefined,
        latency: latency ?? undefined,
      });
      setSource(updated);
      setSelectedPresetKey("custom");
      setCompileTick((n) => n + 1);
    },
    [source]
  );

  const handleDeleteEdge = useCallback(
    (sourceNode: string, targetNode: string): void => {
      const updated = slafPatcher.deleteConnection(source, sourceNode, targetNode, true);
      setSource(updated);
      setSelectedPresetKey("custom");
      setCompileTick((n) => n + 1);
    },
    [source]
  );

  const handleCreateFlow = useCallback(
    (params: {
      name: string;
      maxLatency?: number | null;
      maxBudget?: number | null;
      steps: Array<{ source: string; target: string }>;
    }): void => {
      const updated = slafPatcher.insertFlow(source, params);
      setSource(updated);
      setSelectedPresetKey("custom");
      setSelectedFlow(params.name);
      setCompileTick((n) => n + 1);
    },
    [source]
  );

  const handleSelectPreset = (preset: DslPreset): void => {
    setProjectName(preset.name);
    setSelectedPresetKey(`preset:${preset.id}`);
    setSelectedFlow(null);
    setAvailableFlows([]);
    setDiagnostics([]);
    setUserPositions({});
    setSource(preset.source);
    setCompileTick((n) => n + 1);
  };

  const handleSelectSavedProject = (project: SavedProject): void => {
    setProjectName(project.name);
    setSelectedPresetKey(`saved:${project.id}`);
    setSelectedFlow(null);
    setAvailableFlows([]);
    setDiagnostics([]);
    setUserPositions({});
    setSource(project.source);
    setCompileTick((n) => n + 1);
  };

  const handleNewBlankPage = (): void => {
    const newName = `blank-schema-${savedProjects.length + 1}`;
    setProjectName(newName);
    setSelectedPresetKey("custom");
    setSelectedFlow(null);
    setAvailableFlows([]);
    setDiagnostics([]);
    setUserPositions({});
    setSource("");
    setLeftOpen(true);
    setCompileTick((n) => n + 1);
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
      // Ignore quota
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
    setSource((prev) => (prev.trim() ? `${prev.trimEnd()}\n\n${snippet}\n` : `${snippet}\n`));
    setSelectedPresetKey("custom");
    setLeftOpen(true);
    setCompileTick((n) => n + 1);
  };

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-950 text-slate-100">
      <header className="flex h-12 shrink-0 items-center justify-between gap-3 border-b border-slate-800 bg-slate-900 px-3">
        <div className="flex min-w-0 items-center gap-2">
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
            className="w-40 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-xs text-slate-100 focus:border-sky-500 focus:outline-none sm:w-48"
          />

          <button
            type="button"
            onClick={handleNewBlankPage}
            title="Start a completely blank .slaf schema"
            className="flex shrink-0 items-center gap-1 whitespace-nowrap rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-sky-500 hover:text-white"
          >
            <FilePlus2 className="h-3.5 w-3.5 text-sky-400" />
            <span>Blank</span>
          </button>

          <button
            type="button"
            onClick={handleSaveProject}
            title="Save to browser and download .slaf file"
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

          <button
            type="button"
            disabled={!pinnedBaseline && (!analysis || diagnostics.length > 0)}
            onClick={() => {
              if (pinnedBaseline) {
                setPinnedBaseline(null);
                setComparison(null);
              } else {
                setPinnedBaseline({ name: projectName, source });
                setRightOpen(true);
              }
            }}
            title={
              pinnedBaseline
                ? `Unpin baseline (${pinnedBaseline.name})`
                : "Pin current valid architecture as what-if comparison baseline"
            }
            className={`flex shrink-0 items-center gap-1 whitespace-nowrap rounded-md border px-2.5 py-1 text-xs font-medium transition disabled:opacity-40 ${
              pinnedBaseline
                ? "border-indigo-500 bg-indigo-500/20 text-indigo-200 hover:bg-indigo-500/30"
                : "border-slate-700 bg-slate-800 text-slate-200 hover:border-indigo-500 hover:text-white"
            }`}
          >
            {pinnedBaseline ? (
              <>
                <PinOff className="h-3.5 w-3.5 text-indigo-400" />
                <span>Unpin</span>
              </>
            ) : (
              <>
                <Pin className="h-3.5 w-3.5 text-indigo-400" />
                <span>Pin Baseline</span>
              </>
            )}
          </button>

          <button
            type="button"
            disabled={!analysis || diagnostics.length > 0}
            onClick={() => setShowExportModal(true)}
            title="Export ADR, Docker Compose, Prometheus, Terraform, or Kubernetes artifacts"
            className="flex shrink-0 items-center gap-1 whitespace-nowrap rounded-md border border-sky-600/60 bg-sky-500/15 px-2.5 py-1 text-xs font-medium text-sky-200 hover:bg-sky-500/25 disabled:opacity-40"
          >
            <Download className="h-3.5 w-3.5 text-sky-400" />
            <span>Export</span>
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
            catalog={catalog}
            autoCompile={autoCompile}
            isWaitingToCompile={isWaitingToCompile}
            isLoading={isLoading}
            onChange={(val) => {
              setSource(val);
              setSelectedPresetKey("custom");
            }}
            onToggleAutoCompile={() => setAutoCompile((prev) => !prev)}
            onCompileNow={handleCompileNow}
            onInsertSnippet={handleInsertSnippet}
            onSelectPreset={handleSelectPreset}
            onSelectSavedProject={handleSelectSavedProject}
            onCollapse={toggleLeftPanel}
          />
        )}

        <ArchitectureCanvas
          source={source}
          graph={analysis?.graph ?? null}
          percentile={percentile}
          direction={layoutDirection}
          layoutEpoch={layoutEpoch}
          isStale={diagnostics.length > 0 && analysis !== null}
          catalog={catalog}
          findings={analysis?.findings ?? []}
          leftOpen={leftOpen}
          rightOpen={rightOpen}
          activeFlow={selectedFlow ?? analysis?.active_flow ?? null}
          userPositions={userPositions}
          onNodePositionChange={handleNodePositionChange}
          onResetLayout={handleResetLayout}
          onToggleLeft={toggleLeftPanel}
          onToggleRight={toggleRightPanel}
          onToggleDirection={() =>
            setLayoutDirection((prev) => (prev === "LR" ? "TB" : "LR"))
          }
          onDropService={handleDropService}
          onConnectEdge={handleConnectEdge}
          onUpdateNodeAttr={handleUpdateNodeAttr}
          onRenameNode={handleRenameNode}
          onDeleteNode={handleDeleteNode}
          onUpdateEdge={handleUpdateEdge}
          onDeleteEdge={handleDeleteEdge}
          onCreateFlow={handleCreateFlow}
          onInsertSnippet={handleInsertSnippet}
          onLoadStarterPreset={() => handleSelectPreset(DSL_PRESETS[0])}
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
            pinnedBaselineName={pinnedBaseline?.name ?? null}
            comparison={comparison}
            onUnpinBaseline={() => {
              setPinnedBaseline(null);
              setComparison(null);
            }}
          />
        )}
      </main>

      {showExportModal && (
        <ExportModal
          source={latestValidSourceRef.current}
          activeFlow={selectedFlow ?? analysis?.active_flow ?? null}
          percentile={percentile}
          onClose={() => setShowExportModal(false)}
        />
      )}
    </div>
  );
};

export default App;