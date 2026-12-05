"use client";

// État partagé de l'app. En direct, il lit le flux SSE du back (GET /api/stream, docs/CONTRATS.md §7).
// Si le back ne répond pas, il bascule sur le moteur de démo hors ligne, et l'interface le dit.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef } from "react";
import { DemoEngine, METRICS, SERVICES } from "./demo";
import { onAnswer, publishInvestigation, sendAnswer } from "./demoShare";
import type { AgentMessage, Decision, ForecastPoint, Health, Incident, Metric, PlanStep, Scenario, SentinelleEvent, SeriesPoint } from "./types";

const KEEP = 72;

export interface Investigation {
  id: string;
  incident: Incident;
  plan: PlanStep[];
  llmMode: string;
  messages: AgentMessage[];
  debates: { round: number; verdict: string; reason: string }[];
  outcome: string | null;
  decision: Decision | null;
  status: "running" | "awaiting_approval" | "approved" | "rejected" | "resolved";
  mobilePath: string | null;
  traceUrl: string | null;
  actions: { to: string; text: string }[];
  startedAt: number;
  finishedAt: number | null;
  costUsd: number;
}

interface State {
  mode: "connecting" | "live" | "demo";
  health: Health | null;
  simNow: string | null;
  series: Record<string, SeriesPoint[]>;
  forecast: Record<string, ForecastPoint[]>;
  current: Investigation | null;
  past: Investigation[];
  injecting: string | null;
}

const initial: State = { mode: "connecting", health: null, simNow: null, series: {}, forecast: {}, current: null, past: [], injecting: null };

type ActionT =
  | { type: "mode"; mode: State["mode"]; health?: Health | null }
  | { type: "series"; series: Record<string, SeriesPoint[]> }
  | { type: "forecast"; forecast: Record<string, ForecastPoint[]> }
  | { type: "event"; ev: SentinelleEvent };

function patchCurrent(s: State, id: string | undefined, fn: (i: Investigation) => Investigation): State {
  if (!s.current || (id && s.current.id !== id)) return s;
  return { ...s, current: fn(s.current) };
}

function reducer(s: State, a: ActionT): State {
  if (a.type === "mode") return { ...s, mode: a.mode, health: a.health ?? s.health };
  if (a.type === "series") return { ...s, series: { ...s.series, ...a.series } };
  if (a.type === "forecast") return { ...s, forecast: { ...s.forecast, ...a.forecast } };
  const { type, data } = a.ev;
  switch (type) {
    case "tick": {
      const series = { ...s.series };
      for (const p of data.points as (SeriesPoint & { service: string; metric: Metric })[]) {
        const k = `${p.service}:${p.metric}`;
        const prev = series[k] ?? [];
        const point = { ts: p.ts, value: p.value, q10: p.q10, q50: p.q50, q90: p.q90, out: p.out };
        if (prev.length && prev[prev.length - 1].ts === p.ts) continue;
        // Le temps simulé a reculé (remise à zéro) : on repart de ce point au lieu de mélanger deux journées.
        series[k] = prev.length && prev[prev.length - 1].ts > p.ts ? [point] : [...prev, point].slice(-KEEP);
      }
      return { ...s, series, simNow: data.sim_now };
    }
    case "forecast": {
      // Le back publie la fourchette de l'heure suivante à chaque nouvelle prévision.
      const forecast = { ...s.forecast };
      for (const f of (data.series ?? []) as { service: string; metric: Metric; points: ForecastPoint[] }[]) forecast[`${f.service}:${f.metric}`] = f.points;
      return { ...s, forecast };
    }
    case "injection":
      return { ...s, injecting: data.scenario, current: s.current && s.current.status !== "resolved" ? s.current : null };
    case "investigation_started":
      return {
        ...s,
        injecting: null,
        // Une reconnexion du flux rejoue investigation_started : on n'archive pas deux fois la même enquête.
        past: s.current && s.current.id !== data.investigation_id ? [s.current, ...s.past] : s.past,
        current: {
          id: data.investigation_id,
          incident: data.incident,
          plan: data.plan,
          llmMode: data.llm_mode,
          messages: [],
          debates: [],
          outcome: null,
          decision: null,
          status: "running",
          mobilePath: null,
          traceUrl: null,
          actions: [],
          startedAt: Date.now(),
          finishedAt: null,
          costUsd: 0,
        },
      };
    case "plan_step":
      return patchCurrent(s, data.investigation_id, (i) => ({
        ...i,
        plan: i.plan.map((p) => (p.step === data.step ? { ...p, status: data.status } : p)),
      }));
    case "agent_message":
      return patchCurrent(s, data.investigation_id, (i) => ({
        ...i,
        messages: [...i.messages, data as AgentMessage],
        costUsd: i.costUsd + (data.cost_usd ?? 0),
      }));
    case "debate":
      return patchCurrent(s, data.investigation_id, (i) => ({ ...i, debates: [...i.debates, data as any] }));
    case "decision":
      return patchCurrent(s, data.investigation_id, (i) => ({ ...i, outcome: data.outcome, decision: data.decision, finishedAt: Date.now() }));
    case "approval_requested":
      return patchCurrent(s, data.investigation_id, (i) => ({
        ...i,
        status: "awaiting_approval",
        mobilePath: data.mobile_path,
        traceUrl: data.trace_url ?? null,
        // Le back envoie le coût total de l'enquête ici ; sinon on garde la somme des messages.
        costUsd: typeof data.cost_usd === "number" ? data.cost_usd : i.costUsd,
      }));
    case "approved":
      return patchCurrent(s, data.investigation_id, (i) => ({
        ...i,
        status: data.answer === "yes" ? "approved" : "rejected",
        plan: i.plan.map((p) => (p.step === 8 ? { ...p, status: "done" } : p)),
      }));
    case "action_executed":
      return patchCurrent(s, data.investigation_id, (i) => ({ ...i, actions: data.messages ?? [] }));
    case "resolved":
      return patchCurrent(s, data.investigation_id, (i) => ({ ...i, status: "resolved" }));
    case "reset":
      // Le back repart en arrière dans le temps simulé : séries et enquête en cours ne valent plus.
      return { ...s, series: {}, forecast: {}, simNow: null, current: null, injecting: null, past: s.current ? [s.current, ...s.past] : s.past };
    default:
      return s;
  }
}

interface Ctx extends State {
  inject: (scenario: Scenario) => Promise<void>;
  approve: (id: string, answer: "yes" | "no") => Promise<void>;
  reset: () => Promise<void>;
}

const SentinelleCtx = createContext<Ctx | null>(null);

async function fetchJson<T>(url: string, init?: RequestInit, timeoutMs = 2500): Promise<T> {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch(url, { ...init, signal: ctl.signal });
    if (!r.ok) throw new Error(`${r.status}`);
    return (await r.json()) as T;
  } finally {
    clearTimeout(t);
  }
}

export function SentinelleProvider({ children }: { children: React.ReactNode }) {
  const [state, dispatch] = useReducer(reducer, initial);
  const demo = useRef<DemoEngine | null>(null);

  useEffect(() => {
    let es: EventSource | null = null;
    let unsub: (() => void) | null = null;
    let cancelled = false;

    const startDemo = () => {
      const engine = new DemoEngine();
      demo.current = engine;
      dispatch({ type: "series", series: engine.history() });
      unsub = engine.subscribe((ev) => {
        dispatch({ type: "event", ev });
        if (ev.type === "reset") dispatch({ type: "series", series: engine.history() });
      });
      engine.start();
      dispatch({ type: "mode", mode: "demo", health: { db: "demo", llm: "rules (demo)", forecaster: "seasonal demo", tracing: "off" } });
    };

    const loadSeries = async () => {
      const loads = SERVICES.flatMap((s) =>
        METRICS.map(async (m) => {
          const r = await fetchJson<{ points: { ts: string; value: number }[]; forecast: ForecastPoint[] }>(
            `/api/series?service=${s}&metric=${m}&hours=6`,
          );
          const f = new Map(r.forecast.map((p) => [p.ts, p]));
          const pts: SeriesPoint[] = r.points.map((p) => {
            const b = f.get(p.ts);
            if (!b) return { ts: p.ts, value: p.value, q10: null, q50: null, q90: null, out: false };
            return { ts: p.ts, value: p.value, q10: b.q10, q50: b.q50, q90: b.q90, out: p.value > b.q90 || p.value < b.q10 };
          });
          return [`${s}:${m}`, pts, r.forecast] as const;
        }),
      );
      const settled = await Promise.allSettled(loads);
      if (cancelled) return;
      const ok = settled.flatMap((x) => (x.status === "fulfilled" ? [x.value] : []));
      dispatch({ type: "series", series: Object.fromEntries(ok.map(([k, pts]) => [k, pts])) });
      dispatch({ type: "forecast", forecast: Object.fromEntries(ok.map(([k, , fc]) => [k, fc])) });
    };

    (async () => {
      try {
        const health = await fetchJson<Health>("/api/health", undefined, 1500);
        if (cancelled) return;
        // Un autre service peut occuper le port 8000 : on vérifie que la réponse vient bien du back de Sentinelle.
        if (!health || typeof health.llm !== "string" || typeof health.forecaster !== "string" || typeof health.db !== "string") {
          throw new Error("not the Sentinelle back end");
        }
        dispatch({ type: "mode", mode: "live", health });
        await loadSeries();
        if (cancelled) return;
        es = new EventSource("/api/stream");
        es.onmessage = (m) => {
          try {
            const ev = JSON.parse(m.data) as SentinelleEvent;
            dispatch({ type: "event", ev });
            // Après une remise à zéro, le back a rechargé son historique : on relit les séries.
            if (ev.type === "reset") setTimeout(() => void loadSeries(), 400);
          } catch {
            /* ligne illisible : ignorée */
          }
        };
      } catch {
        if (!cancelled) startDemo();
      }
    })();

    return () => {
      cancelled = true;
      es?.close();
      unsub?.();
      demo.current?.stop();
    };
  }, []);

  // Démo : l'onglet qui fait tourner l'enquête la publie, pour que /m/<id> s'ouvre dans un autre onglet.
  const cur = state.current;
  useEffect(() => {
    if (state.mode === "demo" && cur) publishInvestigation({ id: cur.id, decision: cur.decision, status: cur.status });
  }, [state.mode, cur?.id, cur?.decision, cur?.status]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (state.mode !== "demo") return;
    return onAnswer((id, answer) => demo.current?.approve(id, answer));
  }, [state.mode]);

  const inject = useCallback(
    async (scenario: Scenario) => {
      if (state.mode === "demo") return demo.current?.inject(scenario);
      await fetchJson("/api/demo/inject", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ scenario }) });
    },
    [state.mode],
  );
  const approve = useCallback(
    async (id: string, answer: "yes" | "no") => {
      if (state.mode === "demo") {
        demo.current?.approve(id, answer);
        return sendAnswer(id, answer); // l'enquête peut tourner dans un autre onglet
      }
      await fetchJson(`/api/investigations/${id}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answer }),
      });
    },
    [state.mode],
  );
  const reset = useCallback(async () => {
    if (state.mode === "demo") return demo.current?.reset();
    await fetchJson("/api/demo/reset", { method: "POST" });
  }, [state.mode]);

  const value = useMemo(() => ({ ...state, inject, approve, reset }), [state, inject, approve, reset]);
  return <SentinelleCtx.Provider value={value}>{children}</SentinelleCtx.Provider>;
}

export function useSentinelle(): Ctx {
  const c = useContext(SentinelleCtx);
  if (!c) throw new Error("useSentinelle hors de SentinelleProvider");
  return c;
}
