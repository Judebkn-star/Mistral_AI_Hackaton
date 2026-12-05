// Offline demo engine: it emits the same events as GET /api/stream (docs/CONTRATS.md §7),
// so the front end runs without the back end. The UI always shows "Offline demo" in this mode.
// Real agents have no scripted answers in code: this script is only for the mock.
import type { Band, Decision, Incident, Metric, PlanStep, Scenario, SentinelleEvent, SeriesPoint } from "./types";

type Listener = (ev: SentinelleEvent) => void;

export const SERVICES = ["frontend", "checkout", "payment", "cart"] as const;
export const METRICS: Metric[] = ["rps", "p95_ms", "error_rate"];
const TICK_MS = 1200; // 1 tick = 5 simulated minutes
const STEP_MIN = 5;
const KEEP = 72; // 6 heures

const BASE: Record<string, Record<Metric, number>> = {
  frontend: { rps: 420, p95_ms: 210, error_rate: 0.004 },
  checkout: { rps: 160, p95_ms: 340, error_rate: 0.006 },
  payment: { rps: 95, p95_ms: 280, error_rate: 0.005 },
  cart: { rps: 210, p95_ms: 160, error_rate: 0.003 },
};

const PLAN: Omit<PlanStep, "status">[] = [
  { step: 1, title: "Find the reading outside its band", actor: "orchestrator" },
  { step: 2, title: "Find the affected service", actor: "orchestrator" },
  { step: 3, title: "Slice by version, region, endpoint and host", actor: "orchestrator" },
  { step: 4, title: "Look for a change just before", actor: "orchestrator" },
  { step: 5, title: "Propose an action from the menu, with the Timestral range", actor: "orchestrator" },
  { step: 6, title: "Cross-check against the numbers (2 rounds at most)", actor: "critic" },
  { step: 7, title: "Settle the disagreement (only if one is left)", actor: "judge" },
  { step: 8, title: "Approve on the phone", actor: "human" },
];

// Deterministic pseudo-random noise: same curve on every load.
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
    if (m === "rps") return v * 3; // traffic stays ×3 even after capacity is added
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

const hhmm = (t: number) => new Date(t).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "UTC" });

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

  /** The last 6 hours of each series, to fill the curves at start. */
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
          { to: "payments team", text: "Rollback of payment v2.3 to v2.2 started, in the sandbox." },
          { to: "customer support", text: "Payment incident is being resolved. Tell customers who call." },
        ],
      },
      cart_slow: {
        action: "rollback",
        messages: [
          { to: "cart team", text: "Cart config set back to 50 Redis connections, in the sandbox. Check checkout in 10 min." },
        ],
      },
      spike_after_deploy: {
        action: "scale_up",
        messages: [
          { to: "platform team", text: "Frontend and checkout capacity raised to ×3, in the sandbox." },
          { to: "frontend team", text: "v5.1 stays in place: the version does not explain the latency." },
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
  const large = { model: "mistral-large-4-0 (demo)", latency_ms: 2400, cost_usd: 0.0041 };
  const small = { model: "mistral-small-latest (demo)", latency_ms: 900, cost_usd: 0.0006 };
  const v = (x: number) => (inc.metric === "error_rate" ? `${(x * 100).toFixed(1)} %` : `${Math.round(x)} ms`);
  const deployAt = hhmm(t0);

  if (sc === "payment_v23") {
    const decision: Decision = {
      action: "rollback",
      target: { service: "payment", to_version: "v2.2" },
      cause: { service: "payment", dimension: "version", value: "v2.3", change: `Deploy of payment v2.3 at ${deployAt}`, summary: "The errors come from the v2.3 hosts, on /charge." },
      range: { service: "payment", metric: "error_rate", horizon_minutes: 60, if_nothing: { q10: 0.21, q50: 0.235, q90: 0.26 }, unit: "%" },
      impact: { label: "failed payments per hour", if_nothing: { q10: 1900, q50: 2250, q90: 2600 }, saved_if_action: { q10: 1800, q50: 2150, q90: 2500 } },
      evidence: [
        { finding: "35% errors on v2.3, against 0.4% on v2.2", sql: "SELECT version, sum(errors)/sum(requests) FROM requests_5m ..." },
        { finding: `Deploy of v2.3 at ${deployAt}, 10 minutes before the outage` },
      ],
      notify: ["payments team", "customer support"],
      headline: "Roll back payment from v2.3 to v2.2",
      confidence: 0.86,
    };
    return [
      run(1),
      msg(500, "orchestrator", 1, "thought", `Payment errors are at ${v(inc.value)}; the Timestral range stops at ${v(inc.band.q90)}. Looking for the source.`, large),
      done(1), run(2),
      msg(700, "orchestrator", 2, "tool_call", "Comparing services over the last half hour.", { sql: "SELECT service, sum(errors)/sum(requests) AS rate\nFROM requests_5m\nWHERE ts >= now() - INTERVAL 30 MINUTE\nGROUP BY service ORDER BY rate DESC" }),
      msg(600, "orchestrator", 2, "tool_result", "payment 23%, checkout 19% (downstream), the others under 1%."),
      done(2), run(3),
      msg(700, "orchestrator", 3, "tool_call", "slice_breakdown(payment, error_rate, version)", { sql: "SELECT version, sum(errors)/sum(requests) AS rate\nFROM requests_5m\nWHERE service = 'payment' AND ts >= now() - INTERVAL 30 MINUTE\nGROUP BY version" }),
      msg(600, "orchestrator", 3, "tool_result", "v2.3: 35% errors on /charge. v2.2: 0.4%. 2 of 3 hosts on v2.3."),
      done(3), run(4),
      msg(700, "orchestrator", 4, "tool_call", "recent_changes(payment, 90 min)", { sql: "SELECT ts, kind, version, detail FROM events\nWHERE service = 'payment' AND ts >= now() - INTERVAL 90 MINUTE\nORDER BY ts DESC" }),
      msg(600, "orchestrator", 4, "tool_result", `Deploy of payment v2.3 at ${deployAt}, 10 minutes before the outage.`),
      done(4), run(5),
      msg(700, "orchestrator", 5, "tool_call", "forecast_if_nothing(payment, error_rate, 60 min)"),
      msg(600, "orchestrator", 5, "tool_result", "With no action, in 60 min: 21% to 26% errors. That is 1,900 to 2,600 failed payments per hour."),
      msg(900, "orchestrator", 5, "proposal", "I propose rolling payment back to v2.2. Only the v2.3 hosts fail, and the deploy comes 10 minutes before the outage.", large),
      done(5), run(6),
      msg(1100, "critic", 6, "critique", "Agreed. 35% errors on v2.3 against 0.4% on v2.2, same endpoint. No other change in the last 90 minutes.", small),
      { wait: 300, type: "debate", data: { round: 1, verdict: "agree", reason: "The numbers match." } },
      done(6), done(7, "skipped"), run(8),
      { wait: 500, type: "decision", data: { outcome: "agreed", decision } },
      { wait: 300, type: "approval_requested", data: { mobile_path: `/m/${id}` } },
    ];
  }

  if (sc === "cart_slow") {
    const decision: Decision = {
      action: "rollback",
      target: { service: "cart", config: "pool Redis 5 → 50" },
      condition: "Check checkout latency 10 minutes after the rollback.",
      cause: { service: "cart", dimension: "config", change: `Cart config: Redis pool 50 → 5 at ${deployAt}`, summary: "The smaller Redis pool makes every cart request wait." },
      range: { service: "cart", metric: "p95_ms", horizon_minutes: 60, if_nothing: { q10: 1300, q50: 1480, q90: 1700 }, unit: "ms" },
      impact: { label: "abandoned carts per hour", if_nothing: { q10: 120, q50: 185, q90: 260 } },
      evidence: [
        { finding: "All 3 cart hosts slow down equally: it is not one machine" },
        { finding: `Redis pool config change at ${deployAt}` },
      ],
      notify: ["cart team", "checkout team"],
      headline: "Set the cart Redis pool back to 50, then check checkout",
      confidence: 0.72,
    };
    return [
      run(1),
      msg(500, "orchestrator", 1, "thought", `Cart p95 latency is at ${v(inc.value)}; the range tops out at ${v(inc.band.q90)}.`, large),
      done(1), run(2),
      msg(600, "orchestrator", 2, "tool_result", "cart ×4, checkout ×1.5. The other services are inside their band."),
      done(2), run(3),
      msg(700, "orchestrator", 3, "tool_call", "slice_breakdown(cart, p95_ms, host)", { sql: "SELECT host, avgWeighted(p95_ms, requests) AS p95\nFROM requests_5m\nWHERE service = 'cart' AND ts >= now() - INTERVAL 30 MINUTE\nGROUP BY host" }),
      msg(600, "orchestrator", 3, "tool_result", "cart-1 1,420 ms, cart-2 1,460 ms, cart-3 1,440 ms: all 3 hosts slow down the same."),
      done(3), run(4),
      msg(700, "orchestrator", 4, "tool_call", "recent_changes(cart, 90 min)", { sql: "SELECT ts, kind, detail FROM events\nWHERE service = 'cart' AND ts >= now() - INTERVAL 90 MINUTE" }),
      msg(600, "orchestrator", 4, "tool_result", `Cart config: Redis pool 50 → 5, at ${deployAt}.`),
      done(4), run(5),
      msg(700, "orchestrator", 5, "tool_result", "With no action, in 60 min: 1,300 to 1,700 ms. 120 to 260 abandoned carts per hour."),
      msg(900, "orchestrator", 5, "proposal", "I propose setting the Redis pool back to 50 connections. The slowdown hits every host and starts with the config change.", large),
      done(5), run(6),
      msg(1100, "critic", 6, "critique", "Rollback agreed, but checkout is slowing too (×1.5). I ask for a condition: check checkout 10 minutes later.", small),
      { wait: 300, type: "debate", data: { round: 1, verdict: "compromise", reason: "Action accepted on condition." } },
      done(6), done(7, "skipped"), run(8),
      { wait: 500, type: "decision", data: { outcome: "compromise", decision } },
      { wait: 300, type: "approval_requested", data: { mobile_path: `/m/${id}` } },
    ];
  }

  const decision: Decision = {
    action: "scale_up",
    target: { service: "frontend", factor: "×3" },
    cause: { service: "frontend", dimension: "traffic", summary: "Traffic tripled. Latency follows load on both versions." },
    range: { service: "frontend", metric: "p95_ms", horizon_minutes: 60, if_nothing: { q10: 560, q50: 640, q90: 720 }, unit: "ms" },
    impact: { label: "slow requests (> 500 ms) per hour", if_nothing: { q10: 41000, q50: 52000, q90: 63000 } },
    evidence: [
      { finding: "v5.1 and v5.0 have the same latency (610 vs 598 ms)" },
      { finding: "Traffic ×3 on frontend and checkout, with no related event" },
    ],
    notify: ["platform team", "frontend team"],
    headline: "Add capacity to frontend and checkout (×3)",
    confidence: 0.64,
  };
  return [
    run(1),
    msg(500, "orchestrator", 1, "thought", `Frontend p95 latency is at ${v(inc.value)} for a range up to ${v(inc.band.q90)}, and throughput tripled.`, large),
    done(1), done(2), run(3), run(4),
    msg(700, "orchestrator", 4, "tool_call", "recent_changes(frontend, 90 min)", { sql: "SELECT ts, kind, version, detail FROM events\nWHERE service = 'frontend' AND ts >= now() - INTERVAL 90 MINUTE" }),
    msg(600, "orchestrator", 4, "tool_result", `Deploy of frontend v5.1 at ${deployAt}, 5 minutes before the spike.`),
    msg(700, "orchestrator", 3, "tool_call", "slice_breakdown(frontend, p95_ms, version)", { sql: "SELECT version, avgWeighted(p95_ms, requests) AS p95\nFROM requests_5m\nWHERE service = 'frontend' AND ts >= now() - INTERVAL 30 MINUTE\nGROUP BY version" }),
    msg(600, "orchestrator", 3, "tool_result", "v5.1 : 610 ms. v5.0 : 598 ms."),
    done(3), done(4), run(5),
    msg(900, "orchestrator", 5, "proposal", "I propose rolling frontend back from v5.1: the deploy comes 5 minutes before the spike.", large),
    done(5), run(6),
    msg(1100, "critic", 6, "critique", "Disagree. Both versions have the same latency, 610 vs 598 ms. A rollback will not lower ×3 traffic. I would add capacity.", small),
    { wait: 300, type: "debate", data: { round: 1, verdict: "disagree", reason: "The version does not explain the latency." } },
    msg(900, "orchestrator", 5, "proposal", "I still doubt it: the spike comes right after v5.1. I keep the rollback.", large),
    msg(1000, "critic", 6, "critique", "Still disagree after 2 rounds. The numbers point at load, not the version.", small),
    { wait: 300, type: "debate", data: { round: 2, verdict: "disagree", reason: "The disagreement stays." } },
    done(6), run(7),
    msg(1200, "judge", 7, "verdict", "I rule for capacity: latency follows traffic on both versions, and a rollback does not deal with load.", { ...large, latency_ms: 2100, cost_usd: 0.0035 }),
    done(7), run(8),
    { wait: 500, type: "decision", data: { outcome: "judge", decision } },
    { wait: 300, type: "approval_requested", data: { mobile_path: `/m/${id}` } },
  ];
}
