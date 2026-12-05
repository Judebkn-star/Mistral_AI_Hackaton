import React, { createContext, useContext, useEffect, useReducer, useRef } from "react";
import {
  api, AgentMessage, Decision, ForecastPoint, Health, Incident, InvestigationSummary, Metric, PlanStep,
  Results, ServiceInfo, SeriesPoint,
} from "./api";
import { openStream, SSEEvent } from "./stream";

export interface Series { points: SeriesPoint[]; forecast: ForecastPoint[]; model: string; unit: string }
export interface Debate { round: number; verdict: string; reason: string }
export interface Inv {
  id: string; incident: Incident; plan: PlanStep[]; messages: AgentMessage[]; debates: Debate[];
  decision?: Decision | null; outcome?: string | null; status: string; llm_mode: string;
  approved?: "yes" | "no" | null; executed?: { messages: { to: string; text: string }[] } | null; resolved: boolean;
  mobilePath?: string; started_at?: string;
}
export interface State {
  health: Health | null; services: ServiceInfo[]; series: Record<string, Series>; simNow: string | null;
  inv: Inv | null; list: InvestigationSummary[]; results: Results | null; connected: boolean;
  selService: string | null; selMetric: Metric | null; forecastModel: string | null;
}
const init: State = {
  health: null, services: [], series: {}, simNow: null, inv: null, list: [], results: null, connected: false,
  selService: null, selMetric: null, forecastModel: null,
};
export const skey = (s: string, m: string) => `${s}|${m}`;
// Back timestamps come as "YYYY-MM-DD HH:MM:SS" or ISO: normalise before comparing them as strings.
const tsKey = (t: string) => t.replace(" ", "T").slice(0, 19);
const MAX_POINTS = 240;

type Act =
  | { t: "health"; v: Health }
  | { t: "services"; v: ServiceInfo[] }
  | { t: "series"; service: string; metric: Metric; v: Series }
  | { t: "list"; v: InvestigationSummary[] }
  | { t: "results"; v: Results }
  | { t: "conn"; v: boolean }
  | { t: "sel"; service: string | null; metric: Metric | null }
  | { t: "loadInv"; v: InvestigationSummary }
  | { t: "clearInv" }
  | { t: "ev"; e: SSEEvent };

function invFromSummary(s: InvestigationSummary): Inv {
  return {
    id: s.investigation_id, incident: s.incident, plan: s.plan, messages: s.messages ?? [], debates: [],
    decision: s.decision, outcome: s.outcome, status: s.status, llm_mode: s.llm_mode,
    approved: s.status === "approved" || s.status === "resolved" ? "yes" : s.status === "rejected" ? "no" : null,
    executed: null, resolved: s.status === "resolved", started_at: s.started_at,
    mobilePath: `/m/${s.investigation_id}`,
  };
}

function reduce(st: State, a: Act): State {
  switch (a.t) {
    case "health": return { ...st, health: a.v, simNow: st.simNow ?? a.v.sim_now };
    case "services": return { ...st, services: a.v };
    case "series": return { ...st, series: { ...st.series, [skey(a.service, a.metric)]: a.v } };
    case "list": return { ...st, list: a.v };
    case "results": return { ...st, results: a.v };
    case "conn": return { ...st, connected: a.v };
    case "sel": return { ...st, selService: a.service, selMetric: a.metric };
    case "clearInv": return { ...st, inv: null };
    case "loadInv": {
      if (st.inv && st.inv.id === a.v.investigation_id && st.inv.messages.length >= (a.v.messages?.length ?? 0)) return st;
      return { ...st, inv: invFromSummary(a.v) };
    }
    case "ev": return reduceEvent(st, a.e);
  }
}

function reduceEvent(st: State, e: SSEEvent): State {
  const d = e.data;
  const inv = st.inv;
  const mine = inv && d && d.investigation_id === inv.id;
  switch (e.type) {
    case "tick": {
      const series = { ...st.series };
      const services = st.services.slice();
      for (const p of d.points as any[]) {
        const k = skey(p.service, p.metric);
        const cur = series[k];
        if (!cur) continue;
        let pts = cur.points;
        const last = pts[pts.length - 1];
        const np: SeriesPoint = { ts: p.ts, value: p.value, q10: p.q10, q50: p.q50, q90: p.q90, out: p.out };
        if (last && tsKey(last.ts) === tsKey(p.ts)) pts = [...pts.slice(0, -1), np];
        else if (last && tsKey(p.ts) < tsKey(last.ts)) pts = [np];  // replay restarted: never mix two days
        else pts = [...pts, np];
        if (pts.length > MAX_POINTS) pts = pts.slice(pts.length - MAX_POINTS);
        // drop forecast points that are now in the past
        const fc = cur.forecast.filter((f) => f.ts > p.ts);
        series[k] = { ...cur, points: pts, forecast: fc };
        const si = services.findIndex((s) => s.service === p.service);
        if (si >= 0) services[si] = { ...services[si], metrics: { ...services[si].metrics, [p.metric]: p.value } };
      }
      return { ...st, series, services, simNow: d.sim_now };
    }
    case "reset":
      // The back rewound the replay (end of history or a reset from another client).
      return { ...st, series: {}, inv: null, simNow: d?.sim_start ?? null };
    case "forecast": {
      const series = { ...st.series };
      for (const s of d.series as any[]) {
        const k = skey(s.service, s.metric);
        if (series[k]) series[k] = { ...series[k], forecast: s.points, model: d.model };
      }
      return { ...st, series, forecastModel: d.model };
    }
    case "incident": {
      const services = st.services.map((s) => (s.service === d.service ? { ...s, status: "incident" as const } : s));
      return { ...st, services, selService: d.service, selMetric: d.metric };
    }
    case "investigation_started": {
      const n: Inv = {
        id: d.investigation_id, incident: d.incident, plan: d.plan, messages: [], debates: [], status: "running",
        llm_mode: d.llm_mode, resolved: false, executed: null, approved: null,
      };
      const services = st.services.map((s) => (s.service === d.incident.service ? { ...s, status: "incident" as const } : s));
      return { ...st, inv: n, services, selService: d.incident.service, selMetric: d.incident.metric };
    }
    case "plan_step":
      if (!mine) return st;
      return { ...st, inv: { ...inv!, plan: inv!.plan.map((p) => (p.step === d.step ? { ...p, status: d.status } : p)) } };
    case "agent_message":
      if (!inv || d.investigation_id !== inv.id) return st;
      return { ...st, inv: { ...inv, messages: [...inv.messages, d as AgentMessage] } };
    case "debate":
      if (!mine) return st;
      return { ...st, inv: { ...inv!, debates: [...inv!.debates, { round: d.round, verdict: d.verdict, reason: d.reason }] } };
    case "decision":
      if (!mine) return st;
      return { ...st, inv: { ...inv!, decision: d.decision, outcome: d.outcome } };
    case "approval_requested":
      if (!mine) return st;
      return { ...st, inv: { ...inv!, mobilePath: d.mobile_path, status: "awaiting_approval" } };
    case "approved":
      if (!mine) return st;
      return {
        ...st,
        inv: {
          ...inv!,
          approved: d.answer,
          status: d.answer === "yes" ? "approved" : "rejected",
          plan: inv!.plan.map((p) => (p.step === 8 ? { ...p, status: "done" } : p)),
        },
      };
    case "action_executed":
      if (!mine) return st;
      return { ...st, inv: { ...inv!, executed: { messages: d.messages ?? [] } } };
    case "resolved": {
      const services = st.services.map((s) => (s.service === d.service ? { ...s, status: "ok" as const } : s));
      if (!mine) return { ...st, services };
      return { ...st, services, inv: { ...inv!, resolved: true, status: "resolved" } };
    }
    default: return st;
  }
}

interface Ctx { state: State; dispatch: React.Dispatch<Act>; reload: () => void }
const C = createContext<Ctx>(null as any);
export const useStore = () => useContext(C);

export const KEY_METRIC: Metric = "rps";

export function StoreProvider({ children }: { children: React.ReactNode }) {
  const [state, dispatch] = useReducer(reduce, init);
  const loadedSeries = useRef<Set<string>>(new Set());
  const selRef = useRef<string | null>(null);
  selRef.current = state.selService;

  const loadSeries = async (service: string, metric: Metric) => {
    const k = skey(service, metric);
    if (loadedSeries.current.has(k)) return;
    loadedSeries.current.add(k);
    try {
      const r = await api.series(service, metric, 6);
      dispatch({ t: "series", service, metric, v: { points: r.points, forecast: r.forecast, model: r.model, unit: r.unit } });
    } catch { loadedSeries.current.delete(k); }
  };

  const reload = async () => {
    loadedSeries.current = new Set();
    try {
      const [h, s, l] = await Promise.all([api.health(), api.services(), api.investigations()]);
      dispatch({ t: "health", v: h }); dispatch({ t: "services", v: s }); dispatch({ t: "list", v: l });
      await Promise.all(s.map((x) => loadSeries(x.service, KEY_METRIC)));
      const sel = selRef.current;
      if (sel) (["rps", "p95_ms", "error_rate"] as Metric[]).forEach((m) => loadSeries(sel, m));
      const sick = s.find((x) => x.status === "incident");
      if (sick) {
        const open = l.find((i) => i.status !== "resolved" && i.status !== "rejected" && i.status !== "failed") ?? l[0];
        if (open) { try { dispatch({ t: "loadInv", v: await api.investigation(open.investigation_id) }); } catch { /* */ } }
      }
    } catch { /* backend not up yet */ }
    api.results().then((v) => dispatch({ t: "results", v })).catch(() => {});
  };

  useEffect(() => {
    reload();
    const close = openStream(
      (e) => {
        dispatch({ t: "ev", e });
        if (e.type === "resolved" || e.type === "approved" || e.type === "decision" || e.type === "approval_requested") {
          api.investigations().then((v) => dispatch({ t: "list", v })).catch(() => {});
        }
        if (e.type === "reset") setTimeout(() => reload(), 400);  // let the back refill the live tables
        if (e.type === "injection") api.investigations().then((v) => dispatch({ t: "list", v })).catch(() => {});
      },
      (ok) => dispatch({ t: "conn", v: ok }),
    );
    const hi = setInterval(() => { api.health().then((v) => dispatch({ t: "health", v })).catch(() => {}); }, 15000);
    return () => { close(); clearInterval(hi); };
  }, []);

  // lazily load series for selected service/metric
  useEffect(() => {
    if (state.selService) {
      (["rps", "p95_ms", "error_rate"] as Metric[]).forEach((m) => loadSeries(state.selService!, m));
    }
  }, [state.selService, state.services.length]);
  // incident metric series for sparkline
  useEffect(() => {
    if (state.inv) loadSeries(state.inv.incident.service, state.inv.incident.metric);
  }, [state.inv?.id]);

  return <C.Provider value={{ state, dispatch, reload }}>{children}</C.Provider>;
}
