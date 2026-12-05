import { useEffect, useState } from "react";
import { AgentMessage, fmtMetric, Metric, METRIC_LABEL, METRIC_SHORT } from "../api";
import { KEY_METRIC, skey, useStore } from "../store";
import { MainChart, Spark } from "../components/Chart";
import { TopBar } from "../components/TopBar";
import { DecisionCard, Feed, PlanPanel } from "../components/Panels";
import { Drawer } from "../components/Drawer";

export default function ControlRoom() {
  const { state, dispatch } = useStore();
  const [drawer, setDrawer] = useState<AgentMessage | null>(null);
  const inv = state.inv;
  const sick = state.services.find((s) => s.status === "incident");
  const service = state.selService ?? inv?.incident.service ?? sick?.service ?? state.services.find((s) => s.service === "payment")?.service ?? state.services[0]?.service ?? null;
  const metric: Metric = state.selMetric ?? inv?.incident.metric ?? "rps";
  const incidentHere = !!inv && !inv.resolved && inv.incident.service === service;
  const alert = !!sick && !(inv?.resolved);
  const ser = service ? state.series[skey(service, metric)] : undefined;
  const publicUrl = state.health?.public_url || window.location.origin;

  useEffect(() => { const k = (e: KeyboardEvent) => e.key === "Escape" && setDrawer(null); window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k); }, []);

  return (
    <div className={`cr ${alert ? "alert" : ""}`}>
      <TopBar demo />
      <div className="grid">
        <div className="panel">
          <h2>Services <span className="sub">{state.services.length}</span></h2>
          <div className="svc-list">
            {state.services.map((s) => {
              const bad = s.status === "incident" && !inv?.resolved;
              const m: Metric = inv && inv.incident.service === s.service ? inv.incident.metric : KEY_METRIC;
              const sr = state.series[skey(s.service, m)] ?? state.series[skey(s.service, KEY_METRIC)];
              return (
                <div key={s.service} className={`svc ${bad ? "bad" : ""} ${s.service === service ? "sel" : ""}`}
                  onClick={() => dispatch({ t: "sel", service: s.service, metric: state.selMetric ?? (bad ? inv?.incident.metric ?? null : null) })}>
                  <div><span className="nm">{s.service}</span><span className={`chip ${bad ? "bad" : "ok"}`}>{bad ? "PANNE" : "OK"}</span></div>
                  <Spark points={sr?.points ?? []} bad={bad} />
                  <div className="val">{METRIC_SHORT[m]} {fmtMetric(m, s.metrics[m])}</div>
                </div>
              );
            })}
            {!state.services.length && <div className="empty">Connexion au backend…</div>}
          </div>
        </div>

        <div className="panel">
          <div className="chart-head">
            <div className={`chart-title ${incidentHere ? "bad" : ""}`}>{service ?? "—"} · {METRIC_LABEL[metric]}</div>
            <div className="seg">
              {(["rps", "p95_ms", "error_rate"] as Metric[]).map((m) => (
                <button key={m} className={m === metric ? "on" : ""} onClick={() => dispatch({ t: "sel", service, metric: m })}>{METRIC_SHORT[m]}</button>
              ))}
            </div>
            <div className="fc-label">Prévision : <b>{ser?.model ?? state.forecastModel ?? state.health?.forecaster ?? "—"}</b></div>
          </div>
          <div className="chart-wrap">
            {ser ? <MainChart points={ser.points} forecast={ser.forecast} metric={metric} /> : <div className="empty">Chargement de la série…</div>}
          </div>
          <div className="legend">
            <span><i className="lg-line" /> Réel</span>
            <span><i className="lg-band" /> Fourchette Timestral q10–q90</span>
            <span><i className="lg-dash" /> Médiane prévue (projection)</span>
            <span><i className="lg-dot" /> Hors fourchette</span>
          </div>
        </div>

        <div className="right">
          <PlanPanel plan={inv?.plan} />
          <Feed inv={inv} onOpen={setDrawer} />
        </div>
      </div>
      <DecisionCard inv={inv} publicUrl={publicUrl} />
      {drawer && <Drawer msg={drawer} onClose={() => setDrawer(null)} />}
    </div>
  );
}
