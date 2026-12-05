"use client";

import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import AppBar from "@/components/app/AppBar";
import LiveChart from "@/components/app/LiveChart";
import PixelScene from "@/components/PixelScene";
import ServiceMap from "@/components/three/ServiceMapLazy";
import { DecisionCard, Feed, PlanStepper } from "@/components/app/Investigation";
import { useSentinelle } from "@/lib/store";
import { METRIC_LABEL, SCENARIOS, fmtValue, type Metric } from "@/lib/types";
import { METRICS, SERVICES } from "@/lib/demo";

export default function SallePage() {
  const s = useSentinelle();
  const inv = s.current;
  const [service, setService] = useState<string>("payment");
  const [metric, setMetric] = useState<Metric>("error_rate");

  // Une enquête qui démarre montre d'elle-même la courbe en cause.
  useEffect(() => {
    if (inv) {
      setService(inv.incident.service);
      setMetric(inv.incident.metric);
    }
  }, [inv?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const points = s.series[`${service}:${metric}`] ?? [];
  const busy = !!s.injecting || inv?.status === "running";
  // Same rule as the back's detection: 2 readings outside the band in a row, or the service of the open
  // investigation. One noisy point never paints a service as "incident".
  const openService = inv && (inv.status === "running" || inv.status === "awaiting_approval") ? inv.incident.service : null;
  const status = useMemo(
    () =>
      Object.fromEntries(
        SERVICES.map((sv) => [
          sv,
          sv === openService ||
            METRICS.some((m) => {
              const pts = s.series[`${sv}:${m}`] ?? [];
              return pts.length >= 2 && !!pts.at(-1)?.out && !!pts.at(-2)?.out;
            }),
        ]),
      ) as Record<string, boolean>,
    [s.series, openService],
  );

  return (
    <div className="glow-top min-h-screen">
      <AppBar />
      <section className="px-grid relative h-[200px] overflow-hidden border-b border-line">
        <PixelScene variant="band" alarm={!!inv && inv.status !== "resolved"} />
        <div className="relative z-10 flex h-full flex-col items-center justify-center px-24 text-center">
          <p className="font-mono text-[12px] uppercase text-muted">Control room · {s.mode === "live" ? "live" : "offline demo"}</p>
          <h1 className="mt-2 font-serif text-[40px] leading-none sm:text-[56px]">
            {!inv ? "Sentinelle is on call." : inv.status === "resolved" ? "Back inside the band." : inv.status === "awaiting_approval" ? "Waiting for your yes." : "Agents are investigating."}
          </h1>
        </div>
      </section>
      <main className="mx-auto grid max-w-[1500px] gap-5 px-5 py-5 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-5">
          <ServiceMap status={status} selected={service} onSelect={setService} />
          {/* Services */}
          <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {SERVICES.map((sv) => {
              const pts = s.series[`${sv}:error_rate`] ?? [];
              const cur = pts.at(-1);
              const on = sv === service;
              return (
                <motion.button
                  key={sv}
                  whileHover={{ y: -2 }}
                  whileTap={{ scale: 0.98 }}
                  onClick={() => setService(sv)}
                  className={`card relative overflow-hidden p-3.5 text-left transition ${on ? "ring-2 ring-accent" : ""}`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[15px] font-semibold">{sv}</span>
                    <span className={`flex items-center gap-1.5 text-[11px] font-semibold ${status[sv] ? "text-red" : "text-green"}`}>
                      <span className={`h-2 w-2 rounded-full ${status[sv] ? "animate-pulse bg-red" : "bg-green"}`} />
                      {status[sv] ? "incident" : "ok"}
                    </span>
                  </div>
                  <p className="mt-1 text-[12px] text-muted tabular-nums">errors {cur ? fmtValue("error_rate", cur.value) : "—"}</p>
                  <Spark values={(s.series[`${sv}:${metric}`] ?? []).slice(-24).map((p) => p.value)} alert={status[sv]} />
                </motion.button>
              );
            })}
          </section>

          {/* Courbe */}
          <section className="card p-5">
            <div className="flex flex-wrap items-center gap-3">
              <h2 className="text-[18px] font-semibold">{service}</h2>
              <div className="flex gap-1 rounded-full bg-panel-2 p-1">
                {METRICS.map((m) => (
                  <button
                    key={m}
                    onClick={() => setMetric(m)}
                    className={`relative rounded-full px-3 py-1 text-[13px] font-medium ${metric === m ? "text-ink" : "text-muted hover:text-ink"}`}
                  >
                    {metric === m && <motion.span layoutId="metric-pill" className="absolute inset-0 rounded-full bg-panel shadow-card" />}
                    <span className="relative">{METRIC_LABEL[m]}</span>
                  </button>
                ))}
              </div>
              <span className="ml-auto text-[12px] text-muted">Last 6 hours · 1 point = 5 min</span>
            </div>
            <AnimatePresence>
              {inv && inv.incident.service === service && inv.incident.metric === metric && inv.status !== "resolved" && (
                <motion.div
                  initial={{ opacity: 0, height: 0, marginTop: 0 }}
                  animate={{ opacity: 1, height: "auto", marginTop: 14 }}
                  exit={{ opacity: 0, height: 0, marginTop: 0 }}
                  className="flex flex-wrap items-baseline gap-x-4 gap-y-1 overflow-hidden rounded-xl border border-red/25 bg-red-soft px-4 py-3"
                >
                  <span className="text-[11px] font-bold uppercase tracking-wider text-red">Outside the band</span>
                  <span className="text-[28px] font-semibold leading-none text-red tabular-nums">{fmtValue(metric, inv.incident.value)}</span>
                  <span className="text-[14px]">
                    forecast between {fmtValue(metric, inv.incident.band.q10)} and {fmtValue(metric, inv.incident.band.q90)}
                  </span>
                  <span className="text-[12px] text-muted">anomaly score {inv.incident.score.toFixed(2)}</span>
                </motion.div>
              )}
            </AnimatePresence>
            <div className="mt-4">
              <LiveChart points={points} metric={metric} forecast={s.forecast[`${service}:${metric}`]} />
            </div>
          </section>

          {/* Pannes de démo et plan */}
          <div className="grid gap-5 lg:grid-cols-[1fr_1.2fr]">
            <section className="card p-5">
              <h2 className="text-[12px] font-semibold uppercase tracking-[0.1em] text-muted">Demo outages</h2>
              <div className="mt-3 flex flex-col gap-2">
                {SCENARIOS.map((sc) => (
                  <motion.button
                    key={sc.id}
                    whileTap={{ scale: 0.98 }}
                    disabled={busy}
                    onClick={() => s.inject(sc.id)}
                    className="flex items-center gap-3 rounded-xl border border-line bg-panel px-4 py-3 text-left text-[14.5px] font-medium transition enabled:hover:border-ink disabled:opacity-45"
                  >
                    <span className="h-2.5 w-2.5 flex-none rounded-full bg-red" />
                    {sc.label}
                    {s.injecting === sc.id && <span className="ml-auto text-[12px] text-muted">injecting…</span>}
                  </motion.button>
                ))}
              </div>
              <button onClick={() => s.reset()} className="mt-3 text-[13px] font-medium text-muted underline-offset-4 hover:text-ink hover:underline">
                Reset
              </button>
              {s.injecting && (
                <p className="mt-3 text-[13px] text-muted">The outage is starting. Sentinelle waits for 2 readings outside the band before opening the incident.</p>
              )}
            </section>
            <section className="card p-5">
              <h2 className="text-[12px] font-semibold uppercase tracking-[0.1em] text-muted">Orchestrator plan</h2>
              <div className="mt-3">
                {inv ? <PlanStepper plan={inv.plan} /> : <p className="text-[14px] text-muted">The plan appears when an investigation opens.</p>}
              </div>
            </section>
          </div>
        </div>

        {/* Agents */}
        <div className="flex min-w-0 flex-col gap-5">
          <section className="card flex max-h-[calc(100vh-120px)] min-h-[420px] flex-col p-5 xl:sticky xl:top-[84px]">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-[12px] font-semibold uppercase tracking-[0.1em] text-muted">Agents at work</h2>
                <p className="mt-1 text-[16px] font-semibold">#{inv ? inv.incident.incident_id : "on-call"}</p>
              </div>
              {inv?.status === "running" && (
                <span className="flex items-center gap-1.5 rounded-full bg-panel-2 px-2.5 py-1 text-[12px] font-medium text-muted">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-green" />
                  Live
                </span>
              )}
            </div>
            <div className="-mx-2 mt-3 flex-1 overflow-y-auto px-2">
              <Feed inv={inv} />
              {inv?.decision && (
                <div className="mt-3 pb-1">
                  <DecisionCard inv={inv} onApprove={(a) => s.approve(inv.id, a)} />
                </div>
              )}
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}

function Spark({ values, alert }: { values: number[]; alert: boolean }) {
  if (values.length < 2) return <div className="mt-2 h-8" />;
  const lo = Math.min(...values), hi = Math.max(...values);
  const d = values.map((v, i) => `${i ? "L" : "M"}${(i / (values.length - 1)) * 100},${28 - ((v - lo) / (hi - lo || 1)) * 24}`).join("");
  return (
    <svg viewBox="0 0 100 32" preserveAspectRatio="none" className="mt-2 h-8 w-full" aria-hidden>
      <path d={d} fill="none" stroke={alert ? "var(--red)" : "var(--muted)"} strokeWidth={1.6} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
