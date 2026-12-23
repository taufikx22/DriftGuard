import { useEffect } from "react";
import { ArrowRight, ExternalLink, X } from "lucide-react";
import { DriftGuardLogo } from "./DriftGuardLogo";

export type ScenarioKey = "groq" | "nvidia" | "masking" | "incidents";

interface WelcomeBriefModalProps {
  open: boolean;
  liveProviders: string[];
  onClose: () => void;
  onStartTour: () => void;
  onSelectScenario: (scenario: ScenarioKey) => void;
}

const SCENARIOS: Array<{
  key: ScenarioKey;
  index: string;
  title: string;
  badge: string;
  tone: "LIVE" | "BLOCK" | "INFO";
  note: string;
}> = [
  {
    key: "groq",
    index: "1",
    title: "Live LLM Gate · Groq",
    badge: "LIVE API",
    tone: "LIVE",
    note: "Real qwen/qwen3.8-27b vs openai/gpt-oss-120b evaluation on the frozen live_smoke corpus.",
  },
  {
    key: "nvidia",
    index: "2",
    title: "Live LLM Gate · NVIDIA",
    badge: "LIVE API",
    tone: "LIVE",
    note: "Real Groq vs nvidia/nemotron-3.5-lightning-30b-a3b catching latency SLO, schema, & timeout faults.",
  },
  {
    key: "masking",
    index: "3",
    title: "Fault Benchmark: Hidden Hindi Masking",
    badge: "REF · BLOCK",
    tone: "BLOCK",
    note: "Deterministic fault-injection test (7/7 suite): aggregate metrics hide severe Hindi slice regression.",
  },
  {
    key: "incidents",
    index: "4",
    title: "Production Incident Feedback Loop",
    badge: "LOOP",
    tone: "INFO",
    note: "See a PII-redacted production failure promoted into a permanent regression case and replayed.",
  },
];

export function WelcomeBriefModal({
  open,
  liveProviders,
  onClose,
  onStartTour,
  onSelectScenario,
}: WelcomeBriefModalProps) {
  useEffect(() => {
    if (!open) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const hasLive = liveProviders.length > 0;

  return (
    <div className="dg-modal-backdrop" role="presentation" onClick={onClose}>
      <div
        className="dg-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="dg-welcome-title"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="dg-modal-header">
          <div className="dg-modal-brand">
            <DriftGuardLogo size={22} />
            <div>
              <h2 id="dg-welcome-title" className="dg-modal-title">
                Welcome to DriftGuard
              </h2>
              <div className="dg-modal-sub">
                AI REGRESSION DETECTION &amp; CI RELEASE-GATING WORKBENCH
              </div>
            </div>
          </div>
          <button
            type="button"
            className="dg-modal-close"
            aria-label="Close briefing modal"
            onClick={onClose}
          >
            <X size={16} />
          </button>
        </div>

        <div className="dg-modal-body">
          <p className="dg-modal-thesis">
            An AI change that raises average quality can still break high-risk slices, leak PII,
            or double unit cost. DriftGuard executes <strong>real external LLM evaluations</strong>{" "}
            against a versioned bilingual (English/Hindi) corpus, applies a 5-layer policy gate,
            and verifies every release with deterministic fault-injection benchmarks.
          </p>

          <div className="dg-snapshot-strip" aria-label="Verified portfolio snapshot">
            <div className="dg-snapshot-cell">
              <div className="dg-snapshot-val">
                {hasLive ? liveProviders.length : 0} Live
              </div>
              <div className="dg-snapshot-lbl">
                {hasLive ? liveProviders.join(" · ") : "API Providers Ready"}
              </div>
            </div>
            <div className="dg-snapshot-cell">
              <div className="dg-snapshot-val">7 / 7</div>
              <div className="dg-snapshot-lbl">Fault Tests Blocked</div>
            </div>
            <div className="dg-snapshot-cell">
              <div className="dg-snapshot-val">320</div>
              <div className="dg-snapshot-lbl">Cases · 11 Slices</div>
            </div>
            <div className="dg-snapshot-cell">
              <div className="dg-snapshot-val">QWK 0.853</div>
              <div className="dg-snapshot-lbl">Calibrated Judge</div>
            </div>
          </div>

          <div>
            <div className="dg-modal-section-label">Jump to Scenario</div>
            <div className="dg-scenario-grid">
              {SCENARIOS.map((sc) => (
                <button
                  key={sc.key}
                  type="button"
                  className="dg-scenario-card"
                  onClick={() => onSelectScenario(sc.key)}
                >
                  <div className="dg-scenario-top">
                    <span className="dg-scenario-title">
                      {sc.index}. {sc.title}
                    </span>
                    <span
                      className={`dg-badge ${
                        sc.tone === "LIVE"
                          ? "dg-badge-live"
                          : sc.tone === "BLOCK"
                            ? "dg-badge-BLOCK"
                            : "dg-badge"
                      }`}
                    >
                      {sc.badge}
                    </span>
                  </div>
                  <div className="dg-scenario-note">{sc.note}</div>
                </button>
              ))}
            </div>
          </div>

          <div className="dg-modal-footnote">
            <span className="dg-badge dg-badge-live" style={{ flexShrink: 0 }}>
              LIVE API
            </span>
            <span>
              Runs tagged <strong>LIVE API</strong> execute real inference against external LLM
              providers (Groq / NVIDIA) with automatic PII redaction; the secondary{" "}
              <strong>REF</strong> suite provides 7 deterministic fault-injection tests for CI
              verification.
            </span>
          </div>
        </div>

        <div className="dg-modal-footer">
          <a href="/docs" target="_blank" rel="noreferrer" className="dg-modal-link">
            View Architecture &amp; API Docs <ExternalLink size={12} />
          </a>
          <div className="dg-controls">
            <button type="button" className="dg-btn" onClick={onClose}>
              Explore Freely
            </button>
            <button type="button" className="dg-btn dg-btn-primary" onClick={onStartTour}>
              Start 60-Second Guided Tour <ArrowRight size={13} />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
