import { useEffect } from "react";
import { ArrowLeft, ArrowRight, Loader2, Play, X } from "lucide-react";

export interface TourStep {
  id: string;
  targetId: string;
  title: string;
  copy: string;
}

export const TOUR_STEPS: TourStep[] = [
  {
    id: "rail",
    targetId: "ci-run-rail",
    title: "Live & Offline CI Run Rail",
    copy: "LIVE LLM RUNS sit at the top — real Groq and NVIDIA API evaluations stored in PostgreSQL/SQLite. Expand the secondary Offline Fault Suite below anytime to inspect all 7 deterministic CI fault-injection tests.",
  },
  {
    id: "gate",
    targetId: "gate-dimensions",
    title: "5-Layer Multi-Objective Gate",
    copy: "Instead of collapsing everything into one composite score, DriftGuard gates five dimensions independently. Missing required metrics (such as tool_accuracy) trigger a hard BLOCK — never silently treated as zero.",
  },
  {
    id: "rerun",
    targetId: "rerun-button",
    title: "Prove It's Live: Trigger a Real LLM Evaluation",
    copy: "No mocked responses — click Re-run Evaluation (or press below) to send the frozen smoke corpus to the active external LLM live, run all evaluators and statistical tests, and watch a fresh release decision land in real time (~15–25s).",
  },
  {
    id: "stats",
    targetId: "paired-metrics-and-masking",
    title: "Statistical Rigor & Simpson's Paradox",
    copy: "Binary checks use Exact McNemar tests; continuous scores use paired permutation & 95% bootstrap CIs. On the right, slice-masking detection catches severe segment regressions hidden by aggregate averages.",
  },
  {
    id: "slices",
    targetId: "slice-and-case-nav",
    title: "Slice & Case-Level Evidence",
    copy: "Drill into all 11 slice dimensions (language, risk, domain, adversarial) to pinpoint exactly where a candidate regressed — then inspect prompt-by-prompt output diffs in Case Evidence.",
  },
  {
    id: "loop",
    targetId: "interactive-tabs",
    title: "Closed-Loop Operations",
    copy: "Production failures are PII-redacted, promoted into permanent regression tests, and replayed against new candidates. Use Run Lab to compare live models directly and Judge & Data QA to audit evaluator drift.",
  },
];

export interface RerunTourStatus {
  running: boolean;
  completed: boolean;
  elapsedSec: string;
  runId: string;
  isLive: boolean;
  targetModelLabel: string;
  matchLabel: string;
}

interface GuidedTourDockProps {
  activeStepIndex: number | null;
  rerunStatus: RerunTourStatus;
  onTriggerRerun: () => void;
  onChangeStep: (index: number) => void;
  onClose: () => void;
}

export function GuidedTourDock({
  activeStepIndex,
  rerunStatus,
  onTriggerRerun,
  onChangeStep,
  onClose,
}: GuidedTourDockProps) {
  useEffect(() => {
    if (activeStepIndex === null) return;
    function onKeyDown(event: KeyboardEvent) {
      if (activeStepIndex === null) return;
      if (event.key === "Escape") {
        onClose();
      } else if (event.key === "ArrowRight") {
        if (activeStepIndex < TOUR_STEPS.length - 1) onChangeStep(activeStepIndex + 1);
      } else if (event.key === "ArrowLeft") {
        if (activeStepIndex > 0) onChangeStep(activeStepIndex - 1);
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [activeStepIndex, onChangeStep, onClose]);

  if (activeStepIndex === null) return null;

  const step = TOUR_STEPS[activeStepIndex];
  const isRerunStep = step.id === "rerun";
  const isFirst = activeStepIndex === 0;
  const isLast = activeStepIndex === TOUR_STEPS.length - 1;
  const stepCode = String(activeStepIndex + 1).padStart(2, "0");
  const totalCode = String(TOUR_STEPS.length).padStart(2, "0");

  let dynamicCopy = step.copy;
  if (isRerunStep) {
    if (rerunStatus.running) {
      dynamicCopy = rerunStatus.isLive
        ? `Calling ${rerunStatus.targetModelLabel} live over HTTPS… executing evaluators, statistical tests, and 5-layer policy gate (typically 15–30s on Groq, ~60–75s on NVIDIA).`
        : "Replaying frozen corpus against the deterministic local reference engine…";
    } else if (rerunStatus.completed) {
      dynamicCopy = rerunStatus.isLive
        ? `LIVE API VERIFIED — ${rerunStatus.targetModelLabel} completed in ${rerunStatus.elapsedSec}s (${rerunStatus.runId}), with ${rerunStatus.matchLabel}. Click Next to inspect slice-level evidence.`
        : `Verified — DriftGuard re-evaluated the corpus live in ${rerunStatus.elapsedSec}s, emitted ${rerunStatus.runId}, and confirmed ${rerunStatus.matchLabel}. Click Next to inspect slice-level evidence.`;
    } else if (rerunStatus.isLive && rerunStatus.targetModelLabel) {
      dynamicCopy = `No mocked responses — click Re-run Evaluation (or press below) to send the frozen smoke corpus to ${rerunStatus.targetModelLabel} live, run all evaluators and statistical tests, and watch a fresh release decision land in real time (~15–25s).`;
    }
  }

  return (
    <div className="dg-tour-dock" role="region" aria-label="Interactive guided tour">
      <div
        className="dg-tour-progress"
        aria-hidden="true"
        style={{ gridTemplateColumns: `repeat(${TOUR_STEPS.length}, 1fr)` }}
      >
        {TOUR_STEPS.map((s, idx) => (
          <span
            key={s.id}
            className={`dg-tour-seg ${idx <= activeStepIndex ? "filled" : ""}`}
          />
        ))}
      </div>

      <div className="dg-tour-header">
        <div className="dg-tour-meta">
          <span className="dg-tour-step">
            STEP {stepCode} / {totalCode}
          </span>
          <span className="dg-tour-title">{step.title}</span>
        </div>
        <button
          type="button"
          className="dg-modal-close"
          aria-label="Close guided tour"
          onClick={onClose}
        >
          <X size={15} />
        </button>
      </div>

      <p className="dg-tour-copy">{dynamicCopy}</p>

      <div className="dg-tour-footer">
        <span className="dg-tour-hint mono">← / → keys · Esc to exit</span>
        <div className="dg-controls">
          {isRerunStep && !rerunStatus.completed && (
            <button
              type="button"
              className="dg-btn dg-btn-sm dg-topbar-btn-demo"
              disabled={rerunStatus.running}
              onClick={onTriggerRerun}
            >
              {rerunStatus.running ? (
                <>
                  <Loader2 size={12} className="dg-spin" /> Running…
                </>
              ) : (
                <>
                  <Play size={11} />{" "}
                  {rerunStatus.isLive ? "Run Live LLM Evaluation" : "Run Live Re-evaluation"}
                </>
              )}
            </button>
          )}
          <button
            type="button"
            className="dg-btn dg-btn-sm"
            disabled={isFirst}
            onClick={() => onChangeStep(activeStepIndex - 1)}
          >
            <ArrowLeft size={12} /> Prev
          </button>
          <button
            type="button"
            className="dg-btn dg-btn-sm dg-btn-primary"
            onClick={() => (isLast ? onClose() : onChangeStep(activeStepIndex + 1))}
          >
            {isLast ? (
              "Finish Tour"
            ) : (
              <>
                Next <ArrowRight size={12} />
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
