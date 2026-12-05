// Miroir de backend/sentinelle/models.py (branche claude/sentinelle-app, docs/CONTRATS.md §7).
export type Metric = "rps" | "p95_ms" | "error_rate";
export type Action = "rollback" | "scale_up" | "do_nothing";
export type AgentName = "orchestrator" | "critic" | "judge" | "human" | "system";
export type Scenario = "payment_v23" | "cart_slow" | "spike_after_deploy";

export interface Band { q10: number; q50: number; q90: number }

// q10, q50 et q90 valent null quand aucune prévision ne couvre ce point (historique chargé au démarrage).
export interface SeriesPoint { ts: string; value: number; q10: number | null; q50: number | null; q90: number | null; out: boolean }
export interface ForecastPoint { ts: string; q10: number; q50: number; q90: number }

export interface Incident {
  incident_id: string;
  service: string;
  metric: Metric;
  ts: string;
  value: number;
  band: Band;
  score: number;
  detected_at: string;
}

export interface PlanStep {
  step: number;
  title: string;
  actor: AgentName;
  status: "pending" | "running" | "done" | "skipped";
}

export interface Decision {
  action: Action;
  target: Record<string, string>;
  condition?: string | null;
  cause: { service: string; dimension: string; value?: string | null; change?: string | null; summary: string };
  range: { service: string; metric: Metric; horizon_minutes: number; if_nothing: Band; unit: string };
  impact?: { label: string; if_nothing: Band; saved_if_action?: Band | null } | null;
  evidence: { sql?: string | null; finding: string }[];
  notify: string[];
  headline: string;
  confidence: number;
}

export interface AgentMessage {
  investigation_id: string;
  agent: AgentName;
  step: number;
  kind: "plan" | "thought" | "tool_call" | "tool_result" | "proposal" | "critique" | "verdict" | "decision" | "approval" | "action";
  text: string;
  sql?: string | null;
  rows?: Record<string, unknown>[] | null;
  model?: string | null;
  latency_ms?: number | null;
  cost_usd?: number | null;
  ts: string;
}

export interface SentinelleEvent { type: string; ts: string; data: Record<string, any> }

export interface Health { db: string; llm: string; forecaster: string; tracing: string; sim_now?: string; public_url?: string | null; agent_db?: string }

export const METRIC_LABEL: Record<Metric, string> = { rps: "débit", p95_ms: "latence p95", error_rate: "erreurs" };
export const METRIC_UNIT: Record<Metric, string> = { rps: "req/s", p95_ms: "ms", error_rate: "%" };
export const ACTION_LABEL: Record<Action, string> = {
  rollback: "Retour arrière",
  scale_up: "Ajouter de la capacité",
  do_nothing: "Ne rien faire",
};
export const AGENT: Record<AgentName, { name: string; initial: string; chip: string }> = {
  orchestrator: { name: "Orchestrateur", initial: "O", chip: "chip-orch" },
  critic: { name: "Critique", initial: "C", chip: "chip-critic" },
  judge: { name: "Juge", initial: "J", chip: "chip-judge" },
  human: { name: "Humain", initial: "H", chip: "chip-human" },
  system: { name: "Sentinelle", initial: "S", chip: "chip-system" },
};
export const SCENARIOS: { id: Scenario; label: string }[] = [
  { id: "payment_v23", label: "Paiement cassé après v2.3" },
  { id: "cart_slow", label: "Le panier ralentit" },
  { id: "spike_after_deploy", label: "Pic de trafic après déploiement" },
];

/** error_rate est une fraction : l'interface l'affiche en pourcentage. */
export function fmtValue(metric: Metric, v: number): string {
  if (metric === "error_rate") return `${(v * 100).toFixed(v < 0.1 ? 1 : 0)} %`;
  if (metric === "p95_ms") return `${Math.round(v)} ms`;
  return `${v >= 100 ? Math.round(v) : v.toFixed(1)} req/s`;
}

// Le back envoie le temps simulé sans fuseau ("2026-12-03T16:10:00"). C'est de l'UTC : sans ce "Z",
// le navigateur le lirait en heure locale et l'horloge afficherait une heure d'écart.
export const parseTs = (ts: string) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(ts) ? ts : `${ts}Z`);
