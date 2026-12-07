import { useState, type FC } from "react";
import { Plus, Trash2, Workflow, X } from "lucide-react";

interface FlowBuilderModalProps {
  declaredNodeNames: string[];
  onSubmit: (params: {
    name: string;
    maxLatency?: number | null;
    maxBudget?: number | null;
    steps: Array<{ source: string; target: string }>;
  }) => void;
  onClose: () => void;
}

export const FlowBuilderModal: FC<FlowBuilderModalProps> = ({
  declaredNodeNames,
  onSubmit,
  onClose,
}) => {
  const [name, setName] = useState("UserJourney");
  const [maxLatency, setMaxLatency] = useState<string>("150");
  const [maxBudget, setMaxBudget] = useState<string>("80");
  const [steps, setSteps] = useState<Array<{ source: string; target: string }>>(() => {
    if (declaredNodeNames.length >= 2) {
      return [{ source: declaredNodeNames[0], target: declaredNodeNames[1] }];
    }
    return [];
  });

  const addStep = (): void => {
    if (declaredNodeNames.length >= 2) {
      setSteps((prev) => [
        ...prev,
        { source: declaredNodeNames[0], target: declaredNodeNames[1] },
      ]);
    }
  };

  const removeStep = (index: number): void => {
    setSteps((prev) => prev.filter((_, i) => i !== index));
  };

  const updateStep = (index: number, field: "source" | "target", value: string): void => {
    setSteps((prev) =>
      prev.map((s, i) => (i === index ? { ...s, [field]: value } : s))
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm">
      <div className="w-[420px] rounded-xl border border-slate-700 bg-slate-900 p-4 shadow-2xl">
        <div className="mb-3 flex items-center justify-between border-b border-slate-800 pb-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-200">
            <Workflow className="h-4 w-4 text-emerald-400" />
            <span>Create New Flow</span>
          </div>
          <button
            type="button"
            aria-label="Close dialog"
            onClick={onClose}
            className="rounded p-0.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-3 text-xs">
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-slate-400">Flow Identifier</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value.replace(/[^a-zA-Z0-9_]/g, ""))}
              className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-xs text-slate-100 focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-400">SLA Max (ms)</label>
              <input
                type="number"
                placeholder="150"
                value={maxLatency}
                onChange={(e) => setMaxLatency(e.target.value)}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-xs text-slate-100 focus:border-emerald-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-400">Budget Max ($/mo)</label>
              <input
                type="number"
                placeholder="80"
                value={maxBudget}
                onChange={(e) => setMaxBudget(e.target.value)}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-xs text-slate-100 focus:border-emerald-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label className="text-[11px] font-semibold text-slate-400">Sequential Execution Steps</label>
              <button
                type="button"
                onClick={addStep}
                disabled={declaredNodeNames.length < 2}
                className="flex items-center gap-1 rounded bg-emerald-500/20 px-2 py-0.5 text-[10px] font-semibold text-emerald-300 hover:bg-emerald-500 hover:text-slate-950 disabled:opacity-40"
              >
                <Plus className="h-3 w-3" />
                <span>Add Step</span>
              </button>
            </div>

            <div className="max-h-36 space-y-1.5 overflow-y-auto">
              {steps.map((step, idx) => (
                <div key={idx} className="flex items-center gap-1.5">
                  <select
                    aria-label={`Step ${idx + 1} Source`}
                    value={step.source}
                    onChange={(e) => updateStep(idx, "source", e.target.value)}
                    className="flex-1 rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-[11px] text-slate-200"
                  >
                    {declaredNodeNames.map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </select>
                  <span className="font-mono text-slate-500">→</span>
                  <select
                    aria-label={`Step ${idx + 1} Target`}
                    value={step.target}
                    onChange={(e) => updateStep(idx, "target", e.target.value)}
                    className="flex-1 rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-[11px] text-slate-200"
                  >
                    {declaredNodeNames.map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => removeStep(idx)}
                    className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-red-400"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-700"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={!name.trim() || steps.length === 0}
              onClick={() => {
                onSubmit({
                  name: name.trim(),
                  maxLatency: maxLatency.trim() ? parseInt(maxLatency, 10) : null,
                  maxBudget: maxBudget.trim() ? parseFloat(maxBudget) : null,
                  steps,
                });
                onClose();
              }}
              className="rounded bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-40"
            >
              Create Flow
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};