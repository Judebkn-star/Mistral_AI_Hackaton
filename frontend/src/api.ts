export type Metric = "rps" | "p95_ms" | "error_rate";
export type Action = "rollback" | "scale_up" | "do_nothing";
export type AgentName = "orchestrator" | "critic" | "judge" | "human" | "system";
export type Scenario = "payment_v23" | "cart_slow" | "spike_after_deploy";

export interface Band { q10: number; q50: number; q90: number }
export interface ForecastPoint { ts: string; q10: number; q50: number; q90: number }
export interface ForecastResult {
  service: string; metric: Metric; made_at: string; model: string; model_size: string; points: ForecastPoint[];
}
export interface Incident {
  incident_id: string; service: string; metric: Metric; ts: string; value: number; band: Band;
  score: number; detected_at: string;
}
export interface PlanStep { step: number; title: string; actor: AgentName; status: "pending" | "running" | "done" | "skipped" }
export interface Evidence { sql?: string | null; finding: string }
export interface Cause {
  service: string; dimension: string; value?: string | null; change?: string | null; summary: string;
}
export interface ForecastRange { service: string; metric: Metric; horizon_minutes: number; if_nothing: Band; unit: string }
export interface Impact { label: string; if_nothing: Band; saved_if_action?: Band | null }
export interface Decision {
  action: Action; target: Record<string, string>; condition?: string | null; cause: Cause;
  range: ForecastRange; impact?: Impact | null; evidence: Evidence[]; notify: string[];
  headline: string; confidence: number;
}
export interface AgentMessage {
  investigation_id: string; agent: AgentName; step: number;
  kind: "plan" | "thought" | "tool_call" | "tool_result" | "proposal" | "critique" | "verdict" | "decision" | "approval" | "action";
  text: string; sql?: string | null; rows?: Record<string, unknown>[] | null; forecast?: ForecastResult | null;
  model?: string | null; latency_ms?: number | null; cost_usd?: number | null;
  input_tokens?: number | null; output_tokens?: number | null; ts: string;
}
export type InvStatus = "running" | "awaiting_approval" | "approved" | "rejected" | "resolved" | "failed";
export interface InvestigationSummary {
  investigation_id: string; incident: Incident; status: InvStatus;
  outcome?: "agreed" | "compromise" | "judge" | null; decision?: Decision | null; plan: PlanStep[];
  messages?: AgentMessage[]; started_at: string; finished_at?: string | null; latency_ms?: number | null;
  cost_usd?: number | null; llm_mode: "mistral" | "rules"; trace_url?: string | null; cause_correct?: boolean | null;
}
export interface Health {
  db: string; llm: string; forecaster: string; tracing: string; sim_now: string; public_url?: string | null;
}
export interface ServiceInfo { service: string; status: "ok" | "incident"; metrics: Record<Metric, number> }
export interface SeriesPoint { ts: string; value: number; q10?: number; q50?: number; q90?: number; out?: boolean }
export interface SeriesResp {
  service: string; metric: Metric; unit: string; model: string; points: SeriesPoint[]; forecast: ForecastPoint[];
}
export interface ResultNumber { key: string; label: string; value: string | number; detail?: string }
export interface Results {
  backtest: any; eval: any; numbers: ResultNumber[];
}

async function j<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init);
  if (!r.ok) throw new Error(`${url} -> ${r.status}`);
  return r.json();
}
const post = (url: string, body?: unknown) =>
  j<any>(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body ?? {}) });

export const api = {
  health: () => j<Health>("/api/health"),
  services: () => j<ServiceInfo[]>("/api/services"),
  series: (service: string, metric: Metric, hours = 6) =>
    j<SeriesResp>(`/api/series?service=${encodeURIComponent(service)}&metric=${metric}&hours=${hours}`),
  inject: (scenario: Scenario) => post("/api/demo/inject", { scenario }),
  reset: () => post("/api/demo/reset"),
  investigations: () => j<InvestigationSummary[]>("/api/investigations"),
  investigation: (id: string) => j<InvestigationSummary>(`/api/investigations/${id}`),
  approve: (id: string, answer: "yes" | "no") => post(`/api/investigations/${id}/approve`, { answer }),
  results: () => j<Results>("/api/results"),
};

export const METRIC_LABEL: Record<Metric, string> = { rps: "débit", p95_ms: "latence p95", error_rate: "taux d'erreurs" };
export const METRIC_SHORT: Record<Metric, string> = { rps: "Débit", p95_ms: "p95", error_rate: "Erreurs" };

export function fmtMetric(metric: Metric, v: number | undefined | null): string {
  if (v == null || Number.isNaN(v)) return "—";
  if (metric === "error_rate") return `${(v * 100).toFixed(v < 0.1 ? 1 : 0)} %`;
  if (metric === "p95_ms") return `${Math.round(v)} ms`;
  return `${v >= 100 ? Math.round(v) : v.toFixed(1)} req/s`;
}
export function fmtRange(metric: Metric, b: Band, unit?: string): { q50: string; lo: string; hi: string } {
  if (metric === "error_rate") return { q50: fmtMetric(metric, b.q50), lo: fmtMetric(metric, b.q10), hi: fmtMetric(metric, b.q90) };
  const n = (v: number) => (v >= 100 ? String(Math.round(v)) : v.toFixed(1));
  const u = unit ? ` ${unit}` : "";
  return { q50: `${n(b.q50)}${u}`, lo: n(b.q10), hi: n(b.q90) };
}
