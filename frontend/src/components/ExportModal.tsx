import { useEffect, useState, type FC } from "react";
import { Check, Copy, Download, FileCode2, Loader2, X } from "lucide-react";
import { exportArtifact } from "../api/client";
import type { ExportFormat, ExportResponse, Percentile } from "../types/analysis";

export interface ExportModalProps {
  source: string;
  activeFlow: string | null;
  percentile: Percentile;
  onClose: () => void;
}

const FORMAT_TABS: Array<{ id: ExportFormat; label: string; ext: string }> = [
  { id: "adr", label: "ADR + Mermaid", ext: ".md" },
  { id: "compose", label: "Docker Compose", ext: ".yml" },
  { id: "prometheus", label: "Prometheus SLO", ext: ".yml" },
  { id: "terraform", label: "Terraform", ext: ".tf" },
  { id: "k8s", label: "Kubernetes", ext: ".yml" },
];

export const ExportModal: FC<ExportModalProps> = ({
  source,
  activeFlow,
  percentile,
  onClose,
}) => {
  const [activeFormat, setActiveFormat] = useState<ExportFormat>("adr");
  const [artifact, setArtifact] = useState<ExportResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copied, setCopied] = useState<boolean>(false);

  useEffect(() => {
    const controller = new AbortController();
    setIsLoading(true);
    setErrorMsg(null);

    exportArtifact(
      {
        source,
        format: activeFormat,
        flow: activeFlow,
        percentile,
      },
      controller.signal
    )
      .then((res) => {
        setArtifact(res);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setArtifact(null);
        setErrorMsg(err instanceof Error ? err.message : "Failed to generate export artifact.");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      });

    return () => controller.abort();
  }, [activeFormat, source, activeFlow, percentile]);

  const handleCopy = async (): Promise<void> => {
    if (!artifact) return;
    try {
      await navigator.clipboard.writeText(artifact.content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Fallback ignored if clipboard permissions are blocked
    }
  };

  const handleDownload = (): void => {
    if (!artifact) return;
    const blob = new Blob([artifact.content], { type: `${artifact.content_type};charset=utf-8` });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = artifact.filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
      <div className="flex h-[82vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 text-slate-100 shadow-2xl">
        <div className="flex shrink-0 items-center justify-between border-b border-slate-800 px-4 py-3">
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-sky-500/20 text-sky-400">
              <FileCode2 className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-100">Export DevOps Artifacts</h3>
              <p className="text-[11px] text-slate-400">
                Compile your validated .slaf model into ADRs, Compose, Prometheus SLOs, or IaC skeletons
              </p>
            </div>
          </div>

          <button
            type="button"
            aria-label="Close Export Modal"
            onClick={onClose}
            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-950/60 px-4 py-2">
          <div className="flex flex-wrap gap-1.5">
            {FORMAT_TABS.map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveFormat(tab.id)}
                className={`rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                  activeFormat === tab.id
                    ? "border-sky-500 bg-sky-500/20 text-sky-200"
                    : "border-slate-800 bg-slate-900 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                }`}
              >
                <span>{tab.label}</span>
                <span className="ml-1 font-mono text-[10px] opacity-70">{tab.ext}</span>
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={!artifact || isLoading}
              onClick={handleCopy}
              className="flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-sky-500 hover:text-white disabled:opacity-40"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-400" />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5 text-sky-400" />
                  <span>Copy</span>
                </>
              )}
            </button>

            <button
              type="button"
              disabled={!artifact || isLoading}
              onClick={handleDownload}
              className="flex items-center gap-1 rounded-md bg-emerald-500 px-3 py-1 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-40"
            >
              <Download className="h-3.5 w-3.5" />
              <span>Download {artifact?.filename ?? ""}</span>
            </button>
          </div>
        </div>

        <div className="min-h-0 flex-1 overflow-auto bg-[#0b1120] p-4">
          {isLoading ? (
            <div className="flex h-full items-center justify-center gap-2 text-xs text-sky-400">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Generating {activeFormat} artifact...</span>
            </div>
          ) : errorMsg ? (
            <div className="rounded-xl border border-red-800 bg-red-950/60 p-4 text-xs text-red-200">
              {errorMsg}
            </div>
          ) : artifact ? (
            <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-slate-200">
              {artifact.content}
            </pre>
          ) : null}
        </div>
      </div>
    </div>
  );
};