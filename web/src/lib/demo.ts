// Moteur de démo hors ligne : il émet les mêmes événements que GET /api/stream (docs/CONTRATS.md §7),
// pour que le front tourne sans le back. L'interface affiche toujours « Démo hors ligne » dans ce mode.
// Les agents réels n'ont aucune réponse écrite dans le code : ce script ne sert qu'à la maquette.
import type { Band, Decision, Incident, Metric, PlanStep, Scenario, SentinelleEvent, SeriesPoint } from "./types";

type Listener = (ev: SentinelleEvent) => void;

export const SERVICES = ["frontend", "checkout", "payment", "cart"] as const;
export const METRICS: Metric[] = ["rps", "p95_ms", "error_rate"];
const TICK_MS = 1200; // 1 tick = 5 minutes simulées
const STEP_MIN = 5;
const KEEP = 72; // 6 heures

const BASE: Record<string, Record<Metric, number>> = {
  frontend: { rps: 420, p95_ms: 210, error_rate: 0.004 },
  checkout: { rps: 160, p95_ms: 340, error_rate: 0.006 },
  payment: { rps: 95, p95_ms: 280, error_rate: 0.005 },
  cart: { rps: 210, p95_ms: 160, error_rate: 0.003 },
};

const PLAN: Omit<PlanStep, "status">[] = [
  { step: 1, title: "Trouver la mesure hors fourchette", actor: "orchestrator" },
  { step: 2, title: "Trouver le service touché", actor: "orchestrator" },
  { step: 3, title: "Découper par version, région, endpoint et machine", actor: "orchestrator" },
  { step: 4, title: "Chercher un changement juste avant", actor: "orchestrator" },
  { step: 5, title: "Proposer une action du menu, avec la fourchette de Timestral", actor: "orchestrator" },
  { step: 6, title: "Contre-vérifier avec les chiffres (2 tours au plus)", actor: "critic" },
  { step: 7, title: "Trancher le désaccord (seulement s'il reste)", actor: "judge" },
  { step: 8, title: "Valider sur le téléphone", actor: "human" },
];

// Bruit pseudo-aléatoire déterministe : même courbe à chaque chargement.
function noise(seed: number): number {
  const x = Math.sin(seed * 12.9898) * 43758.5453;
  return x - Math.floor(x) - 0.5;
}
const hash = (s: string) => [...s].reduce((h, c) => (h * 31 + c.charCodeAt(0)) | 0, 7);

function expected(service: string, metric: Metric, t: number): number {
  const h = (t / 3_600_000) % 24;
  const daily = Math.sin(((h - 9) / 24) * 2 * Math.PI);
  const b = BASE[service][metric];
  if (metric === "rps") return b * (1 + 0.32 * daily);
  if (metric === "p95_ms") return b * (1 + 0.08 * daily);
  return b * (1 + 0.15 * daily);
}

function band(metric: Metric, q50: number): Band {
  if (metric === "error_rate") return { q10: q50 * 0.4, q50, q90: q50 * 2.4 };
  const w = metric === "rps" ? 0.14 : 0.2;
  return { q10: q50 * (1 - w), q50, q90: q50 * (1 + w) };
}

interface Active { scenario: Scenario; t0: number; fixed: boolean }

const EFFECT: Record<Scenario, (s: string, m: Metric, v: number, sinceMin: number, fixed: boolean) => number> = {
  payment_v23: (s, m, v, _d, fixed) =>
    fixed ? v : m === "error_rate" && s === "payment" ? 0.23 + v : m === "error_rate" && s === "checkout" ? 0.19 + v : v,
  cart_slow: (s, m, v, _d, fixed) =>
    fixed ? v : m === "p95_ms" && s === "cart" ? v * 4 : m === "p95_ms" && s === "checkout" ? v * 1.5 : v,
  spike_after_deploy: (s, m, v, d, fixed) => {
    if (d < 5) return v;
    const hit = s === "frontend" || s === "checkout";
    if (!hit) return v;
    if (m === "rps") return v * 3; // le trafic reste ×3 même après l'ajout de capacité
    if (fixed) return v;
    if (m === "p95_ms") return s === "frontend" ? v * 2.6 : v * 1.4;
    return v * 2;
  },
};

const PRIMARY: Record<Scenario, { service: string; metric: Metric }> = {
  payment_v23: { service: "payment", metric: "error_rate" },
  cart_slow: { service: "cart", metric: "p95_ms" },
  spike_after_deploy: { service: "frontend", metric: "p95_ms" },
};

const hhmm = (t: number) => new Date(t).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", timeZone: "UTC" });

export class DemoEngine {
  private listeners = new Set<Listener>();
  private timer: ReturnType<typeof setInterval> | null = null;
  private timeouts: ReturnType<typeof setTimeout>[] = [];
  private sim = Date.UTC(2026, 11, 5, 8, 0);
  private active: Active | null = null;
  private outStreak = 0;
  private investigation: { id: string; scenario: Scenario; awaiting: boolean; inBand: number } | null = null;
  private counter = 0;

  subscribe(fn: Listener): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private emit(type: string, data: Record<string, any>) {
    const ev = { type, ts: new Date().toISOString(), data };
    this.listeners.forEach((l) => l(ev));
  }

  /** Les 6 dernières heures de chaque série, pour remplir les courbes au démarrage. */
  history(): Record<string, SeriesPoint[]> {
    const out: Record<string, SeriesPoint[]> = {};
    for (const s of SERVICES)
      for (const m of METRICS) {
        const pts: SeriesPoint[] = [];
        for (let i = KEEP - 1; i >= 0; i--) pts.push(this.point(s, m, this.sim - i * STEP_MIN * 60_000));
        out[`${s}:${m}`] = pts;
      }
    return out;
  }

  private point(service: string, metric: Metric, t: number): SeriesPoint & Band {
    const q50 = expected(service, metric, t);
    const b = band(metric, q50);
    const amp = metric === "error_rate" ? 0.35 : 0.09;
    let value = q50 * (1 + amp * noise(t / 300_000 + hash(service + metric)));
    if (this.active && t >= this.active.t0) {
      value = EFFECT[this.active.scenario](service, metric, value, (t - this.active.t0) / 60_000, this.active.fixed);
    }
    return { ts: new Date(t).toISOString(), value, ...b, out: value > b.q90 || value < b.q10 };
  }

  start() {
    if (this.timer) return;
    this.timer = setInterval(() => this.tick(), TICK_MS);
  }

  stop() {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
    this.timeouts.forEach(clearTimeout);
    this.timeouts = [];
  }

  private tick() {
    this.sim += STEP_MIN * 60_000;
    const points = SERVICES.flatMap((s) => METRICS.map((m) => ({ service: s, metric: m, ...this.point(s, m, this.sim) })));
    this.emit("tick", { sim_now: new Date(this.sim).toISOString(), points });

    if (!this.active) return;
    const p = PRIMARY[this.active.scenario];
    const cur = points.find((x) => x.service === p.service && x.metric === p.metric)!;

    if (!this.investigation) {
      this.outStreak = cur.out ? this.outStreak + 1 : 0;
      if (this.outStreak >= 2) this.openIncident(cur);
    } else if (this.active.fixed) {
      this.investigation.inBand = cur.out ? 0 : this.investigation.inBand + 1;
      if (this.investigation.inBand >= 2) {
        this.emit("resolved", { investigation_id: this.investigation.id, service: p.service, metric: p.metric });
        this.investigation = null;
        this.active = null;
        this.outStreak = 0;
      }
    }
  }

  inject(scenario: Scenario) {
    this.reset(false);
    this.active = { scenario, t0: this.sim + STEP_MIN * 60_000, fixed: false };
    this.emit("injection", { injection_id: `inj-${++this.counter}`, scenario, sim_time: new Date(this.active.t0).toISOString() });
  }

  reset(announce = true) {
    this.timeouts.forEach(clearTimeout);
    this.timeouts = [];
    this.active = null;
    this.investigation = null;
    this.outStreak = 0;
    if (announce) this.emit("reset", {});
  }

  approve(id: string, answer: "yes" | "no") {
    if (!this.investigation || this.investigation.id !== id || !this.investigation.awaiting || !this.active) return;
    this.investigation.awaiting = false;
    this.emit("approved", { investigation_id: id, answer });
    if (answer === "no") return;
    const sc = this.active.scenario;
    const msgs: Record<Scenario, { action: string; messages: { to: string; text: string }[] }> = {
      payment_v23: {
        action: "rollback",
        messages: [
          { to: "équipe paiement", text: "Retour arrière de payment v2.3 vers v2.2 lancé, dans le bac à sable." },
          { to: "support client", text: "Incident paiement en cours de résolution. Prévenez les clients qui appellent." },
        ],
      },
      cart_slow: {
        action: "rollback",
        messages: [
          { to: "équipe panier", text: "Config cart remise à 50 connexions Redis, dans le bac à sable. Vérifiez checkout dans 10 min." },
        ],
      },
      spike_after_deploy: {
        action: "scale_up",
        messages: [
          { to: "équipe plateforme", text: "Capacité de frontend et checkout portée à ×3, dans le bac à sable." },
          { to: "équipe frontend", text: "v5.1 reste en place : la version n'explique pas la latence." },
        ],
      },
    };
    this.later(900, () => {
      this.emit("action_executed", { investigation_id: id, action: msgs[sc].action, sandbox: true, messages: msgs[sc].messages });
      if (this.active) this.active.fixed = true;
    });
  }

  private later(ms: number, fn: () => void) {
    this.timeouts.push(setTimeout(fn, ms));
  }

  private openIncident(cur: SeriesPoint & Band & { service: string; metric: Metric }) {
    const sc = this.active!.scenario;
    const id = `inv-${sc}-${++this.counter}`;
    this.investigation = { id, scenario: sc, awaiting: false, inBand: 0 };
    const incident: Incident = {
      incident_id: `inc-${this.counter}`,
      service: cur.service,
      metric: cur.metric,
      ts: cur.ts,
      value: cur.value,
      band: { q10: cur.q10, q50: cur.q50, q90: cur.q90 },
      score: Math.min(0.99, (cur.value - cur.q90) / (cur.q90 - cur.q50 || 1) / 10 + 0.6),
      detected_at: new Date(this.sim).toISOString(),
    };
    this.emit("incident", incident);
    const plan = PLAN.map((p) => ({ ...p, status: "pending" as const }));
    this.emit("investigation_started", { investigation_id: id, incident, plan, llm_mode: "rules" });
    this.play(id, script(sc, id, this.active!.t0, incident));
  }

  private play(id: string, steps: Step[]) {
    let at = 500;
    for (const st of steps) {
      at += st.wait;
      this.later(at, () => {
        if (!this.investigation || this.investigation.id !== id) return;
        if (st.type === "approval_requested") this.investigation.awaiting = true;
        this.emit(st.type, { investigation_id: id, ...st.data });
      });
    }
  }
}

interface Step { wait: number; type: string; data: Record<string, any> }

function script(sc: Scenario, id: string, t0: number, inc: Incident): Step[] {
  const ts = () => new Date().toISOString();
  const run = (step: number): Step => ({ wait: 350, type: "plan_step", data: { step, status: "running" } });
  const done = (step: number, status = "done"): Step => ({ wait: 150, type: "plan_step", data: { step, status } });
  const msg = (wait: number, agent: string, step: number, kind: string, text: string, extra: Record<string, any> = {}): Step => ({
    wait,
    type: "agent_message",
    data: { agent, step, kind, text, ts: ts(), ...extra },
  });
  const large = { model: "mistral-large-4-0 (démo)", latency_ms: 2400, cost_usd: 0.0041 };
  const small = { model: "mistral-small-latest (démo)", latency_ms: 900, cost_usd: 0.0006 };
  const v = (x: number) => (inc.metric === "error_rate" ? `${(x * 100).toFixed(1)} %` : `${Math.round(x)} ms`);
  const deployAt = hhmm(t0);

  if (sc === "payment_v23") {
    const decision: Decision = {
      action: "rollback",
      target: { service: "payment", to_version: "v2.2" },
      cause: { service: "payment", dimension: "version", value: "v2.3", change: `Déploiement payment v2.3 à ${deployAt}`, summary: "Les erreurs viennent des hôtes en v2.3, sur /charge." },
      range: { service: "payment", metric: "error_rate", horizon_minutes: 60, if_nothing: { q10: 0.21, q50: 0.235, q90: 0.26 }, unit: "%" },
      impact: { label: "paiements en échec par heure", if_nothing: { q10: 1900, q50: 2250, q90: 2600 }, saved_if_action: { q10: 1800, q50: 2150, q90: 2500 } },
      evidence: [
        { finding: "35 % d'erreurs sur v2.3, contre 0,4 % sur v2.2", sql: "SELECT version, sum(errors)/sum(requests) FROM requests_5m ..." },
        { finding: `Déploiement de v2.3 à ${deployAt}, 10 minutes avant la panne` },
      ],
      notify: ["équipe paiement", "support client"],
      headline: "Retour arrière de payment v2.3 vers v2.2",
      confidence: 0.86,
    };
    return [
      run(1),
      msg(500, "orchestrator", 1, "thought", `Les erreurs de payment sont à ${v(inc.value)}, la fourchette de Timestral s'arrête à ${v(inc.band.q90)}. Je cherche d'où ça vient.`, large),
      done(1), run(2),
      msg(700, "orchestrator", 2, "tool_call", "Je compare les services sur la dernière demi-heure.", { sql: "SELECT service, sum(errors)/sum(requests) AS taux\nFROM requests_5m\nWHERE ts >= now() - INTERVAL 30 MINUTE\nGROUP BY service ORDER BY taux DESC" }),
      msg(600, "orchestrator", 2, "tool_result", "payment 23 %, checkout 19 % (en aval), les autres sous 1 %."),
      done(2), run(3),
      msg(700, "orchestrator", 3, "tool_call", "slice_breakdown(payment, error_rate, version)", { sql: "SELECT version, sum(errors)/sum(requests) AS taux\nFROM requests_5m\nWHERE service = 'payment' AND ts >= now() - INTERVAL 30 MINUTE\nGROUP BY version" }),
      msg(600, "orchestrator", 3, "tool_result", "v2.3 : 35 % d'erreurs sur /charge. v2.2 : 0,4 %. 2 hôtes sur 3 en v2.3."),
      done(3), run(4),
      msg(700, "orchestrator", 4, "tool_call", "recent_changes(payment, 90 min)", { sql: "SELECT ts, kind, version, detail FROM events\nWHERE service = 'payment' AND ts >= now() - INTERVAL 90 MINUTE\nORDER BY ts DESC" }),
      msg(600, "orchestrator", 4, "tool_result", `Déploiement payment v2.3 à ${deployAt}, 10 minutes avant la panne.`),
      done(4), run(5),
      msg(700, "orchestrator", 5, "tool_call", "forecast_if_nothing(payment, error_rate, 60 min)"),
      msg(600, "orchestrator", 5, "tool_result", "Sans action, dans 60 min : 21 % à 26 % d'erreurs. Soit 1 900 à 2 600 paiements en échec par heure."),
      msg(900, "orchestrator", 5, "proposal", "Je propose un retour arrière de payment vers v2.2. Seuls les hôtes en v2.3 échouent, et le déploiement précède la panne de 10 minutes.", large),
      done(5), run(6),
      msg(1100, "critic", 6, "critique", "D'accord. 35 % d'erreurs sur v2.3 contre 0,4 % sur v2.2, sur le même endpoint. Aucun autre changement dans les 90 dernières minutes.", small),
      { wait: 300, type: "debate", data: { round: 1, verdict: "agree", reason: "Les chiffres concordent." } },
      done(6), done(7, "skipped"), run(8),
      { wait: 500, type: "decision", data: { outcome: "agreed", decision } },
      { wait: 300, type: "approval_requested", data: { mobile_path: `/m/${id}` } },
    ];
  }

  if (sc === "cart_slow") {
    const decision: Decision = {
      action: "rollback",
      target: { service: "cart", config: "pool Redis 5 → 50" },
      condition: "Vérifier la latence de checkout 10 minutes après le retour arrière.",
      cause: { service: "cart", dimension: "config", change: `Config cart : pool Redis 50 → 5 à ${deployAt}`, summary: "Le pool Redis réduit fait attendre chaque requête du panier." },
      range: { service: "cart", metric: "p95_ms", horizon_minutes: 60, if_nothing: { q10: 1300, q50: 1480, q90: 1700 }, unit: "ms" },
      impact: { label: "paniers abandonnés par heure", if_nothing: { q10: 120, q50: 185, q90: 260 } },
      evidence: [
        { finding: "Les 3 hôtes de cart ralentissent autant : ce n'est pas une machine" },
        { finding: `Changement de config du pool Redis à ${deployAt}` },
      ],
      notify: ["équipe panier", "équipe checkout"],
      headline: "Remettre le pool Redis de cart à 50, puis vérifier checkout",
      confidence: 0.72,
    };
    return [
      run(1),
      msg(500, "orchestrator", 1, "thought", `La latence p95 de cart est à ${v(inc.value)}, la fourchette monte à ${v(inc.band.q90)}.`, large),
      done(1), run(2),
      msg(600, "orchestrator", 2, "tool_result", "cart ×4, checkout ×1,5. Les autres services sont dans leur fourchette."),
      done(2), run(3),
      msg(700, "orchestrator", 3, "tool_call", "slice_breakdown(cart, p95_ms, host)", { sql: "SELECT host, avgWeighted(p95_ms, requests) AS p95\nFROM requests_5m\nWHERE service = 'cart' AND ts >= now() - INTERVAL 30 MINUTE\nGROUP BY host" }),
      msg(600, "orchestrator", 3, "tool_result", "cart-1 1 420 ms, cart-2 1 460 ms, cart-3 1 440 ms : les 3 hôtes ralentissent pareil."),
      done(3), run(4),
      msg(700, "orchestrator", 4, "tool_call", "recent_changes(cart, 90 min)", { sql: "SELECT ts, kind, detail FROM events\nWHERE service = 'cart' AND ts >= now() - INTERVAL 90 MINUTE" }),
      msg(600, "orchestrator", 4, "tool_result", `Config cart : pool Redis 50 → 5, à ${deployAt}.`),
      done(4), run(5),
      msg(700, "orchestrator", 5, "tool_result", "Sans action, dans 60 min : 1 300 à 1 700 ms. 120 à 260 paniers abandonnés par heure."),
      msg(900, "orchestrator", 5, "proposal", "Je propose de remettre le pool Redis à 50 connexions. Le ralentissement touche tous les hôtes et commence avec le changement de config.", large),
      done(5), run(6),
      msg(1100, "critic", 6, "critique", "Retour arrière d'accord, mais checkout ralentit aussi (×1,5). Je demande une condition : vérifier checkout 10 minutes après.", small),
      { wait: 300, type: "debate", data: { round: 1, verdict: "compromise", reason: "Action acceptée sous condition." } },
      done(6), done(7, "skipped"), run(8),
      { wait: 500, type: "decision", data: { outcome: "compromise", decision } },
      { wait: 300, type: "approval_requested", data: { mobile_path: `/m/${id}` } },
    ];
  }

  const decision: Decision = {
    action: "scale_up",
    target: { service: "frontend", factor: "×3" },
    cause: { service: "frontend", dimension: "traffic", summary: "Le trafic a triplé. La latence suit la charge sur les deux versions." },
    range: { service: "frontend", metric: "p95_ms", horizon_minutes: 60, if_nothing: { q10: 560, q50: 640, q90: 720 }, unit: "ms" },
    impact: { label: "requêtes lentes (> 500 ms) par heure", if_nothing: { q10: 41000, q50: 52000, q90: 63000 } },
    evidence: [
      { finding: "v5.1 et v5.0 ont la même latence (610 contre 598 ms)" },
      { finding: "Trafic ×3 sur frontend et checkout, sans événement associé" },
    ],
    notify: ["équipe plateforme", "équipe frontend"],
    headline: "Ajouter de la capacité à frontend et checkout (×3)",
    confidence: 0.64,
  };
  return [
    run(1),
    msg(500, "orchestrator", 1, "thought", `La latence p95 de frontend est à ${v(inc.value)} pour une fourchette à ${v(inc.band.q90)}, et le débit a triplé.`, large),
    done(1), done(2), run(3), run(4),
    msg(700, "orchestrator", 4, "tool_call", "recent_changes(frontend, 90 min)", { sql: "SELECT ts, kind, version, detail FROM events\nWHERE service = 'frontend' AND ts >= now() - INTERVAL 90 MINUTE" }),
    msg(600, "orchestrator", 4, "tool_result", `Déploiement frontend v5.1 à ${deployAt}, 5 minutes avant le pic.`),
    msg(700, "orchestrator", 3, "tool_call", "slice_breakdown(frontend, p95_ms, version)", { sql: "SELECT version, avgWeighted(p95_ms, requests) AS p95\nFROM requests_5m\nWHERE service = 'frontend' AND ts >= now() - INTERVAL 30 MINUTE\nGROUP BY version" }),
    msg(600, "orchestrator", 3, "tool_result", "v5.1 : 610 ms. v5.0 : 598 ms."),
    done(3), done(4), run(5),
    msg(900, "orchestrator", 5, "proposal", "Je propose un retour arrière de frontend v5.1 : le déploiement précède le pic de 5 minutes.", large),
    done(5), run(6),
    msg(1100, "critic", 6, "critique", "Désaccord. Les deux versions ont la même latence, 610 contre 598 ms. Un retour arrière ne baissera pas un trafic ×3. J'ajouterais de la capacité.", small),
    { wait: 300, type: "debate", data: { round: 1, verdict: "disagree", reason: "La version n'explique pas la latence." } },
    msg(900, "orchestrator", 5, "proposal", "Je maintiens un doute : le pic arrive juste après v5.1. Je garde le retour arrière.", large),
    msg(1000, "critic", 6, "critique", "Toujours en désaccord après 2 tours. Les chiffres pointent la charge, pas la version.", small),
    { wait: 300, type: "debate", data: { round: 2, verdict: "disagree", reason: "Le désaccord reste." } },
    done(6), run(7),
    msg(1200, "judge", 7, "verdict", "Je tranche pour la capacité : la latence suit le trafic sur les deux versions, et un retour arrière ne traite pas la charge.", { ...large, latency_ms: 2100, cost_usd: 0.0035 }),
    done(7), run(8),
    { wait: 500, type: "decision", data: { outcome: "judge", decision } },
    { wait: 300, type: "approval_requested", data: { mobile_path: `/m/${id}` } },
  ];
}
