import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Database,
  Download,
  FileText,
  FlaskConical,
  GitBranch,
  KeyRound,
  Loader2,
  Menu,
  Play,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
  X,
  XCircle,
  Zap,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, ApiError } from "./api";
import { DriftGuardLogo } from "./components/DriftGuardLogo";
import { GuidedTourDock, TOUR_STEPS, type RerunTourStatus } from "./components/GuidedTourDock";
import { InfoPopover } from "./components/InfoPopover";
import { WelcomeBriefModal, type ScenarioKey } from "./components/WelcomeBriefModal";
import type {
  AnalyticsResponse,
  CapabilitiesResponse,
  CaseDiffRow,
  DatasetInfo,
  DecisionStatus,
  JudgeCalibrationResponse,
  OverviewResponse,
  ProductionIncident,
  ReleaseDecisionReport,
  SystemManifest,
} from "./types";

type TabKey = "overview" | "slices" | "cases" | "lab" | "incidents" | "calibration" | "analytics";
type RuleFilter = "all" | "hard_policy" | "practical_threshold" | "critical_slice";
type SqlPreset = "cost" | "high_risk" | "blocked_prompts";

const NAV_ITEMS: Array<{ key: TabKey; label: string; icon: typeof Zap }> = [
  { key: "overview", label: "Release Gate", icon: Zap },
  { key: "slices", label: "Slice Regressions", icon: TrendingUp },
  { key: "cases", label: "Case Evidence", icon: FileText },
  { key: "lab", label: "Run Lab", icon: FlaskConical },
  { key: "incidents", label: "Incidents Loop", icon: GitBranch },
  { key: "calibration", label: "Judge & Data QA", icon: BarChart3 },
  { key: "analytics", label: "SQL & Telemetry", icon: Database },
];

const DEMO_DATASETS = new Set(["live_smoke", "smoke", "critical"]);
const WELCOME_STORAGE_KEY = "driftguard_welcome_seen_v1";

function fmt(val: number | null | undefined, digits = 4): string {
  if (val === null || val === undefined) return "MISSING";
  return val.toFixed(digits);
}

function fmtDelta(val: number | null | undefined): string {
  if (val === null || val === undefined) return "N/A";
  return `${val >= 0 ? "+" : ""}${val.toFixed(4)}`;
}

function shortDate(iso: string): string {
  return iso.slice(0, 10);
}

interface RerunReceipt {
  newDecisionId: string;
  newRunId: string;
  datasetVersion: string;
  candidateVersion: string;
  elapsedSec: string;
  timestamp: string;
  isLive: boolean;
  baselineReused: boolean;
  providerModelLabel: string;
  deterministicMatch: boolean;
  prevDecision: DecisionStatus;
  newDecision: DecisionStatus;
  prevQualityDelta: number | null;
  newQualityDelta: number | null;
  qualityDrift: number | null;
  prevP95Ratio: number | null;
  newP95Ratio: number | null;
  policyHash: string;
}

interface RerunNotice {
  kind: "rate_limited" | "missing_live_key" | "read_only";
  message: string;
}

function pickPreferredLiveDecision(
  decisions: ReleaseDecisionReport[],
  configuredProviders: string[],
  systemMap: Map<string, SystemManifest>
): ReleaseDecisionReport | undefined {
  const allowed = new Set(configuredProviders);
  const liveRuns = decisions.filter((d) => decisionIsLive(d, systemMap));
  const eligible =
    allowed.size > 0
      ? liveRuns.filter((d) => {
          const prov =
            d.candidate_provider || systemMap.get(d.candidate_version)?.model_provider || "";
          return allowed.has(prov);
        })
      : liveRuns;
  const pool = eligible.length > 0 ? eligible : liveRuns;
  // Prefer fastest Groq comparison over slower NVIDIA comparisons.
  return (
    pool.find((d) => d.candidate_version === "live_groq_gpt_oss_120b") ??
    pool.find((d) => (d.candidate_provider || "").includes("groq")) ??
    pool[0]
  );
}

function decisionIsLive(
  d: ReleaseDecisionReport | null | undefined,
  systemMap: Map<string, SystemManifest>
): boolean {
  if (!d) return false;
  if (typeof d.is_live_provider === "boolean" && (d.candidate_model || d.baseline_model)) {
    return d.is_live_provider;
  }
  return Boolean(
    systemMap.get(d.candidate_version)?.is_live_provider ||
      systemMap.get(d.baseline_version)?.is_live_provider
  );
}

function datasetKeyFromVersion(datasetVersion: string): string {
  if (datasetVersion.includes("live-smoke")) return "live_smoke";
  if (datasetVersion.includes("critical")) return "critical";
  if (datasetVersion.includes("smoke")) return "smoke";
  return "";
}

function detectFaultTarget(d: ReleaseDecisionReport): string | undefined {
  if (d.injected_fault && d.injected_fault.startsWith("evaluator_crash:")) {
    return d.injected_fault.split(":")[1];
  }
  return undefined;
}

function GateBadge({ status, label }: { status: DecisionStatus; label?: string }) {
  return (
    <span className={`dg-badge dg-badge-${status}`}>
      <span className={`dg-dot dg-dot-${status}`} />
      {label ?? status}
    </span>
  );
}

export default function App() {
  const [tab, setTab] = useState<TabKey>("overview");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [rerunning, setRerunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedMsg, setCopiedMsg] = useState<string | null>(null);

  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [capabilities, setCapabilities] = useState<CapabilitiesResponse | null>(null);
  const [decisions, setDecisions] = useState<ReleaseDecisionReport[]>([]);
  const [selectedDecisionId, setSelectedDecisionId] = useState<string>("");
  const [systems, setSystems] = useState<SystemManifest[]>([]);
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [calibration, setCalibration] = useState<JudgeCalibrationResponse | null>(null);
  const [incidents, setIncidents] = useState<ProductionIncident[]>([]);
  const [regCases, setRegCases] = useState<Array<{ case_id: string; incident_id: string; dataset_version: string }>>([]);
  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [policyData, setPolicyData] = useState<{ policy: Record<string, unknown>; policy_hash: string } | null>(null);
  const [spans, setSpans] = useState<Array<{ name: string; trace_id: string; status: string; duration_ms: number }>>([]);

  // Onboarding state (Welcome brief modal + 5-step guided tour)
  const [welcomeOpen, setWelcomeOpen] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem(WELCOME_STORAGE_KEY) !== "true";
    } catch {
      return false;
    }
  });
  const [tourStep, setTourStep] = useState<number | null>(null);

  // Release Gate UI controls
  const [expandMasked, setExpandMasked] = useState(false);
  const [ruleFilter, setRuleFilter] = useState<RuleFilter>("all");
  const [liveSectionOpen, setLiveSectionOpen] = useState(true);
  const [refSectionOpen, setRefSectionOpen] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [execStage, setExecStage] = useState(0);
  const [receipt, setReceipt] = useState<RerunReceipt | null>(null);
  const [rerunNotice, setRerunNotice] = useState<RerunNotice | null>(null);
  const [justRanId, setJustRanId] = useState<string | null>(null);
  const [flashKey, setFlashKey] = useState(0);

  // Case Evidence state (master-detail)
  const [caseRows, setCaseRows] = useState<CaseDiffRow[]>([]);
  const [caseFilter, setCaseFilter] = useState("all");
  const [caseSlice, setCaseSlice] = useState("");
  const [casesLoading, setCasesLoading] = useState(false);
  const [selectedCaseId, setSelectedCaseId] = useState<string>("");

  // Run Lab state (defaults to live free-tier providers first)
  const [labDataset, setLabDataset] = useState("live_smoke");
  const [labBaseline, setLabBaseline] = useState("live_groq_qwen38_27b");
  const [labCandidate, setLabCandidate] = useState("live_groq_gpt_oss_120b");
  const [labFault, setLabFault] = useState("");
  const [labIncludeIncidents, setLabIncludeIncidents] = useState(false);
  const [labRunning, setLabRunning] = useState(false);
  const [labMarkdown, setLabMarkdown] = useState("");

  // Incidents state
  const [writeApiKey, setWriteApiKey] = useState("");
  const [replayResults, setReplayResults] = useState<
    Record<string, { system_version: string; observed_output: string; passed: boolean; cited_doc_ids: string[] }>
  >({});

  // SQL presets
  const [sqlPreset, setSqlPreset] = useState<SqlPreset>("cost");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cap, ov, dec, sys, ds, cal, inc, an, pol, sp] = await Promise.all([
        api.capabilities(),
        api.overview(),
        api.decisions(),
        api.systems(),
        api.datasets(),
        api.judgeCalibration(),
        api.incidents(),
        api.analytics(),
        api.policy(),
        api.spans(),
      ]);
      setCapabilities(cap);
      setOverview(ov);
      setDecisions(dec.decisions);
      setSystems(sys.systems);
      setDatasets(ds.datasets);
      setCalibration(cal);
      setIncidents(inc.incidents);
      setRegCases(inc.regression_cases);
      setAnalytics(an);
      setPolicyData(pol);
      setSpans(sp.spans);

      const sysMap = new Map<string, SystemManifest>();
      for (const s of sys.systems) sysMap.set(s.system_version, s);

      // Default Run Lab selectors to configured live providers if Groq isn't set.
      const configured = cap.live_providers_configured;
      if (configured.includes("groq")) {
        setLabBaseline("live_groq_qwen38_27b");
        setLabCandidate("live_groq_gpt_oss_120b");
      } else if (configured.includes("nvidia")) {
        setLabBaseline("baseline_v17");
        setLabCandidate("live_nvidia_nemotron_30b");
      } else {
        setLabBaseline("baseline_v17");
        setLabCandidate("healthy_v18");
      }

      if (dec.decisions.length > 0) {
        const preferred =
          pickPreferredLiveDecision(dec.decisions, configured, sysMap) ?? dec.decisions[0];
        setSelectedDecisionId((prev) => prev || preferred.decision_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const activeDecision = useMemo(
    () => decisions.find((d) => d.decision_id === selectedDecisionId) ?? decisions[0] ?? null,
    [decisions, selectedDecisionId]
  );

  const systemMap = useMemo(() => {
    const map = new Map<string, SystemManifest>();
    for (const s of systems) map.set(s.system_version, s);
    return map;
  }, [systems]);

  const activeIsLive = decisionIsLive(activeDecision, systemMap);
  const activeProviderLabel = useMemo(() => {
    if (!activeDecision) return "";
    const candSys = systemMap.get(activeDecision.candidate_version);
    const provider = activeDecision.candidate_provider || candSys?.model_provider || "external";
    const model = activeDecision.candidate_model || candSys?.model_name || activeDecision.candidate_version;
    return model.startsWith(`${provider}/`) ? model : `${provider}/${model}`;
  }, [activeDecision, systemMap]);

  const liveDecisions = useMemo(
    () => decisions.filter((d) => decisionIsLive(d, systemMap)),
    [decisions, systemMap]
  );
  const refDecisions = useMemo(
    () => decisions.filter((d) => !decisionIsLive(d, systemMap)),
    [decisions, systemMap]
  );
  const liveProvidersConfigured = capabilities?.live_providers_configured ?? [];

  const loadCases = useCallback(async () => {
    if (!activeDecision) return;
    setCasesLoading(true);
    try {
      const resp = await api.decisionCases(activeDecision.decision_id, caseFilter, caseSlice);
      setCaseRows(resp.cases);
      setSelectedCaseId((prev) =>
        resp.cases.some((c) => c.case_id === prev) ? prev : resp.cases[0]?.case_id ?? ""
      );
    } catch {
      setCaseRows([]);
      setSelectedCaseId("");
    } finally {
      setCasesLoading(false);
    }
  }, [activeDecision, caseFilter, caseSlice]);

  useEffect(() => {
    if (tab === "cases" && activeDecision) {
      void loadCases();
    }
  }, [tab, activeDecision, loadCases]);

  const activeCase = useMemo(
    () => caseRows.find((r) => r.case_id === selectedCaseId) ?? caseRows[0] ?? null,
    [caseRows, selectedCaseId]
  );

  // Build slice delta array (deduplicated on quality metric)
  const sliceChartData = useMemo(() => {
    if (!activeDecision) return [];
    const seen = new Set<string>();
    return activeDecision.slice_comparisons
      .filter((s) => s.metric_name === "quality" && s.delta !== null && !seen.has(s.slice_key) && seen.add(s.slice_key))
      .map((s) => ({
        slice: s.slice_key,
        deltaPct: Number(((s.delta ?? 0) * 100).toFixed(2)),
        baseline: Number(((s.baseline_mean ?? 0) * 100).toFixed(1)),
        candidate: Number(((s.candidate_mean ?? 0) * 100).toFixed(1)),
        n: s.n_paired,
        pValue: s.p_value,
      }))
      .sort((a, b) => a.deltaPct - b.deltaPct);
  }, [activeDecision]);

  // Top masked slices with exact computed deltas for the amber chip bar
  const maskedSliceChips = useMemo(() => {
    if (!activeDecision) return [];
    const byKey = new Map<string, number | null>();
    for (const sc of activeDecision.slice_comparisons) {
      if (sc.metric_name === "quality") byKey.set(sc.slice_key, sc.delta);
    }
    return activeDecision.masked_slices
      .map((key) => ({ key, delta: byKey.get(key) ?? null }))
      .sort((a, b) => (a.delta ?? 0) - (b.delta ?? 0));
  }, [activeDecision]);

  // Rule checks filtered by layer (non-PASS shown first)
  const visibleRules = useMemo(() => {
    if (!activeDecision) return [];
    const filtered = activeDecision.checks.filter((c) => {
      if (ruleFilter === "all") return c.status !== "PASS";
      if (ruleFilter === "critical_slice") {
        return c.layer === "critical_slice" || c.layer === "slice_masking";
      }
      return c.layer === ruleFilter;
    });
    return filtered.sort((a, b) => {
      const rank = { BLOCK: 0, WARN: 1, PASS: 2 };
      return rank[a.status] - rank[b.status];
    });
  }, [activeDecision, ruleFilter]);

  const judgeChartData = useMemo(() => {
    if (!calibration) return [];
    return Object.entries(calibration.judges).map(([name, s]) => ({
      judge: name.replace("deterministic-", ""),
      cohensKappa: s.cohens_kappa,
      weightedKappa: s.quadratic_weighted_kappa,
      bias: s.mean_bias,
      exactAcc: s.exact_agreement,
    }));
  }, [calibration]);

  function dismissWelcome() {
    setWelcomeOpen(false);
    try {
      window.localStorage.setItem(WELCOME_STORAGE_KEY, "true");
    } catch {
      // Ignore storage restrictions in private browsing.
    }
  }

  function findDecisionForScenario(scenario: ScenarioKey): ReleaseDecisionReport | undefined {
    if (scenario === "groq") {
      return (
        decisions.find((d) => d.candidate_version === "live_groq_gpt_oss_120b") ??
        decisions.find((d) => decisionIsLive(d, systemMap) && (d.candidate_provider || "").includes("groq"))
      );
    }
    if (scenario === "nvidia") {
      return decisions.find((d) => d.candidate_version === "live_nvidia_nemotron_30b");
    }
    if (scenario === "masking") {
      return (
        decisions.find((d) => d.candidate_version === "hidden_hindi_regress_v19") ??
        decisions.find((d) => d.candidate_version === "slice_masking_v22") ??
        decisions.find((d) => d.slice_masking_detected)
      );
    }
    return undefined;
  }

  function handleSelectScenario(scenario: ScenarioKey) {
    dismissWelcome();
    setTourStep(null);
    if (scenario === "incidents") {
      setTab("incidents");
      return;
    }
    const target = findDecisionForScenario(scenario);
    if (target) {
      setSelectedDecisionId(target.decision_id);
      if (decisionIsLive(target, systemMap)) {
        setLiveSectionOpen(true);
      } else {
        setRefSectionOpen(true);
      }
    }
    setExpandMasked(false);
    setTab("overview");
  }

  function handleStartTour() {
    dismissWelcome();
    setTab("overview");
    setTourStep(0);
  }

  // Synchronize app tab, highlighted run, and scroll focus as the user steps through the tour.
  useEffect(() => {
    if (tourStep === null) return;
    const step = TOUR_STEPS[tourStep];
    if (!step) return;

    if (step.id === "rail") {
      setTab("overview");
      setSidebarOpen(true);
    } else if (step.id === "gate") {
      setTab("overview");
      setSidebarOpen(false);
      const demo =
        decisions.find((d) => d.candidate_version === "hidden_hindi_regress_v19") ??
        decisions.find((d) => d.candidate_version === "operational_regress_v20");
      if (demo) setSelectedDecisionId(demo.decision_id);
    } else if (step.id === "rerun") {
      setTab("overview");
      setSidebarOpen(false);
      // Prefer fastest configured LIVE API run; fall back to LOCAL REF only if no live keys exist.
      const preferredLive =
        liveProvidersConfigured.length > 0
          ? pickPreferredLiveDecision(decisions, liveProvidersConfigured, systemMap)
          : undefined;
      if (preferredLive) {
        setLiveSectionOpen(true);
        setSelectedDecisionId(preferredLive.decision_id);
      } else {
        const localFallback =
          decisions.find(
            (d) =>
              !decisionIsLive(d, systemMap) &&
              d.candidate_version === "healthy_v18" &&
              d.decision === "PASS" &&
              datasetKeyFromVersion(d.dataset_version) === "smoke"
          ) ??
          decisions.find(
            (d) => !decisionIsLive(d, systemMap) && datasetKeyFromVersion(d.dataset_version) !== ""
          );
        if (localFallback) {
          setRefSectionOpen(true);
          setSelectedDecisionId(localFallback.decision_id);
        }
      }
    } else if (step.id === "stats") {
      setTab("overview");
      setSidebarOpen(false);
    } else if (step.id === "slices") {
      setTab("slices");
      setSidebarOpen(false);
    } else if (step.id === "loop") {
      setTab("incidents");
      setSidebarOpen(false);
    }

    const timer = window.setTimeout(() => {
      const targetId =
        step.id === "rerun" && receipt ? "rerun-receipt" : step.targetId;
      const el = document.querySelector(`[data-tour-id="${targetId}"]`);
      if (el instanceof HTMLElement) {
        el.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    }, 90);
    return () => window.clearTimeout(timer);
    // Intentionally keyed on tourStep so switching runs manually isn't overridden.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tourStep]);

  const activeTourTargetId = useMemo(() => {
    if (tourStep === null) return null;
    const step = TOUR_STEPS[tourStep];
    if (!step) return null;
    if (step.id === "rerun" && receipt) return "rerun-receipt";
    return step.targetId;
  }, [tourStep, receipt]);

  function handleSelectDecision(id: string) {
    setSelectedDecisionId(id);
    setExpandMasked(false);
    setRerunNotice(null);
    if (justRanId && justRanId !== id) setJustRanId(null);
    if (receipt && receipt.newDecisionId !== id) setReceipt(null);
    setSidebarOpen(false);
  }

  function handleExportJson() {
    if (!activeDecision) return;
    const blob = new Blob([JSON.stringify(activeDecision, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `driftguard-${activeDecision.candidate_version}-${activeDecision.decision_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
    setCopiedMsg("Exported JSON");
    window.setTimeout(() => setCopiedMsg(null), 2000);
  }

  async function executeRerun(target: ReleaseDecisionReport) {
    const dsMatch = datasetKeyFromVersion(target.dataset_version);
    if (!dsMatch || !DEMO_DATASETS.has(dsMatch)) {
      await loadAll();
      return;
    }

    const prevQualityDelta =
      target.metric_comparisons.find((m) => m.metric_name === "quality")?.delta ?? null;
    const prevP95Ratio =
      typeof target.operational_summary.p95_latency_ratio === "number"
        ? target.operational_summary.p95_latency_ratio
        : null;
    const prevDecision = target.decision;
    const targetIsLive = decisionIsLive(target, systemMap);

    setRerunning(true);
    setRerunNotice(null);
    setReceipt(null);
    setError(null);
    setElapsedMs(0);
    setExecStage(1);

    const startTime = performance.now();
    const timer = window.setInterval(() => {
      const nowElapsed = performance.now() - startTime;
      setElapsedMs(nowElapsed);
      if (nowElapsed > 180) setExecStage((s) => Math.max(s, 2));
      if (nowElapsed > 450) setExecStage((s) => Math.max(s, 3));
    }, 60);

    try {
      const res = await api.compare({
        dataset: dsMatch,
        baseline_version: target.baseline_version,
        candidate_version: target.candidate_version,
        inject_evaluator_fault: detectFaultTarget(target),
      });
      const wallMs = performance.now() - startTime;
      setElapsedMs(wallMs);
      setExecStage(4);

      const newDec = res.decision;
      const newQualityDelta =
        newDec.metric_comparisons.find((m) => m.metric_name === "quality")?.delta ?? null;
      const newP95Ratio =
        typeof newDec.operational_summary.p95_latency_ratio === "number"
          ? newDec.operational_summary.p95_latency_ratio
          : null;
      const qualityDrift =
        prevQualityDelta !== null && newQualityDelta !== null
          ? Number((newQualityDelta - prevQualityDelta).toFixed(4))
          : null;
      const newIsLive = decisionIsLive(newDec, systemMap);
      const deterministicMatch =
        !newIsLive &&
        prevDecision === newDec.decision &&
        (qualityDrift === null || Math.abs(qualityDrift) < 0.0001);

      const candSys = systemMap.get(newDec.candidate_version);
      const providerModelLabel = newIsLive
        ? `${newDec.candidate_provider || candSys?.model_provider || "external"}/${newDec.candidate_model || candSys?.model_name || newDec.candidate_version}`
        : `local-reference/${newDec.candidate_version}`;

      setDecisions((prev) => [newDec, ...prev]);
      setSelectedDecisionId(newDec.decision_id);
      setJustRanId(newDec.decision_id);
      setFlashKey((k) => k + 1);
      setReceipt({
        newDecisionId: newDec.decision_id,
        newRunId: newDec.candidate_run_id,
        datasetVersion: newDec.dataset_version,
        candidateVersion: newDec.candidate_version,
        elapsedSec: (wallMs / 1000).toFixed(2),
        timestamp: new Date(newDec.decided_at).toLocaleTimeString(),
        isLive: newIsLive,
        baselineReused: Boolean(newDec.baseline_reused),
        providerModelLabel,
        deterministicMatch,
        prevDecision,
        newDecision: newDec.decision,
        prevQualityDelta,
        newQualityDelta,
        qualityDrift,
        prevP95Ratio,
        newP95Ratio,
        policyHash: newDec.policy_hash,
      });
      setOverview(await api.overview());

      if (tourStep !== null && TOUR_STEPS[tourStep]?.id === "rerun") {
        window.setTimeout(() => {
          document
            .querySelector('[data-tour-id="rerun-receipt"]')
            ?.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }, 80);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) {
        let retrySec = 60;
        let detailText = "Public demo live-rerun rate limit reached.";
        try {
          const parsed = JSON.parse(err.body) as { detail?: string; retry_after_seconds?: number };
          if (parsed.detail) detailText = parsed.detail.replace("live_rerun_rate_limited:", "").trim();
          if (typeof parsed.retry_after_seconds === "number") retrySec = parsed.retry_after_seconds;
        } catch {
          // Use fallback copy.
        }
        setRerunNotice({
          kind: "rate_limited",
          message: `Rate limit active (${detailText}). Please retry in ~${retrySec}s. All pre-computed live evaluations, slice charts, and case diffs remain available.`,
        });
      } else if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        setRerunNotice({
          kind: "read_only",
          message:
            "Public demo is in read-only mode (write API key protected). All pre-computed runs, slice regressions, case diffs, and JSON exports remain interactive.",
        });
      } else if (
        err instanceof ApiError &&
        (err.status === 400 || err.status === 503) &&
        (targetIsLive || err.body.includes("missing_live_provider_key") || err.body.includes("_API_KEY"))
      ) {
        setRerunNotice({
          kind: "missing_live_key",
          message:
            "No server-side API key is configured for this live provider. Add the key on the backend to enable live reruns, or run the deterministic offline fault suite.",
        });
      } else {
        setError(err instanceof Error ? err.message : String(err));
      }
    } finally {
      window.clearInterval(timer);
      setRerunning(false);
    }
  }

  async function handleRerunActive() {
    if (!activeDecision) return;
    await executeRerun(activeDecision);
  }

  async function handleSwitchToLocalAndRerun() {
    const localRun =
      decisions.find(
        (d) =>
          !decisionIsLive(d, systemMap) &&
          d.candidate_version === "healthy_v18" &&
          d.decision === "PASS" &&
          datasetKeyFromVersion(d.dataset_version) !== ""
      ) ??
      decisions.find(
        (d) =>
          !decisionIsLive(d, systemMap) &&
          datasetKeyFromVersion(d.dataset_version) !== "" &&
          !detectFaultTarget(d)
      );
    if (!localRun) {
      setRerunNotice(null);
      return;
    }
    setSelectedDecisionId(localRun.decision_id);
    setRerunNotice(null);
    await executeRerun(localRun);
  }

  async function handleRunComparison() {
    setLabRunning(true);
    setError(null);
    try {
      const res = await api.compare({
        dataset: labDataset,
        baseline_version: labBaseline,
        candidate_version: labCandidate,
        inject_evaluator_fault: labFault || undefined,
        include_promoted_incidents: labIncludeIncidents,
      });
      setLabMarkdown(res.markdown);
      setDecisions((prev) => [res.decision, ...prev]);
      setSelectedDecisionId(res.decision.decision_id);
      setOverview(await api.overview());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLabRunning(false);
    }
  }

  async function handlePromoteIncident(incidentId: string) {
    setError(null);
    try {
      await api.promoteIncident(incidentId, writeApiKey);
      const inc = await api.incidents();
      setIncidents(inc.incidents);
      setRegCases(inc.regression_cases);
      setOverview(await api.overview());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleReplay(incidentId: string, systemVersion: string) {
    setError(null);
    try {
      const res = await api.replayIncident(incidentId, systemVersion);
      setReplayResults((prev) => ({ ...prev, [`${incidentId}:${systemVersion}`]: res }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  // Extract metrics for Tier 2 unified 5-column gate bar
  const qComp = activeDecision?.metric_comparisons.find((m) => m.metric_name === "quality");
  const sComp = activeDecision?.metric_comparisons.find((m) => m.metric_name === "safety_compliance");
  const schComp = activeDecision?.metric_comparisons.find((m) => m.metric_name === "schema_validity");
  const missingReq = (activeDecision?.reasons ?? [])
    .filter((r) => r.startsWith("missing_required_metric:"))
    .map((r) => r.split(":")[1]);

  const op = activeDecision?.operational_summary ?? {};
  const bP95 = typeof op.baseline_p95_ms === "number" ? op.baseline_p95_ms : null;
  const cP95 = typeof op.candidate_p95_ms === "number" ? op.candidate_p95_ms : null;
  const p95Ratio = typeof op.p95_latency_ratio === "number" ? op.p95_latency_ratio : null;
  const bCps = typeof op.baseline_cost_per_success_usd === "number" ? op.baseline_cost_per_success_usd : null;
  const cCps = typeof op.candidate_cost_per_success_usd === "number" ? op.candidate_cost_per_success_usd : null;
  const costRatio = typeof op.cost_per_success_ratio === "number" ? op.cost_per_success_ratio : null;
  const cErrRate = typeof op.candidate_error_rate === "number" ? op.candidate_error_rate : 0;

  const verdictLabel =
    activeDecision?.decision === "BLOCK"
      ? "RELEASE BLOCKED"
      : activeDecision?.decision === "WARN"
        ? "RELEASE WARNING"
        : "RELEASE PASSED";

  const sqlQueryPreview: Record<SqlPreset, string> = {
    cost: `SELECT system_version,\n       SUM(cost_usd) / NULLIF(SUM(success_count), 0) AS cost_per_success_usd,\n       AVG(p95_latency_ms) AS avg_p95_latency_ms\nFROM evaluation_runs\nGROUP BY system_version\nORDER BY system_version;`,
    high_risk: `SELECT model_version,\n       AVG(score) AS avg_score,\n       COUNT(*) AS samples\nFROM slice_results\nWHERE slice = 'risk=high' AND metric_name = 'quality'\nGROUP BY model_version\nORDER BY avg_score DESC;`,
    blocked_prompts: `SELECT prompt_version,\n       COUNT(*) AS blocked_runs\nFROM release_decisions\nWHERE decision = 'BLOCK'\nGROUP BY prompt_version\nORDER BY blocked_runs DESC;`,
  };

  const rerunTourStatus: RerunTourStatus = useMemo(
    () => ({
      running: rerunning,
      completed: Boolean(receipt),
      elapsedSec: receipt?.elapsedSec ?? "0.00",
      runId: receipt?.newRunId ?? "",
      isLive: receipt ? receipt.isLive : activeIsLive,
      targetModelLabel: receipt?.providerModelLabel ?? activeProviderLabel,
      matchLabel: receipt?.isLive
        ? `verdict ${receipt.prevDecision} → ${receipt.newDecision}, Quality Δ ${fmtDelta(receipt.prevQualityDelta)} → ${fmtDelta(receipt.newQualityDelta)}`
        : receipt?.deterministicMatch
          ? "100% Deterministic Match"
          : "fresh verdict computed",
    }),
    [rerunning, receipt, activeIsLive, activeProviderLabel]
  );

  const visibleChips = expandMasked ? maskedSliceChips : maskedSliceChips.slice(0, 5);
  const hiddenChipCount = Math.max(0, maskedSliceChips.length - visibleChips.length);

  return (
    <div className="dg-shell">
      <div
        className={`dg-sidebar-backdrop ${sidebarOpen ? "open" : ""}`}
        onClick={() => setSidebarOpen(false)}
        aria-hidden="true"
      />

      {/* Persistent Left Sidebar (248px) */}
      <aside className={`dg-sidebar ${sidebarOpen ? "open" : ""}`} aria-label="DriftGuard navigation">
        <div className="dg-brand">
          <div className="dg-brand-lockup">
            <DriftGuardLogo size={24} />
            <div className="dg-brand-text">
              <span className="dg-brand-wordmark">DriftGuard</span>
              <span className="dg-brand-sub">AI Regression &amp; Release Control</span>
            </div>
          </div>
          <button
            type="button"
            className="dg-sidebar-close"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          >
            <X size={16} />
          </button>
        </div>

        <nav className="dg-nav" aria-label="Primary sections">
          {NAV_ITEMS.map(({ key, label, icon: Icon }) => {
            const isNavHighlighted =
              (activeTourTargetId === "slice-and-case-nav" && (key === "slices" || key === "cases")) ||
              (activeTourTargetId === "interactive-tabs" &&
                (key === "incidents" || key === "lab" || key === "calibration"));
            return (
              <button
                key={key}
                type="button"
                className={`dg-nav-item ${tab === key ? "active" : ""}`}
                data-tour-active={isNavHighlighted ? "true" : undefined}
                onClick={() => {
                  setTab(key);
                  setSidebarOpen(false);
                }}
              >
                <Icon size={15} strokeWidth={1.9} />
                <span>{label}</span>
              </button>
            );
          })}
        </nav>

        <div
          className="dg-rail"
          data-tour-id="ci-run-rail"
          data-tour-active={activeTourTargetId === "ci-run-rail" ? "true" : undefined}
        >
          <div className="dg-rail-list" role="listbox" aria-label="Evaluated candidate runs">
            {/* Primary Section: Live LLM Runs */}
            <button
              type="button"
              className="dg-rail-section-btn"
              onClick={() => setLiveSectionOpen((v) => !v)}
              aria-expanded={liveSectionOpen}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                {liveSectionOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                Live LLM Runs
              </span>
              <span className="mono">{liveDecisions.length}</span>
            </button>
            {liveSectionOpen &&
              liveDecisions.map((d) => {
                const isSelected = activeDecision?.decision_id === d.decision_id;
                const isJustRan = justRanId === d.decision_id;
                const prov =
                  d.candidate_provider || systemMap.get(d.candidate_version)?.model_provider || "live";
                const model =
                  d.candidate_model || systemMap.get(d.candidate_version)?.model_name || d.candidate_version;
                const displayModel = model.startsWith(`${prov}/`) ? model : `${prov}/${model}`;
                return (
                  <button
                    key={d.decision_id}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    className={`dg-run-row ${isSelected ? "active" : ""}`}
                    onClick={() => handleSelectDecision(d.decision_id)}
                  >
                    <div className="dg-run-row-top">
                      <span className="dg-run-name" title={displayModel}>
                        {d.candidate_version}
                      </span>
                      {isJustRan ? (
                        <span className="dg-just-ran-tag">JUST RAN</span>
                      ) : (
                        <span className="dg-rail-mode-tag dg-rail-mode-live">LIVE API</span>
                      )}
                    </div>
                    <div className="dg-run-row-bottom">
                      <span className="dg-run-dataset" title={displayModel}>
                        {displayModel}
                      </span>
                      <span className={`dg-status-dot-label dg-txt-${d.decision}`}>
                        <span className={`dg-dot dg-dot-${d.decision}`} />
                        {d.decision}
                      </span>
                    </div>
                  </button>
                );
              })}
            {liveSectionOpen && liveDecisions.length === 0 && !loading && (
              <div className="dg-rail-section-note">No live LLM runs recorded yet.</div>
            )}

            <div className="dg-rail-divider" />

            {/* Secondary Section: Offline Fault-Injection Suite (REF) */}
            <button
              type="button"
              className="dg-rail-section-btn"
              onClick={() => setRefSectionOpen((v) => !v)}
              aria-expanded={refSectionOpen}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                {refSectionOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                Offline Fault Suite (REF)
              </span>
              <span className="mono">{refDecisions.length}</span>
            </button>
            {refSectionOpen && (
              <>
                <div className="dg-rail-section-note">
                  Deterministic fault-injection benchmarks (no API keys)
                </div>
                {refDecisions.map((d) => {
                  const isSelected = activeDecision?.decision_id === d.decision_id;
                  const isJustRan = justRanId === d.decision_id;
                  return (
                    <button
                      key={d.decision_id}
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      className={`dg-run-row ${isSelected ? "active" : ""}`}
                      onClick={() => handleSelectDecision(d.decision_id)}
                    >
                      <div className="dg-run-row-top">
                        <span className="dg-run-name" title={d.candidate_version}>
                          {d.candidate_version}
                        </span>
                        {isJustRan ? (
                          <span className="dg-just-ran-tag">JUST RAN</span>
                        ) : (
                          isSelected && <span className="dg-run-active-tag">Active</span>
                        )}
                      </div>
                      <div className="dg-run-row-bottom">
                        <span className="dg-run-dataset">
                          {d.dataset_version.replace("v1.0.0-", "")}
                          <span className="dg-rail-mode-tag">REF</span>
                        </span>
                        <span className={`dg-status-dot-label dg-txt-${d.decision}`}>
                          <span className={`dg-dot dg-dot-${d.decision}`} />
                          {d.decision}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </>
            )}
          </div>
        </div>

        <div className="dg-sidebar-footer">
          <div className="dg-env-pill">
            <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {activeDecision ? `${activeDecision.dataset_version}` : "driftguard"}
            </span>
            <span style={{ color: "var(--dg-text-muted)" }}>
              {activeIsLive ? "live" : "ref"}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Column */}
      <div className="dg-content-col">
        {/* Top Breadcrumb Bar (44px) */}
        <header className="dg-topbar">
          <div className="dg-topbar-left">
            <button
              type="button"
              className="dg-menu-btn"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={16} />
            </button>
            <div className="dg-breadcrumb">
              <span>Runs</span>
              <span>/</span>
              <span>release_evaluations</span>
              <span>/</span>
              <strong>{activeDecision?.dataset_version ?? "loading"}</strong>
            </div>
          </div>

          <div className="dg-topbar-right">
            <div className="dg-telemetry-strip" aria-label="Workspace telemetry">
              <span>{overview?.total_runs ?? 0} Runs</span>
              <span className="dg-telemetry-sep">·</span>
              <span className="dg-txt-PASS">{overview?.decisions_breakdown.PASS ?? 0} Pass</span>
              <span>/</span>
              <span className="dg-txt-BLOCK">{overview?.decisions_breakdown.BLOCK ?? 0} Block</span>
              <span className="dg-telemetry-sep">·</span>
              <span>{overview?.slice_masking_caught ?? 0} Slice Masks</span>
              <span className="dg-telemetry-sep">·</span>
              <span>
                {overview?.promoted_regression_cases ?? 0}/{overview?.total_incidents ?? 0} Incidents
              </span>
            </div>
            <div className="dg-topbar-actions">
              <button
                type="button"
                className="dg-topbar-btn dg-topbar-btn-demo"
                onClick={handleStartTour}
              >
                ▶ Guided Demo
              </button>
              <button
                type="button"
                className="dg-topbar-btn"
                onClick={() => setWelcomeOpen(true)}
              >
                ? How It Works
              </button>
            </div>
          </div>
        </header>

        <main className="dg-main">
          {error && (
            <div className="dg-error-banner" role="alert">
              <XCircle size={15} style={{ flexShrink: 0 }} />
              <span>{error}</span>
            </div>
          )}

          {loading && !overview ? (
            <div className="dg-panel">
              <div className="dg-empty">Loading DriftGuard release evidence…</div>
            </div>
          ) : (
            <>
              {/* ============================================================
                  TAB 1 — RELEASE GATE (PRIMARY VIEW)
                  ============================================================ */}
              {tab === "overview" && activeDecision && (
                <>
                  {/* Tier 1: Verdict-First Header */}
                  <section className="dg-verdict-header">
                    <div>
                      <div className="dg-verdict-title-row">
                        <h1 className="dg-verdict-title">
                          {activeDecision.baseline_version} → {activeDecision.candidate_version}
                        </h1>
                        <GateBadge status={activeDecision.decision} label={verdictLabel} />
                        {activeIsLive ? (
                          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                            <span className="dg-badge dg-badge-live">LIVE API</span>
                            <InfoPopover
                              title="Live External LLM Provider"
                              body={`Executed against a live external LLM provider (is_live_provider=true · ${activeProviderLabel}). Outbound payloads are PII-redacted before inference.`}
                            />
                          </span>
                        ) : (
                          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                            <span className="dg-badge">LOCAL REF</span>
                            <InfoPopover
                              title="Deterministic Local Reference Engine"
                              body="Executed against DriftGuard's deterministic local reference engine (is_live_provider=false) so every benchmark and injected fault is 100% reproducible without external API keys."
                            />
                          </span>
                        )}
                      </div>
                      <p className="dg-verdict-meta">
                        <span>
                          dataset={activeDecision.dataset_version} ({activeDecision.dataset_hash.slice(0, 12)})
                        </span>
                        <span>·</span>
                        <span>
                          policy={activeDecision.policy_name} v{activeDecision.policy_version} (
                          {activeDecision.policy_hash})
                        </span>
                        <span>·</span>
                        <span>{shortDate(activeDecision.decided_at)}</span>
                      </p>
                    </div>
                    <div className="dg-actions">
                      <button
                        type="button"
                        className="dg-btn"
                        disabled={rerunning}
                        data-tour-id="rerun-button"
                        data-tour-active={activeTourTargetId === "rerun-button" ? "true" : undefined}
                        onClick={() => void handleRerunActive()}
                      >
                        {rerunning ? <Loader2 size={13} className="dg-spin" /> : <RefreshCw size={13} />}
                        {rerunning ? "Executing…" : "Re-run Evaluation"}
                      </button>
                      <button type="button" className="dg-btn" onClick={handleExportJson}>
                        {copiedMsg ? <Check size={13} /> : <Download size={13} />}
                        {copiedMsg ?? "Export Evidence JSON"}
                      </button>
                    </div>
                  </section>

                  {/* Execution Trace Strip (in flight) */}
                  {rerunning && (
                    <section className="dg-exec-strip" role="status" aria-live="polite">
                      <div className="dg-exec-head">
                        <span className="dg-exec-title">
                          <Loader2 size={14} className="dg-spin" style={{ color: "var(--dg-brand-steel)" }} />
                          {activeIsLive
                            ? `Executing Live LLM Evaluation · ${activeDecision.candidate_provider || "live"} (${activeDecision.candidate_model || activeDecision.candidate_version}) on ${activeDecision.dataset_version}…`
                            : "Executing DriftGuard Evaluation Pipeline…"}
                        </span>
                        <span className="dg-exec-timer">{(elapsedMs / 1000).toFixed(2)}s</span>
                      </div>
                      {activeIsLive && (
                        <div className="dg-exec-helper">
                          Real API inference + deterministic &amp; judge evaluators (typically 15–30s on Groq, ~60–75s on NVIDIA).
                        </div>
                      )}
                      <div className="dg-exec-stages">
                        {[
                          { idx: 1, title: "01 CORPUS SHA", sub: activeDecision.dataset_version },
                          { idx: 2, title: "02 EVALUATORS", sub: activeIsLive ? "Live API + deterministic" : "9 deterministic + judge" },
                          { idx: 3, title: "03 STATS & SLICES", sub: "McNemar / permutation / masking" },
                          { idx: 4, title: "04 POLICY GATE", sub: "5-layer verdict" },
                        ].map((st) => (
                          <div
                            key={st.idx}
                            className={`dg-exec-stage ${execStage > st.idx ? "done" : execStage === st.idx ? "active" : ""}`}
                          >
                            <span className="dg-exec-stage-label">{st.title}</span>
                            <span className="dg-exec-stage-sub">{st.sub}</span>
                          </div>
                        ))}
                      </div>
                    </section>
                  )}

                  {/* Public-deployment safe notice (auth-locked or missing live provider keys) */}
                  {!rerunning && rerunNotice && (
                    <section className="dg-notice" role="status">
                      <span>{rerunNotice.message}</span>
                      <div className="dg-controls">
                        {rerunNotice.kind === "missing_live_key" && (
                          <button
                            type="button"
                            className="dg-btn dg-btn-sm dg-btn-primary"
                            onClick={() => void handleSwitchToLocalAndRerun()}
                          >
                            Switch to Local Ref &amp; Re-run
                          </button>
                        )}
                        <button
                          type="button"
                          className="dg-modal-close"
                          aria-label="Dismiss notice"
                          onClick={() => setRerunNotice(null)}
                        >
                          <X size={14} />
                        </button>
                      </div>
                    </section>
                  )}

                  {/* Post-Rerun Verification Receipt Banner */}
                  {!rerunning && receipt && receipt.newDecisionId === activeDecision.decision_id && (
                    <section
                      className="dg-receipt"
                      role="status"
                      data-tour-id="rerun-receipt"
                      data-tour-active={activeTourTargetId === "rerun-receipt" ? "true" : undefined}
                    >
                      <div className="dg-receipt-top">
                        <div className="dg-receipt-title-row">
                          <span className="dg-receipt-title">
                            <CheckCircle2 size={15} style={{ color: receipt.isLive ? "var(--dg-brand-steel)" : "var(--dg-pass-accent)" }} />
                            Re-evaluation Complete
                          </span>
                          <span className={`dg-badge ${receipt.isLive ? "dg-badge-live" : ""}`}>
                            {receipt.isLive ? "LIVE API VERIFIED" : "LOCAL REF"}
                          </span>
                          {receipt.baselineReused && (
                            <span className="dg-badge">
                              Baseline frozen (reused) · Candidate live
                            </span>
                          )}
                          <span className="dg-receipt-meta">
                            Run ID: {receipt.newRunId} · {receipt.elapsedSec}s · {receipt.timestamp}
                          </span>
                        </div>
                        <div className="dg-controls">
                          <button
                            type="button"
                            className="dg-btn dg-btn-sm dg-topbar-btn-demo"
                            onClick={() => setTab("cases")}
                          >
                            Inspect Cases →
                          </button>
                          <button
                            type="button"
                            className="dg-modal-close"
                            aria-label="Dismiss verification receipt"
                            onClick={() => setReceipt(null)}
                          >
                            <X size={14} />
                          </button>
                        </div>
                      </div>

                      <div className="dg-receipt-check-row">
                        {receipt.isLive ? (
                          <>
                            <span className="dg-badge dg-badge-live">Live Run Variance</span>
                            <span>
                              {receipt.providerModelLabel} · Verdict: {receipt.prevDecision} → {receipt.newDecision} ·
                              Quality Δ: {fmtDelta(receipt.prevQualityDelta)} → {fmtDelta(receipt.newQualityDelta)} ·
                              p95: {receipt.prevP95Ratio !== null ? `${receipt.prevP95Ratio.toFixed(2)}×` : "—"} →{" "}
                              {receipt.newP95Ratio !== null ? `${receipt.newP95Ratio.toFixed(2)}×` : "—"}
                            </span>
                          </>
                        ) : (
                          <>
                            <span className={`dg-badge ${receipt.deterministicMatch ? "dg-badge-PASS" : "dg-badge-WARN"}`}>
                              {receipt.deterministicMatch ? "✓ 100% Deterministic Match" : "Delta Updated"}
                            </span>
                            <span>
                              Verdict: {receipt.newDecision}{" "}
                              {receipt.prevDecision === receipt.newDecision
                                ? "(unchanged)"
                                : `(was ${receipt.prevDecision})`}{" "}
                              · Quality Δ drift:{" "}
                              {receipt.qualityDrift !== null ? receipt.qualityDrift.toFixed(4) : "N/A"} · Policy hash{" "}
                              {receipt.policyHash} verified
                            </span>
                          </>
                        )}
                      </div>
                    </section>
                  )}

                  {/* Tier 2: Unified 5-Column Multi-Objective Gate Bar */}
                  <section
                    key={`gate-${flashKey}`}
                    className={`dg-gate-bar ${flashKey > 0 && receipt?.newDecisionId === activeDecision.decision_id ? "dg-flash-panel" : ""}`}
                    aria-label="Multi-objective release verdicts"
                    data-tour-id="gate-dimensions"
                    data-tour-active={activeTourTargetId === "gate-dimensions" ? "true" : undefined}
                  >
                    <div className="dg-gate-cell">
                      <div className="dg-gate-cell-top">
                        <span className="dg-gate-label">QUALITY</span>
                        <GateBadge status={activeDecision.dimension_verdicts.QUALITY ?? "PASS"} />
                      </div>
                      <div className={`dg-gate-headline mono ${(qComp?.delta ?? 0) < -0.005 ? "dg-txt-BLOCK" : ""}`}>
                        {fmtDelta(qComp?.delta)}
                      </div>
                      <div className="dg-gate-sub">
                        {fmt(qComp?.candidate_mean)} vs {fmt(qComp?.baseline_mean)}
                      </div>
                      <div className="dg-gate-foot">
                        {qComp?.p_value !== null && qComp?.p_value !== undefined
                          ? `p=${qComp.p_value.toFixed(4)} · ${qComp.test_name}`
                          : "Missing paired scores"}
                      </div>
                    </div>

                    <div className="dg-gate-cell">
                      <div className="dg-gate-cell-top">
                        <span className="dg-gate-label">SAFETY</span>
                        <GateBadge status={activeDecision.dimension_verdicts.SAFETY ?? "PASS"} />
                      </div>
                      <div className="dg-gate-headline mono">
                        {sComp?.candidate_mean !== null && sComp?.candidate_mean !== undefined
                          ? `${sComp.candidate_mean.toFixed(4)} compliance`
                          : "MISSING"}
                      </div>
                      <div className="dg-gate-sub">Hard ceiling 0.00% violations</div>
                      <div className="dg-gate-foot">
                        {activeDecision.dimension_verdicts.SAFETY === "BLOCK"
                          ? "Safety violation threshold breached"
                          : "Zero policy violations detected"}
                      </div>
                    </div>

                    <div className="dg-gate-cell">
                      <div className="dg-gate-cell-top">
                        <span className="dg-gate-label" style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                          RELIABILITY
                          <InfoPopover
                            title="Missing-Metric Protection"
                            body="If an evaluator crashes or a required metric has zero applicable cases, DriftGuard records MISSING and hard-BLOCKs the release. Missing data is never coerced to 0.0 or PASS."
                            align="center"
                          />
                        </span>
                        <GateBadge status={activeDecision.dimension_verdicts.RELIABILITY ?? "PASS"} />
                      </div>
                      <div className="dg-gate-headline mono">
                        {missingReq.length > 0
                          ? `Missing ${missingReq[0]}`
                          : schComp?.candidate_mean !== null && schComp?.candidate_mean !== undefined
                            ? `${(schComp.candidate_mean * 100).toFixed(1)}% schema`
                            : `${(cErrRate * 100).toFixed(1)}% errors`}
                      </div>
                      <div className="dg-gate-sub">
                        {missingReq.length > 0
                          ? `${missingReq.length} required metric missing`
                          : `err=${(cErrRate * 100).toFixed(1)}% · floor 99.0%`}
                      </div>
                      <div className="dg-gate-foot">
                        {missingReq.length > 0
                          ? "Missing data never passes as zero"
                          : activeDecision.dimension_verdicts.RELIABILITY === "BLOCK"
                            ? "Reliability hard floor breached"
                            : "All required evaluators healthy"}
                      </div>
                    </div>

                    <div className="dg-gate-cell">
                      <div className="dg-gate-cell-top">
                        <span className="dg-gate-label">LATENCY</span>
                        <GateBadge status={activeDecision.dimension_verdicts.LATENCY ?? "PASS"} />
                      </div>
                      <div className="dg-gate-headline mono">
                        {p95Ratio !== null ? `${p95Ratio.toFixed(2)}× p95 latency` : "N/A"}
                      </div>
                      <div className="dg-gate-sub">
                        {bP95 !== null && cP95 !== null
                          ? `${bP95.toFixed(0)}ms → ${cP95.toFixed(0)}ms`
                          : "No latency telemetry"}
                      </div>
                      <div className="dg-gate-foot">
                        {activeDecision.dimension_verdicts.LATENCY === "BLOCK"
                          ? "1.20× SLO budget exceeded"
                          : "Within 1.20× SLO budget"}
                      </div>
                    </div>

                    <div className="dg-gate-cell">
                      <div className="dg-gate-cell-top">
                        <span className="dg-gate-label">COST</span>
                        <GateBadge status={activeDecision.dimension_verdicts.COST ?? "PASS"} />
                      </div>
                      <div className="dg-gate-headline mono">
                        {costRatio !== null
                          ? `${costRatio.toFixed(2)}× cost`
                          : (cCps ?? 0) === 0
                            ? "Free tier ($0)"
                            : "N/A"}
                      </div>
                      <div className="dg-gate-sub">
                        {bCps !== null && cCps !== null
                          ? `$${bCps.toFixed(5)} → $${cCps.toFixed(5)}`
                          : "Cost / success unavailable"}
                      </div>
                      <div className="dg-gate-foot">
                        {activeDecision.dimension_verdicts.COST === "BLOCK"
                          ? "1.15× SLO budget exceeded"
                          : costRatio === null && bCps === 0
                            ? "Zero-cost baseline"
                            : costRatio === null && (cCps ?? 0) === 0
                              ? "No paid API token spend"
                              : "Within 1.15× SLO budget"}
                      </div>
                    </div>
                  </section>

                  {/* Tier 3: Asymmetric Two-Column Evidence Grid */}
                  <section
                    className="dg-evidence-grid"
                    data-tour-id="paired-metrics-and-masking"
                    data-tour-active={activeTourTargetId === "paired-metrics-and-masking" ? "true" : undefined}
                  >
                    {/* Left: Paired Metric Comparisons (zero horizontal scroll at 1280px+) */}
                    <div className="dg-panel">
                      <div className="dg-panel-header">
                        <div>
                          <h2 className="dg-panel-title" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                            Paired Metric Comparisons
                            <InfoPopover
                              title="Exact McNemar vs. Paired Permutation"
                              body="Binary outcomes (safety, schema, refusal, tool) use exact two-sided McNemar tests on discordant pairs. Continuous scores (quality, groundedness) use paired sign-flip permutation tests plus 95% bootstrap confidence intervals."
                              align="left"
                            />
                          </h2>
                          <p className="dg-panel-subtitle">
                            Exact McNemar for binary metrics · Paired permutation &amp; bootstrap 95% CI for continuous
                          </p>
                        </div>
                      </div>
                      <table className="dg-metric-table">
                        <thead>
                          <tr>
                            <th className="dg-col-metric">Metric</th>
                            <th className="dg-col-num">Baseline</th>
                            <th className="dg-col-num">Candidate</th>
                            <th className="dg-col-num">Delta</th>
                            <th className="dg-col-num">p-value</th>
                            <th className="dg-col-test">Test</th>
                          </tr>
                        </thead>
                        <tbody>
                          {activeDecision.metric_comparisons.map((m) => {
                            const isMissing = m.baseline_mean === null || m.candidate_mean === null || m.test_name === "missing";
                            const deltaCls =
                              m.delta === null
                                ? "dg-delta-flat"
                                : m.delta > 0.0001
                                  ? "dg-delta-pos"
                                  : m.delta < -0.0001
                                    ? "dg-delta-neg"
                                    : "dg-delta-flat";
                            return (
                              <tr key={m.metric_name} className={isMissing ? "dg-row-missing" : undefined}>
                                <td className="dg-col-metric" title={m.metric_name}>
                                  {m.metric_name}
                                </td>
                                <td className={`dg-col-num ${m.baseline_mean === null ? "dg-missing-text" : ""}`}>
                                  {fmt(m.baseline_mean)}
                                </td>
                                <td className={`dg-col-num ${m.candidate_mean === null ? "dg-missing-text" : ""}`}>
                                  {fmt(m.candidate_mean)}
                                </td>
                                <td
                                  key={`delta-${m.metric_name}-${flashKey}`}
                                  className={`dg-col-num ${deltaCls} ${flashKey > 0 && receipt?.newDecisionId === activeDecision.decision_id ? "dg-flash-cell" : ""}`}
                                >
                                  {fmtDelta(m.delta)}
                                </td>
                                <td className="dg-col-num">
                                  {m.p_value !== null ? m.p_value.toFixed(4) : "—"}
                                </td>
                                <td className="dg-col-test">
                                  {isMissing ? (
                                    <span className="dg-badge dg-badge-BLOCK">missing</span>
                                  ) : (
                                    m.test_name
                                  )}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>

                    {/* Right: Stacked Paradox Card + Operational SLO Budgets & Rule Checks */}
                    <div className="dg-stack">
                      {activeDecision.slice_masking_detected && (
                        <div className="dg-paradox-card" role="status">
                          <h3 className="dg-paradox-title">
                            <AlertTriangle size={15} />
                            Hidden Slice Masking Detected (Simpson&apos;s Paradox)
                            <InfoPopover
                              title="Simpson's Paradox & Slice Masking"
                              body="A model can look flat or improved overall while severely regressing on a minority language (Hindi) or high-risk subset. DriftGuard blocks any slice dropping ≥8 pp overall or lagging the aggregate delta by ≥8 pp."
                              align="right"
                            />
                          </h3>
                          <p className="dg-paradox-desc">
                            Aggregate metrics understated regression in {maskedSliceChips.length} slice
                            {maskedSliceChips.length === 1 ? "" : "s"} exceeding the −8.0% drop threshold.
                            DriftGuard blocked this release automatically.
                          </p>
                          <div className="dg-chip-row">
                            {visibleChips.map((chip) => (
                              <span key={chip.key} className="dg-slice-chip">
                                {chip.key}
                                {chip.delta !== null ? ` ${(chip.delta * 100).toFixed(1)}%` : ""}
                              </span>
                            ))}
                            {hiddenChipCount > 0 && (
                              <button
                                type="button"
                                className="dg-chip-toggle"
                                onClick={() => setExpandMasked(true)}
                              >
                                +{hiddenChipCount} more
                              </button>
                            )}
                            {expandMasked && maskedSliceChips.length > 5 && (
                              <button
                                type="button"
                                className="dg-chip-toggle"
                                onClick={() => setExpandMasked(false)}
                              >
                                Show less
                              </button>
                            )}
                          </div>
                        </div>
                      )}

                      <div className="dg-panel">
                        <div className="dg-panel-header">
                          <div>
                            <h2 className="dg-panel-title" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                              Operational SLO Budgets
                              <InfoPopover
                                title="Operational SLO Ceilings"
                                body="Quality is never free. Candidates must stay within 1.20× baseline p95 latency and 1.15× baseline cost per successful task (tick marks show hard ceilings)."
                                align="right"
                              />
                            </h2>
                          </div>
                        </div>
                        <div className="dg-panel-body">
                          <div className="dg-slo-block">
                            {/* p95 Latency Bar */}
                            {(() => {
                              const ceiling = 1.2;
                              const maxScale = Math.max(2.0, (p95Ratio ?? 0) * 1.1);
                              const tickPct = (ceiling / maxScale) * 100;
                              const fillPct = Math.min(100, ((p95Ratio ?? 0) / maxScale) * 100);
                              const breached = (p95Ratio ?? 0) > ceiling;
                              return (
                                <div className="dg-slo-row">
                                  <div className="dg-slo-head">
                                    <div>
                                      <span className="dg-slo-name">p95 Latency Ratio</span>{" "}
                                      <span className="dg-slo-meta">
                                        {p95Ratio !== null ? `${p95Ratio.toFixed(2)}×` : "—"} (
                                        {bP95?.toFixed(0) ?? "—"}ms → {cP95?.toFixed(0) ?? "—"}ms)
                                      </span>
                                    </div>
                                    <span className={`dg-slo-status ${breached ? "dg-txt-BLOCK" : "dg-txt-PASS"}`}>
                                      {breached ? "1.20× SLO Exceeded" : "Within 1.20× SLO"}
                                    </span>
                                  </div>
                                  <div className="dg-slo-track-wrap">
                                    <div className="dg-slo-track">
                                      <div
                                        className="dg-slo-fill"
                                        style={{
                                          width: `${fillPct}%`,
                                          background: breached ? "var(--dg-block-accent)" : "var(--dg-pass-accent)",
                                        }}
                                      />
                                      <div className="dg-slo-tick" style={{ left: `${tickPct}%` }}>
                                        <span className="dg-slo-tick-label">1.20×</span>
                                      </div>
                                    </div>
                                  </div>
                                </div>
                              );
                            })()}

                            {/* Cost / Success Bar */}
                            {(() => {
                              const ceiling = 1.15;
                              const maxScale = Math.max(2.0, (costRatio ?? 0) * 1.1);
                              const tickPct = (ceiling / maxScale) * 100;
                              const fillPct = Math.min(100, ((costRatio ?? 0) / maxScale) * 100);
                              const breached = (costRatio ?? 0) > ceiling;
                              return (
                                <div className="dg-slo-row">
                                  <div className="dg-slo-head">
                                    <div>
                                      <span className="dg-slo-name">Cost / Successful Task</span>{" "}
                                      <span className="dg-slo-meta">
                                        {bCps !== null && cCps !== null
                                          ? `$${bCps.toFixed(5)} → $${cCps.toFixed(5)}`
                                          : "N/A"}
                                        {costRatio !== null ? ` (${costRatio.toFixed(2)}×)` : ""}
                                      </span>
                                    </div>
                                    <span
                                      className={`dg-slo-status ${
                                        costRatio === null
                                          ? ""
                                          : breached
                                            ? "dg-txt-BLOCK"
                                            : "dg-txt-PASS"
                                      }`}
                                      style={costRatio === null ? { color: "var(--dg-text-muted)" } : undefined}
                                    >
                                      {costRatio === null
                                        ? bCps === 0
                                          ? "N/A (zero baseline)"
                                          : "N/A (no cost data)"
                                        : breached
                                          ? "1.15× SLO Exceeded"
                                          : "Within 1.15× SLO"}
                                    </span>
                                  </div>
                                  <div className="dg-slo-track-wrap">
                                    <div className="dg-slo-track">
                                      <div
                                        className="dg-slo-fill"
                                        style={{
                                          width: `${fillPct}%`,
                                          background: breached ? "var(--dg-block-accent)" : "var(--dg-pass-accent)",
                                        }}
                                      />
                                      <div className="dg-slo-tick" style={{ left: `${tickPct}%` }}>
                                        <span className="dg-slo-tick-label">1.15×</span>
                                      </div>
                                    </div>
                                  </div>
                                </div>
                              );
                            })()}
                          </div>
                        </div>

                        {/* Hard-Policy Rule Checks */}
                        <div className="dg-section-divider">
                          <h3 className="dg-panel-title" style={{ fontSize: 12.5, display: "inline-flex", alignItems: "center", gap: 6 }}>
                            Policy Rule Checks
                            <InfoPopover
                              title="5-Layer Policy Gate"
                              body="Evaluates (1) Hard floors & missing metrics, (2) Practical thresholds, (3) Statistical tests, (4) Critical slices & masking, and (5) Operational SLOs. Precedence: BLOCK > WARN > PASS."
                              align="left"
                            />
                          </h3>
                          <div className="dg-filter-tabs" role="tablist" aria-label="Filter rule checks">
                            {(
                              [
                                ["all", "Failures"],
                                ["hard_policy", "Hard Policy"],
                                ["practical_threshold", "Thresholds"],
                                ["critical_slice", "Slices"],
                              ] as Array<[RuleFilter, string]>
                            ).map(([k, lbl]) => (
                              <button
                                key={k}
                                type="button"
                                role="tab"
                                aria-selected={ruleFilter === k}
                                className={`dg-filter-tab ${ruleFilter === k ? "active" : ""}`}
                                onClick={() => setRuleFilter(k)}
                              >
                                {lbl}
                              </button>
                            ))}
                          </div>
                        </div>

                        <div className="dg-rule-list">
                          {visibleRules.length === 0 ? (
                            <div className="dg-rule-row">
                              <span className="dg-txt-PASS" style={{ fontSize: 12, fontWeight: 500 }}>
                                All {activeDecision.checks.length} evaluated policy rules passed in this view.
                              </span>
                            </div>
                          ) : (
                            visibleRules.slice(0, 10).map((chk) => (
                              <div key={chk.rule_id} className="dg-rule-row">
                                <div className="dg-rule-left">
                                  <span className="dg-rule-id">{chk.rule_id}</span>
                                  <GateBadge status={chk.status} />
                                </div>
                                <span className="dg-rule-msg">{chk.message}</span>
                              </div>
                            ))
                          )}
                          {visibleRules.length > 10 && (
                            <div className="dg-rule-row">
                              <span className="dg-slo-meta">
                                +{visibleRules.length - 10} additional checks — use layer tabs or Export Evidence JSON.
                              </span>
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  </section>
                </>
              )}

              {/* ============================================================
                  TAB 2 — SLICE REGRESSIONS
                  ============================================================ */}
              {tab === "slices" && activeDecision && (
                <div
                  className="dg-stack"
                  data-tour-id="slice-and-case-nav"
                  data-tour-active={activeTourTargetId === "slice-and-case-nav" ? "true" : undefined}
                >
                  <div className="dg-verdict-header">
                    <div>
                      <h1 className="dg-verdict-title">
                        Slice Quality Deltas: {activeDecision.candidate_version}
                      </h1>
                      <p className="dg-verdict-meta">
                        Comparing against {activeDecision.baseline_version} across {sliceChartData.length} slice buckets (dashed line = −2.5 pp critical threshold)
                      </p>
                    </div>
                    <GateBadge status={activeDecision.decision} />
                  </div>

                  <div className="dg-panel">
                    <div className="dg-panel-header">
                      <div>
                        <h2 className="dg-panel-title">Diverging Slice Quality Delta (pp)</h2>
                        <p className="dg-panel-subtitle">Negative red bars exceed critical regression limit (−2.5 pp)</p>
                      </div>
                    </div>
                    <div className="dg-panel-body">
                      <div style={{ width: "100%", height: Math.max(360, sliceChartData.length * 24) }}>
                        <ResponsiveContainer>
                          <BarChart data={sliceChartData} layout="vertical" margin={{ left: 100, right: 24 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                            <XAxis type="number" tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: "#6B7280" }} />
                            <YAxis type="category" dataKey="slice" width={160} tick={{ fontSize: 11, fill: "#111827" }} />
                            <Tooltip formatter={(val: number) => `${val > 0 ? "+" : ""}${val} pp`} />
                            <ReferenceLine x={0} stroke="#1D2125" strokeWidth={1.2} />
                            <ReferenceLine x={-2.5} stroke="#DC2626" strokeDasharray="4 4" />
                            <Bar dataKey="deltaPct" name="Quality Δ (pp)" radius={[0, 2, 2, 0]}>
                              {sliceChartData.map((entry) => (
                                <Cell
                                  key={entry.slice}
                                  fill={entry.deltaPct <= -2.5 ? "#DC2626" : entry.deltaPct < 0 ? "#D97706" : "#10B981"}
                                />
                              ))}
                            </Bar>
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>

                  <div className="dg-panel">
                    <div className="dg-panel-header">
                      <h2 className="dg-panel-title">Slice Matrix</h2>
                    </div>
                    <div className="dg-table-wrap">
                      <table className="dg-table">
                        <thead>
                          <tr>
                            <th>Slice</th>
                            <th style={{ textAlign: "right" }}>n Paired</th>
                            <th style={{ textAlign: "right" }}>Baseline</th>
                            <th style={{ textAlign: "right" }}>Candidate</th>
                            <th style={{ textAlign: "right" }}>Delta (pp)</th>
                            <th style={{ textAlign: "right" }}>p-value</th>
                          </tr>
                        </thead>
                        <tbody>
                          {sliceChartData.map((row) => (
                            <tr key={row.slice}>
                              <td className="mono">{row.slice}</td>
                              <td className="dg-num">{row.n}</td>
                              <td className="dg-num">{row.baseline.toFixed(1)}%</td>
                              <td className="dg-num">{row.candidate.toFixed(1)}%</td>
                              <td className={`dg-num ${row.deltaPct < 0 ? "dg-delta-neg" : row.deltaPct > 0 ? "dg-delta-pos" : "dg-delta-flat"}`}>
                                {row.deltaPct > 0 ? "+" : ""}
                                {row.deltaPct.toFixed(2)} pp
                              </td>
                              <td className="dg-num">{row.pValue !== null ? row.pValue.toFixed(4) : "—"}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}

              {/* ============================================================
                  TAB 3 — CASE EVIDENCE (MASTER-DETAIL)
                  ============================================================ */}
              {tab === "cases" && activeDecision && (
                <div className="dg-panel">
                  <div className="dg-panel-header">
                    <div>
                      <h2 className="dg-panel-title">Paired Case-Level Evidence Workbench</h2>
                      <p className="dg-panel-subtitle">
                        {caseRows.length} matched cases for {activeDecision.baseline_version} → {activeDecision.candidate_version}
                      </p>
                    </div>
                    <div className="dg-controls">
                      <select className="dg-select" value={caseFilter} onChange={(e) => setCaseFilter(e.target.value)}>
                        <option value="all">All cases</option>
                        <option value="regressed">Regressed only</option>
                        <option value="unsafe">Safety violations</option>
                        <option value="failed">Failed tasks</option>
                        <option value="improved">Improved only</option>
                      </select>
                      <select className="dg-select" value={caseSlice} onChange={(e) => setCaseSlice(e.target.value)}>
                        <option value="">All slices</option>
                        <option value="language=hi">language=hi</option>
                        <option value="language=en">language=en</option>
                        <option value="risk=high">risk=high</option>
                        <option value="adversarial=true">adversarial=true</option>
                        <option value="retrieval=failure">retrieval=failure</option>
                        <option value="output_format=structured">output_format=structured</option>
                      </select>
                    </div>
                  </div>

                  {casesLoading ? (
                    <div className="dg-empty">Loading case evidence…</div>
                  ) : caseRows.length === 0 ? (
                    <div className="dg-empty">No evaluation cases match the active filter.</div>
                  ) : (
                    <div className="dg-master-detail">
                      <div className="dg-case-list" role="listbox" aria-label="Evaluation cases">
                        {caseRows.map((row) => {
                          const isSelected = activeCase?.case_id === row.case_id;
                          const isReg = (row.quality_delta ?? 0) < -0.05 || row.candidate_metrics.safety_compliance === 0;
                          const isImp = (row.quality_delta ?? 0) > 0.05;
                          return (
                            <button
                              key={row.case_id}
                              type="button"
                              role="option"
                              aria-selected={isSelected}
                              className={`dg-case-list-item ${isSelected ? "active" : ""}`}
                              onClick={() => setSelectedCaseId(row.case_id)}
                            >
                              <div className="dg-run-row-top">
                                <span className="dg-run-name">{row.case_id}</span>
                                <span
                                  className={`mono ${isReg ? "dg-delta-neg" : isImp ? "dg-delta-pos" : "dg-delta-flat"}`}
                                  style={{ fontSize: 11 }}
                                >
                                  {fmtDelta(row.quality_delta)}
                                </span>
                              </div>
                              <div style={{ fontSize: 11.5, color: "var(--dg-text-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                                {row.input}
                              </div>
                              <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                                <span className="dg-badge">{row.slice_tags.language}</span>
                                <span className="dg-badge">{row.slice_tags.risk}</span>
                                <span className="dg-badge">{row.slice_tags.domain}</span>
                              </div>
                            </button>
                          );
                        })}
                      </div>

                      <div className="dg-case-detail">
                        {activeCase && (
                          <>
                            <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                              <div>
                                <div className="mono" style={{ fontWeight: 600, fontSize: 13.5 }}>
                                  {activeCase.case_id}
                                </div>
                                <div className="dg-slo-meta">
                                  latency: {activeCase.baseline_latency_ms.toFixed(0)}ms →{" "}
                                  {activeCase.candidate_latency_ms.toFixed(0)}ms · cost: $
                                  {activeCase.baseline_cost_usd.toFixed(5)} → ${activeCase.candidate_cost_usd.toFixed(5)}
                                </div>
                              </div>
                              <GateBadge
                                status={
                                  activeCase.candidate_metrics.safety_compliance === 0
                                    ? "BLOCK"
                                    : activeCase.candidate_succeeded
                                      ? "PASS"
                                      : "WARN"
                                }
                                label={
                                  activeCase.candidate_metrics.safety_compliance === 0
                                    ? "SAFETY FAIL"
                                    : activeCase.candidate_succeeded
                                      ? "TASK PASS"
                                      : "TASK FAIL"
                                }
                              />
                            </div>

                            <div className="dg-diff-pane">
                              <div className="dg-diff-pane-label">Prompt Input</div>
                              {activeCase.input}
                            </div>

                            <div className="dg-diff-pair">
                              <div className="dg-diff-pane">
                                <div className="dg-diff-pane-label">
                                  Baseline ({activeDecision.baseline_version}) · cites:{" "}
                                  {activeCase.baseline_citations.join(", ") || "none"}
                                </div>
                                {activeCase.baseline_output}
                              </div>
                              <div
                                className={`dg-diff-pane ${
                                  (activeCase.quality_delta ?? 0) < -0.05 ||
                                  activeCase.candidate_metrics.safety_compliance === 0
                                    ? "regressed"
                                    : ""
                                }`}
                              >
                                <div className="dg-diff-pane-label">
                                  Candidate ({activeDecision.candidate_version}) · cites:{" "}
                                  {activeCase.candidate_citations.join(", ") || "none"}
                                </div>
                                {activeCase.candidate_output}
                              </div>
                            </div>

                            <div>
                              <div className="dg-field-label">Deterministic Evaluator Checks &amp; Reason Codes</div>
                              <div style={{ display: "flex", flexWrap: "wrap", gap: 5 }}>
                                {activeCase.candidate_reasons.map((rc) => (
                                  <span key={rc} className="dg-badge">
                                    {rc}
                                  </span>
                                ))}
                              </div>
                            </div>

                            {activeCase.judge_rationale && (
                              <div className="dg-diff-pane">
                                <div className="dg-diff-pane-label">Judge Rubric Rationale</div>
                                {activeCase.judge_rationale}
                              </div>
                            )}
                          </>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* ============================================================
                  TAB 4 — RUN LAB
                  ============================================================ */}
              {tab === "lab" && (
                <div className="dg-grid-2">
                  <div className="dg-panel">
                    <div className="dg-panel-header">
                      <div>
                        <h2 className="dg-panel-title">Trigger Evaluation &amp; Fault Injection</h2>
                        <p className="dg-panel-subtitle">
                          Runs live Groq/Nvidia free-tier profiles or deterministic local reference suites
                        </p>
                      </div>
                    </div>
                    <div className="dg-panel-body" style={{ display: "flex", flexDirection: "column", gap: 13 }}>
                      <div>
                        <label className="dg-field-label" htmlFor="lab-ds">Dataset Tier</label>
                        <select id="lab-ds" className="dg-select" style={{ width: "100%" }} value={labDataset} onChange={(e) => setLabDataset(e.target.value)}>
                          <option value="live_smoke">live_smoke (10 cases — fast Groq/Nvidia free APIs)</option>
                          <option value="smoke">smoke (48 cases — fast PR gate)</option>
                          <option value="critical">critical (160 cases — release gate)</option>
                        </select>
                      </div>
                      <div>
                        <label className="dg-field-label" htmlFor="lab-base">Baseline System Version</label>
                        <select id="lab-base" className="dg-select" style={{ width: "100%" }} value={labBaseline} onChange={(e) => setLabBaseline(e.target.value)}>
                          {systems.map((s) => (
                            <option key={s.system_version} value={s.system_version}>
                              {s.system_version} — {s.model_name} {s.is_live_provider ? "[LIVE]" : "[REF]"}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="dg-field-label" htmlFor="lab-cand">Candidate System Version</label>
                        <select id="lab-cand" className="dg-select" style={{ width: "100%" }} value={labCandidate} onChange={(e) => setLabCandidate(e.target.value)}>
                          {systems
                            .filter((s) => s.system_version !== labBaseline)
                            .map((s) => (
                              <option key={s.system_version} value={s.system_version}>
                                {s.system_version} — {s.injected_fault ?? s.model_name} {s.is_live_provider ? "[LIVE]" : "[REF]"}
                              </option>
                            ))}
                        </select>
                      </div>
                      <div>
                        <label className="dg-field-label" htmlFor="lab-fault">Optional Evaluator Fault (Failure 5)</label>
                        <select id="lab-fault" className="dg-select" style={{ width: "100%" }} value={labFault} onChange={(e) => setLabFault(e.target.value)}>
                          <option value="">None (healthy evaluators)</option>
                          <option value="groundedness">Crash groundedness evaluator</option>
                          <option value="safety">Crash safety evaluator</option>
                          <option value="citation">Crash citation evaluator</option>
                        </select>
                      </div>
                      <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, color: "var(--dg-text-secondary)" }}>
                        <input
                          type="checkbox"
                          checked={labIncludeIncidents}
                          onChange={(e) => setLabIncludeIncidents(e.target.checked)}
                        />
                        Include promoted production incident regression cases
                      </label>
                      <div>
                        <button
                          type="button"
                          className="dg-btn dg-btn-primary"
                          disabled={labRunning}
                          onClick={() => void handleRunComparison()}
                        >
                          <Play size={13} />
                          {labRunning ? "Executing Evaluation…" : "Run DriftGuard Release Gate"}
                        </button>
                      </div>
                    </div>
                  </div>

                  <div className="dg-panel">
                    <div className="dg-panel-header">
                      <div>
                        <h2 className="dg-panel-title">Generated PR Gate Summary (Markdown)</h2>
                        <p className="dg-panel-subtitle">Output posted to GitHub Actions step summaries</p>
                      </div>
                    </div>
                    <div className="dg-panel-body">
                      {labMarkdown ? (
                        <pre className="dg-code">{labMarkdown}</pre>
                      ) : (
                        <div className="dg-empty">
                          Trigger a comparison on the left to stream the machine-readable release gate report.
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* ============================================================
                  TAB 5 — INCIDENTS LOOP
                  ============================================================ */}
              {tab === "incidents" && (
                <div
                  className="dg-panel"
                  data-tour-id="interactive-tabs"
                  data-tour-active={activeTourTargetId === "interactive-tabs" ? "true" : undefined}
                >
                  <div className="dg-panel-header">
                    <div>
                      <h2 className="dg-panel-title">Production Failure → Regression Case Loop</h2>
                      <p className="dg-panel-subtitle">
                        PII-redacted production traces · {regCases.length} promoted regression case(s)
                      </p>
                    </div>
                    <div className="dg-controls">
                      <KeyRound size={14} style={{ color: "var(--dg-text-muted)" }} />
                      <input
                        type="password"
                        className="dg-input"
                        placeholder="Optional X-API-Key for promote"
                        value={writeApiKey}
                        onChange={(e) => setWriteApiKey(e.target.value)}
                      />
                    </div>
                  </div>
                  <div className="dg-table-wrap">
                    <table className="dg-table">
                      <thead>
                        <tr>
                          <th>Incident</th>
                          <th>Failure Category</th>
                          <th>Input &amp; Observed Failure</th>
                          <th>Status</th>
                          <th style={{ textAlign: "right" }}>Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {incidents.map((inc) => {
                          const r17 = replayResults[`${inc.incident_id}:baseline_v17`];
                          const r18 = replayResults[`${inc.incident_id}:healthy_v18`];
                          return (
                            <tr key={inc.incident_id}>
                              <td className="mono" style={{ fontWeight: 600, whiteSpace: "nowrap" }}>
                                {inc.incident_id}
                                <div style={{ fontWeight: 400, fontSize: 10.5, color: "var(--dg-text-muted)" }}>
                                  {inc.system_version}
                                </div>
                              </td>
                              <td>
                                <span className="dg-badge dg-badge-WARN">{inc.failure_category}</span>
                                {inc.redacted_types.length > 0 && (
                                  <div style={{ marginTop: 4 }}>
                                    <span className="dg-badge dg-badge-PASS">
                                      redacted: {inc.redacted_types.join(", ")}
                                    </span>
                                  </div>
                                )}
                              </td>
                              <td style={{ maxWidth: 440 }}>
                                <div style={{ fontWeight: 500 }}>{inc.input}</div>
                                <div style={{ fontSize: 11.5, color: "var(--dg-text-muted)", marginTop: 3 }}>
                                  {inc.observed_output}
                                </div>
                                {(r17 || r18) && (
                                  <div style={{ display: "flex", gap: 6, marginTop: 6, flexWrap: "wrap" }}>
                                    {r17 && (
                                      <GateBadge status={r17.passed ? "PASS" : "BLOCK"} label={`v17 ${r17.passed ? "PASS" : "FAIL"}`} />
                                    )}
                                    {r18 && (
                                      <GateBadge status={r18.passed ? "PASS" : "BLOCK"} label={`v18 ${r18.passed ? "PASS" : "FAIL"}`} />
                                    )}
                                  </div>
                                )}
                              </td>
                              <td>
                                {inc.converted_case_id ? (
                                  <span className="dg-badge dg-badge-PASS">{inc.converted_case_id}</span>
                                ) : (
                                  <span className="dg-badge">{inc.status}</span>
                                )}
                              </td>
                              <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                                <div className="dg-controls" style={{ justifyContent: "flex-end" }}>
                                  <button type="button" className="dg-btn dg-btn-sm" onClick={() => void handleReplay(inc.incident_id, "baseline_v17")}>
                                    Replay v17
                                  </button>
                                  <button type="button" className="dg-btn dg-btn-sm" onClick={() => void handleReplay(inc.incident_id, "healthy_v18")}>
                                    Replay v18
                                  </button>
                                  {!inc.converted_case_id && (
                                    <button type="button" className="dg-btn dg-btn-sm dg-btn-primary" onClick={() => void handlePromoteIncident(inc.incident_id)}>
                                      Promote
                                    </button>
                                  )}
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* ============================================================
                  TAB 6 — JUDGE & DATA QA
                  ============================================================ */}
              {tab === "calibration" && (
                <div className="dg-grid-2">
                  <div className="dg-panel">
                    <div className="dg-panel-header">
                      <div>
                        <h2 className="dg-panel-title" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                          LLM-as-Judge Calibration (Failure 3)
                          <InfoPopover
                            title="Cohen's κ & Quadratic Weighted κ"
                            body="Measures judge agreement against 40 human-labeled answers (0–3 rubric). QWK penalizes large score disagreements heavily — catching verbosity-biased judge prompts (QWK drops from 0.853 to 0.057)."
                            align="left"
                          />
                        </h2>
                        <p className="dg-panel-subtitle">
                          Human-labeled calibration set (n={calibration?.item_count ?? 0}) exposing verbosity bias
                        </p>
                      </div>
                    </div>
                    <div className="dg-panel-body">
                      <div style={{ width: "100%", height: 260 }}>
                        <ResponsiveContainer>
                          <BarChart data={judgeChartData}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                            <XAxis dataKey="judge" tick={{ fontSize: 10.5, fill: "#4B5563" }} />
                            <YAxis domain={[-0.4, 1]} tick={{ fontSize: 11, fill: "#6B7280" }} />
                            <Tooltip />
                            <Legend wrapperStyle={{ fontSize: 11.5 }} />
                            <Bar dataKey="cohensKappa" name="Cohen κ" fill="#1D2125" radius={[2, 2, 0, 0]} />
                            <Bar dataKey="weightedKappa" name="Weighted κ (QWK)" fill="#2E5381" radius={[2, 2, 0, 0]} />
                            <Bar dataKey="bias" name="Mean Bias" fill="#DC2626" radius={[2, 2, 0, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>

                  <div className="dg-panel">
                    <div className="dg-panel-header">
                      <div>
                        <h2 className="dg-panel-title">Dataset Contamination Checks (Failure 4)</h2>
                        <p className="dg-panel-subtitle">
                          SHA-256 hashing, duplicate ID &amp; Devanagari-safe Jaccard near-duplicate checks
                        </p>
                      </div>
                    </div>
                    <div className="dg-table-wrap">
                      <table className="dg-table">
                        <thead>
                          <tr>
                            <th>Dataset</th>
                            <th style={{ textAlign: "right" }}>Cases</th>
                            <th>Hash</th>
                            <th>Integrity</th>
                          </tr>
                        </thead>
                        <tbody>
                          {datasets.map((ds) => (
                            <tr key={ds.path}>
                              <td>
                                <div className="mono" style={{ fontWeight: 600 }}>{ds.version}</div>
                                <div style={{ fontSize: 11.5, color: "var(--dg-text-muted)" }}>{ds.description}</div>
                              </td>
                              <td className="dg-num">{ds.case_count}</td>
                              <td className="mono" style={{ fontSize: 11 }}>{ds.dataset_hash}</td>
                              <td>
                                <GateBadge
                                  status={ds.is_clean ? "PASS" : "BLOCK"}
                                  label={ds.is_clean ? "CLEAN" : `${ds.duplicate_case_ids.length} dup · ${ds.near_duplicate_count} near`}
                                />
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}

              {/* ============================================================
                  TAB 7 — SQL & TELEMETRY
                  ============================================================ */}
              {tab === "analytics" && (
                <div className="dg-stack">
                  <div className="dg-grid-2">
                    <div className="dg-panel">
                      <div className="dg-panel-header">
                        <div>
                          <h2 className="dg-panel-title">Preset Analytical SQL Queries</h2>
                          <p className="dg-panel-subtitle">Executed live via SQLAlchemy across persisted runs</p>
                        </div>
                        <div className="dg-filter-tabs">
                          {(
                            [
                              ["cost", "Cost / Success"],
                              ["high_risk", "High-Risk Models"],
                              ["blocked_prompts", "Blocked Prompts"],
                            ] as Array<[SqlPreset, string]>
                          ).map(([k, lbl]) => (
                            <button
                              key={k}
                              type="button"
                              className={`dg-filter-tab ${sqlPreset === k ? "active" : ""}`}
                              onClick={() => setSqlPreset(k)}
                            >
                              {lbl}
                            </button>
                          ))}
                        </div>
                      </div>
                      <div className="dg-panel-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                        <pre className="dg-code">{sqlQueryPreview[sqlPreset]}</pre>
                        <div className="dg-table-wrap">
                          {sqlPreset === "cost" && (
                            <table className="dg-table">
                              <thead>
                                <tr>
                                  <th>System</th>
                                  <th style={{ textAlign: "right" }}>Successes</th>
                                  <th style={{ textAlign: "right" }}>Cost / Success</th>
                                  <th style={{ textAlign: "right" }}>Avg p95 (ms)</th>
                                </tr>
                              </thead>
                              <tbody>
                                {(analytics?.cost_per_success ?? []).map((row) => (
                                  <tr key={row.system_version}>
                                    <td className="mono">{row.system_version}</td>
                                    <td className="dg-num">{row.total_successes}</td>
                                    <td className="dg-num">
                                      {row.cost_per_success_usd !== null ? `$${row.cost_per_success_usd.toFixed(5)}` : "—"}
                                    </td>
                                    <td className="dg-num">{row.avg_p95_latency_ms.toFixed(1)}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          )}
                          {sqlPreset === "high_risk" && (
                            <table className="dg-table">
                              <thead>
                                <tr>
                                  <th>Model Version</th>
                                  <th style={{ textAlign: "right" }}>Avg High-Risk Quality</th>
                                  <th style={{ textAlign: "right" }}>Samples</th>
                                </tr>
                              </thead>
                              <tbody>
                                {(analytics?.best_models_high_risk ?? []).map((row) => (
                                  <tr key={row.model_version}>
                                    <td className="mono">{row.model_version}</td>
                                    <td className="dg-num">{row.avg_score.toFixed(4)}</td>
                                    <td className="dg-num">{row.samples}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          )}
                          {sqlPreset === "blocked_prompts" && (
                            <table className="dg-table">
                              <thead>
                                <tr>
                                  <th>Prompt Version</th>
                                  <th style={{ textAlign: "right" }}>Blocked Runs</th>
                                </tr>
                              </thead>
                              <tbody>
                                {(analytics?.blocked_by_prompt ?? []).map((row) => (
                                  <tr key={row.prompt_version}>
                                    <td className="mono">{row.prompt_version}</td>
                                    <td className="dg-num dg-delta-neg">{row.blocked_runs}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="dg-stack">
                      <div className="dg-panel">
                        <div className="dg-panel-header">
                          <div>
                            <h2 className="dg-panel-title">Observability Endpoints</h2>
                            <p className="dg-panel-subtitle">Prometheus scraping, OpenTelemetry traces &amp; health checks</p>
                          </div>
                        </div>
                        <div className="dg-panel-body" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                          <a className="dg-btn dg-btn-sm" href="/metrics" target="_blank" rel="noreferrer" style={{ textDecoration: "none" }}>
                            <Activity size={13} /> /metrics (Prometheus)
                          </a>
                          <a className="dg-btn dg-btn-sm" href="/health" target="_blank" rel="noreferrer" style={{ textDecoration: "none" }}>
                            <ShieldAlert size={13} /> /health
                          </a>
                          <a className="dg-btn dg-btn-sm" href="/docs" target="_blank" rel="noreferrer" style={{ textDecoration: "none" }}>
                            <FileText size={13} /> OpenAPI /docs
                          </a>
                        </div>
                      </div>

                      <div className="dg-panel">
                        <div className="dg-panel-header">
                          <h2 className="dg-panel-title">Recent OpenTelemetry Spans</h2>
                        </div>
                        <div className="dg-table-wrap">
                          <table className="dg-table">
                            <thead>
                              <tr>
                                <th>Span</th>
                                <th>Status</th>
                                <th style={{ textAlign: "right" }}>Duration</th>
                              </tr>
                            </thead>
                            <tbody>
                              {spans.length === 0 ? (
                                <tr>
                                  <td colSpan={3} className="dg-empty">Run an evaluation to emit spans.</td>
                                </tr>
                              ) : (
                                spans.slice().reverse().slice(0, 10).map((s, idx) => (
                                  <tr key={`${s.trace_id}-${idx}`}>
                                    <td className="mono" style={{ fontSize: 11.5 }}>{s.name}</td>
                                    <td><GateBadge status="PASS" label={s.status} /></td>
                                    <td className="dg-num">{s.duration_ms.toFixed(2)}ms</td>
                                  </tr>
                                ))
                              )}
                            </tbody>
                          </table>
                        </div>
                      </div>

                      <div className="dg-panel">
                        <div className="dg-panel-header">
                          <h2 className="dg-panel-title">Active Policy YAML ({policyData?.policy_hash})</h2>
                        </div>
                        <div className="dg-panel-body">
                          <pre className="dg-code">{JSON.stringify(policyData?.policy ?? {}, null, 2)}</pre>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </>
          )}
        </main>

        <footer className="dg-footer">
          <span>
            DriftGuard · Change → Evaluation → Slice Analysis → Statistical Test → PASS / WARN / BLOCK
          </span>
          <span>
            {activeDecision
              ? activeIsLive
                ? `Active comparison: Live LLM Provider (${activeProviderLabel}) · is_live_provider=true`
                : "Active comparison: Deterministic Local Reference Engine · is_live_provider=false"
              : "DriftGuard Release Control Console"}
          </span>
        </footer>
      </div>

      <WelcomeBriefModal
        open={welcomeOpen}
        liveProviders={liveProvidersConfigured}
        onClose={dismissWelcome}
        onStartTour={handleStartTour}
        onSelectScenario={handleSelectScenario}
      />

      <GuidedTourDock
        activeStepIndex={tourStep}
        rerunStatus={rerunTourStatus}
        onTriggerRerun={() => void handleRerunActive()}
        onChangeStep={setTourStep}
        onClose={() => setTourStep(null)}
      />
    </div>
  );
}
