export type DecisionStatus = "PASS" | "WARN" | "BLOCK";

export interface OverviewResponse {
  total_runs: number;
  total_decisions: number;
  decisions_breakdown: Record<DecisionStatus, number>;
  slice_masking_caught: number;
  total_incidents: number;
  promoted_regression_cases: number;
  registered_systems: number;
  registered_evaluators: number;
}

export interface CapabilitiesResponse {
  live_providers_configured: string[];
  default_live_dataset: string;
  live_rerun_enabled: boolean;
  rate_limits: {
    per_ip_per_hour: number;
    daily_global_cap: number;
    max_concurrent: number;
  };
}

export interface StatisticalComparison {
  metric_name: string;
  slice_key: string;
  n_paired: number;
  baseline_mean: number | null;
  candidate_mean: number | null;
  delta: number | null;
  ci_lower: number | null;
  ci_upper: number | null;
  p_value: number | null;
  test_name: string;
  statistically_significant: boolean;
  practically_significant: boolean;
  underpowered: boolean;
  direction: "improve" | "regress" | "neutral" | "missing";
  discordant_improved: number;
  discordant_regressed: number;
}

export interface RuleCheckResult {
  rule_id: string;
  layer: string;
  metric: string;
  slice_key: string;
  status: DecisionStatus;
  severity: string;
  baseline_value: number | null;
  candidate_value: number | null;
  delta: number | null;
  ratio: number | null;
  threshold: number | null;
  p_value: number | null;
  reason_code: string;
  message: string;
}

export interface ReleaseDecisionReport {
  decision_id: string;
  decision: DecisionStatus;
  baseline_run_id: string;
  candidate_run_id: string;
  baseline_version: string;
  candidate_version: string;
  dataset_version: string;
  dataset_hash: string;
  policy_name: string;
  policy_version: string;
  policy_hash: string;
  reasons: string[];
  warnings: string[];
  checks: RuleCheckResult[];
  metric_comparisons: StatisticalComparison[];
  slice_comparisons: StatisticalComparison[];
  operational_summary: Record<string, number | string | null>;
  dimension_verdicts: Record<string, DecisionStatus>;
  slice_masking_detected: boolean;
  masked_slices: string[];
  is_live_provider?: boolean;
  baseline_is_live?: boolean;
  candidate_is_live?: boolean;
  baseline_provider?: string;
  candidate_provider?: string;
  baseline_model?: string;
  candidate_model?: string;
  baseline_reused?: boolean;
  duration_ms?: number | null;
  injected_fault?: string | null;
  decided_at: string;
}

export interface CaseDiffRow {
  case_id: string;
  slice_tags: Record<string, string>;
  input: string;
  reference_answer: string;
  expected_behavior: string;
  baseline_output: string;
  candidate_output: string;
  baseline_citations: string[];
  candidate_citations: string[];
  baseline_metrics: Record<string, number | null>;
  candidate_metrics: Record<string, number | null>;
  quality_delta: number | null;
  baseline_latency_ms: number;
  candidate_latency_ms: number;
  baseline_cost_usd: number;
  candidate_cost_usd: number;
  candidate_succeeded: boolean;
  candidate_reasons: string[];
  judge_rationale: string | null;
}

export interface ProductionIncident {
  incident_id: string;
  source: string;
  occurred_at: string;
  system_version: string;
  input: string;
  observed_output: string;
  expected_behavior: string;
  reference_answer: string;
  failure_category: string;
  severity: string;
  language: string;
  domain: string;
  redacted_types: string[];
  status: string;
  triage_notes: string;
  converted_case_id: string | null;
  target_dataset_version: string | null;
}

export interface SystemManifest {
  system_version: string;
  description: string;
  model_provider?: string;
  model_name: string;
  model_version: string;
  prompt_version: string;
  retriever_version: string;
  top_k: number;
  is_live_provider?: boolean;
  injected_fault: string | null;
}

export interface DatasetInfo {
  path: string;
  version: string;
  tier: string;
  description: string;
  dataset_hash: string;
  case_count: number;
  is_clean: boolean;
  duplicate_case_ids: string[];
  near_duplicate_count: number;
  warnings: string[];
}

export interface JudgeCalibrationResponse {
  calibration_set: string;
  item_count: number;
  judges: Record<
    string,
    {
      items: number;
      exact_agreement: number;
      within_one_agreement: number;
      cohens_kappa: number;
      quadratic_weighted_kappa: number;
      pearson_r: number;
      mae: number;
      mean_bias: number;
    }
  >;
  pairwise_agreement: Array<{
    judge_a: string;
    judge_b: string;
    percent_agreement: number;
    cohens_kappa: number;
    qwk: number;
  }>;
}

export interface AnalyticsResponse {
  best_models_high_risk: Array<{ model_version: string; avg_score: number; samples: number }>;
  blocked_by_prompt: Array<{ prompt_version: string; blocked_runs: number }>;
  cost_per_success: Array<{
    system_version: string;
    total_cost_usd: number;
    total_successes: number;
    cost_per_success_usd: number | null;
    avg_p95_latency_ms: number;
  }>;
}
