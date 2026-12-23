import type {
  AnalyticsResponse,
  CapabilitiesResponse,
  CaseDiffRow,
  DatasetInfo,
  JudgeCalibrationResponse,
  OverviewResponse,
  ProductionIncident,
  ReleaseDecisionReport,
  SystemManifest,
} from "./types";

const API_BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  body: string;

  constructor(status: number, statusText: string, body: string) {
    super(`${status} ${statusText}: ${body}`);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

async function fetchJson<T>(url: string, init?: RequestInit, timeoutMs = 30_000): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, {
      ...init,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
    });
    if (!res.ok) {
      const body = await res.text();
      throw new ApiError(res.status, res.statusText, body);
    }
    return (await res.json()) as T;
  } finally {
    window.clearTimeout(timer);
  }
}

export const api = {
  capabilities: () => fetchJson<CapabilitiesResponse>(`${API_BASE}/capabilities`),
  overview: () => fetchJson<OverviewResponse>(`${API_BASE}/overview`),
  systems: () => fetchJson<{ systems: SystemManifest[] }>(`${API_BASE}/systems`),
  decisions: () => fetchJson<{ decisions: ReleaseDecisionReport[] }>(`${API_BASE}/decisions`),
  decisionCases: (decisionId: string, statusFilter = "all", sliceKey = "") => {
    const params = new URLSearchParams({ limit: "120" });
    if (statusFilter && statusFilter !== "all") params.set("status_filter", statusFilter);
    if (sliceKey) params.set("slice_key", sliceKey);
    return fetchJson<{ decision_id: string; total_matched: number; cases: CaseDiffRow[] }>(
      `${API_BASE}/decisions/${decisionId}/cases?${params.toString()}`
    );
  },
  compare: (payload: {
    dataset: string;
    baseline_version: string;
    candidate_version: string;
    inject_evaluator_fault?: string;
    include_promoted_incidents?: boolean;
  }) =>
    fetchJson<{ decision: ReleaseDecisionReport; markdown: string }>(
      `${API_BASE}/compare`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      120_000
    ),
  datasets: () => fetchJson<{ datasets: DatasetInfo[] }>(`${API_BASE}/datasets`),
  judgeCalibration: () => fetchJson<JudgeCalibrationResponse>(`${API_BASE}/judge-calibration`),
  incidents: () =>
    fetchJson<{ incidents: ProductionIncident[]; regression_cases: Array<{ case_id: string; incident_id: string; dataset_version: string }> }>(
      `${API_BASE}/incidents`
    ),
  replayIncident: (incidentId: string, systemVersion: string) =>
    fetchJson<{
      incident_id: string;
      system_version: string;
      observed_output: string;
      passed: boolean;
      cited_doc_ids: string[];
      checks: Record<string, { score: number; passed: boolean; reason_codes: string[] }>;
    }>(`${API_BASE}/incidents/${incidentId}/replay`, {
      method: "POST",
      body: JSON.stringify({ system_version: systemVersion }),
    }),
  promoteIncident: (incidentId: string, apiKey = "", targetDatasetVersion = "v1.1.0-rc") =>
    fetchJson<{
      incident: ProductionIncident;
      regression_case: { case_id: string };
    }>(`${API_BASE}/incidents/${incidentId}/promote`, {
      method: "POST",
      headers: apiKey ? { "X-API-Key": apiKey } : undefined,
      body: JSON.stringify({ target_dataset_version: targetDatasetVersion }),
    }),
  analytics: () => fetchJson<AnalyticsResponse>(`${API_BASE}/analytics`),
  policy: () => fetchJson<{ policy: Record<string, unknown>; policy_hash: string }>(`${API_BASE}/policy`),
  spans: () =>
    fetchJson<{
      spans: Array<{ name: string; trace_id: string; status: string; duration_ms: number; attributes: Record<string, unknown> }>;
    }>(`${API_BASE}/telemetry/spans?limit=25`),
};
