import { useEffect, useRef, useState, type FC } from "react";
import { Cpu, Loader2, WifiOff } from "lucide-react";
import {
  analyzeArchitecture,
  ApiDiagnosticsError,
  fetchCatalog,
} from "./api/client";
import { ArchitectureCanvas } from "./components/ArchitectureCanvas";
import { DslEditor } from "./components/DslEditor";
import { MetricsDashboard } from "./components/MetricsDashboard";
import { DSL_PRESETS, type DslPreset } from "./data/presets";
import type {
  AnalyzeResponse,
  CatalogResponse,
  DiagnosticItem,
  LayoutDirection,
  Percentile,
} from "./types/analysis";

const DEBOUNCE_MS = 300;

export const App: FC = () => {
  const [source, setSource] = useState<string>(DSL_PRESETS[0].source);
  const [selectedFlow, setSelectedFlow] = useState<string | null>(null);
  const [availableFlows, setAvailableFlows] = useState<string[]>([]);
  const [percentile, setPercentile] = useState<Percentile>("p95");
  const [layoutDirection, setLayoutDirection] = useState<LayoutDirection>("LR");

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
  }, [source, selectedFlow, percentile]);

  const handleSelectPreset = (preset: DslPreset): void => {
    setSelectedFlow(null);
    setAvailableFlows([]);
    setDiagnostics([]);
    setSource(preset.source);
  };

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-950 text-slate-100">
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-slate-800 bg-slate-900 px-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-sky-500/20 text-sky-400">
            <Cpu className="h-4 w-4" />
          </div>
          <div>
            <span className="text-sm font-bold tracking-tight text-white">
              ArchSim
            </span>
            <span className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">
              SLA-Flow v2
            </span>
          </div>
        </div>

        <div className="flex items-center gap-3 text-xs">
          {isLoading && (
            <span className="flex items-center gap-1.5 text-sky-400">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>Analyzing...</span>
            </span>
          )}
          {networkError && (
            <span className="flex items-center gap-1.5 rounded-md border border-red-800 bg-red-950/70 px-2.5 py-1 text-red-300">
              <WifiOff className="h-3.5 w-3.5" />
              <span>{networkError}</span>
            </span>
          )}
        </div>
      </header>

      <main className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[minmax(320px,30%)_1fr_minmax(320px,28%)]">
        <DslEditor
          source={source}
          diagnostics={diagnostics}
          onChange={setSource}
          onSelectPreset={handleSelectPreset}
        />

        <ArchitectureCanvas
          graph={analysis?.graph ?? null}
          percentile={percentile}
          direction={layoutDirection}
          isStale={diagnostics.length > 0 && analysis !== null}
          catalog={catalog}
          onToggleDirection={() =>
            setLayoutDirection((prev) => (prev === "LR" ? "TB" : "LR"))
          }
        />

        <MetricsDashboard
          analysis={analysis}
          availableFlows={availableFlows}
          selectedFlow={selectedFlow}
          percentile={percentile}
          onSelectFlow={setSelectedFlow}
          onSelectPercentile={setPercentile}
        />
      </main>
    </div>
  );
};

export default App;