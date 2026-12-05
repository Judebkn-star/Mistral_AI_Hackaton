"use client";

import { useEffect, useState } from "react";
import { motion } from "motion/react";
import AppBar from "@/components/app/AppBar";
import CountUp from "@/components/CountUp";
import Reveal from "@/components/Reveal";
import Tilt from "@/components/Tilt";
import AlertBars from "@/components/three/AlertBarsLazy";
import { useSentinelle } from "@/lib/store";
import { ACTION_LABEL } from "@/lib/types";

interface Num { key: string; label: string; value: string; detail: string }

// Repli quand le back ne répond pas : les chiffres de docs/RESULTATS.md et docs/resultats_eval.json,
// mesurés sur la vraie panne de la track 2.
const FALLBACK: Num[] = [
  { key: "lead", label: "Lead over the outage, against a fixed threshold", value: "0 min", detail: "Timestral and the fixed threshold both alert 5 min after the start." },
  { key: "cause", label: "Cause found (\"right cause\" score)", value: "2 / 3", detail: "evaluate.py in real mode, one run per outage. Right service and right action 3 times out of 3; the payment miss leaves out version v2.3." },
  { key: "cost", label: "Cost and duration of one investigation", value: "4 ¢ · 47 s", detail: "Measured average ($0.040, 46.7 s) with Mistral Large 4, Small and Timestral-209M, traced in Langfuse." },
  { key: "saved", label: "Payments saved (real)", value: "≈ 47,800", detail: "Failures avoided if the rollback ran at the alert. The real figure exceeds q90: Timestral underestimates the duration." },
];

const BACKTEST = [
  { model: "Timestral-209M", lead: "0 min", fa: 4, hl: true },
  { model: "Fixed threshold", lead: "0 min", fa: 11, hl: false },
  { model: "Same hour yesterday", lead: "not evaluable", fa: null, hl: false },
];

export default function TableauPage() {
  const s = useSentinelle();
  const [nums, setNums] = useState<Num[]>(FALLBACK);
  const [source, setSource] = useState("docs/RESULTATS.md");

  useEffect(() => {
    if (s.mode !== "live") return;
    fetch("/api/results")
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((r: { numbers?: Num[] }) => {
        if (r.numbers?.length) {
          // Un chiffre vide ("—") ou mal formaté (un dict Python brut) garde la valeur de RESULTATS.md à la même place.
          const clean = (n: Num) => !!n.value && n.value !== "—" && !/^[{[]/.test(n.value);
          setNums(r.numbers.map((n, i) => (clean(n) || !FALLBACK[i] ? n : { ...n, value: FALLBACK[i].value })));
          setSource("GET /api/results, supplemented by docs/RESULTATS.md");
        }
      })
      .catch(() => {});
  }, [s.mode]);

  const runs = [s.current, ...s.past].filter((x): x is NonNullable<typeof x> => !!x && !!x.decision);
  const maxFa = 11;

  return (
    <div className="glow-top min-h-screen">
      <AppBar />
      <main className="mx-auto max-w-[1200px] px-5 py-10">
        <Reveal>
          <p className="text-[13px] font-semibold uppercase tracking-[0.12em] text-accent">Dashboard</p>
          <h1 className="mt-2 font-serif text-[52px] leading-none tracking-tight sm:text-[68px]">What Sentinelle proves</h1>
          <p className="mt-3 text-[17px] text-muted">Measured on a window it had never seen, against two baselines. Source: {source}.</p>
        </Reveal>

        <section className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {nums.map((n, i) => (
            <Reveal key={n.key} delay={i * 0.08}>
              <Tilt className="card flex flex-col gap-2 p-5">
                <span className="font-mono text-[11px] font-bold text-accent">FIGURE {i + 1}</span>
                <span className="font-serif text-[44px] leading-none tracking-tight">{n.value}</span>
                <span className="text-[14px] font-semibold">{n.label}</span>
                <span className="text-[13px] leading-relaxed text-muted">{n.detail}</span>
              </Tilt>
            </Reveal>
          ))}
        </section>

        <Reveal delay={0.05}>
          <div className="mt-8">
            <AlertBars />
          </div>
        </Reveal>

        <Reveal delay={0.1}>
          <section className="card mt-8 overflow-hidden">
            <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-line px-6 py-4">
              <h2 className="text-[18px] font-semibold">Backtest on the real outage</h2>
              <span className="text-[13px] text-muted">48 series, OpenTelemetry demo shop, 5 min step</span>
            </div>
            <table className="w-full text-left">
              <thead className="bg-panel-2 text-[11px] font-semibold uppercase tracking-wider text-muted">
                <tr>
                  <th className="px-6 py-3">Method</th>
                  <th className="px-6 py-3">Lead over the outage</th>
                  <th className="px-6 py-3">False alerts before the outage</th>
                </tr>
              </thead>
              <tbody>
                {BACKTEST.map((r) => (
                  <tr key={r.model} className="border-t border-line">
                    <td className={`px-6 py-4 text-[15px] ${r.hl ? "font-semibold shadow-[inset_3px_0_0_var(--accent)]" : ""}`}>{r.model}</td>
                    <td className="px-6 py-4 text-[15px] tabular-nums">{r.lead}</td>
                    <td className="px-6 py-4">
                      {r.fa == null ? (
                        <span className="text-[14px] text-muted">less than 24 h of context</span>
                      ) : (
                        <div className="flex items-center gap-3">
                          <span className="w-6 text-[15px] font-semibold tabular-nums">
                            <CountUp to={r.fa} />
                          </span>
                          <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-panel-2">
                            <motion.div
                              className={`h-full rounded-full ${r.hl ? "bg-accent" : "bg-muted"}`}
                              initial={{ width: 0 }}
                              whileInView={{ width: `${(r.fa / maxFa) * 100}%` }}
                              viewport={{ once: true }}
                              transition={{ duration: 1.1, ease: [0.22, 1, 0.36, 1] }}
                            />
                          </div>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="border-t border-line px-6 py-4 text-[13px] leading-relaxed text-muted">
              Where it falls short: the outage starts all at once (0% then about 40% errors in a few minutes). Timestral wins on
              false alerts, not on speed.
            </p>
          </section>
        </Reveal>

        <Reveal delay={0.1}>
          <section className="card mt-8 overflow-hidden">
            <div className="border-b border-line px-6 py-4">
              <h2 className="text-[18px] font-semibold">Investigations this session</h2>
            </div>
            {runs.length === 0 ? (
              <p className="px-6 py-8 text-[15px] text-muted">No investigation yet. Start an outage in the control room.</p>
            ) : (
              <ul>
                {runs.map((r) => (
                  <li key={r.id} className="flex flex-wrap items-center gap-x-6 gap-y-1 border-t border-line px-6 py-4 first:border-t-0">
                    <span className="font-mono text-[13px] text-muted">{r.incident.incident_id}</span>
                    <span className="text-[15px] font-semibold">{r.decision ? ACTION_LABEL[r.decision.action] : "—"}</span>
                    <span className="text-[14px] text-muted">{r.decision?.headline}</span>
                    <span className="ml-auto text-[13px] tabular-nums text-muted">
                      {r.finishedAt ? `${((r.finishedAt - r.startedAt) / 1000).toFixed(1)} s · ` : ""}
                      ${r.costUsd.toFixed(4)} · {r.status}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </Reveal>
      </main>
    </div>
  );
}
