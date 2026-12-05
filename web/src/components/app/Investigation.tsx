"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import type { Investigation } from "@/lib/store";
import QrApprove from "./QrApprove";
import { ACTION_LABEL, AGENT, fmtValue, type AgentMessage, type PlanStep } from "@/lib/types";

/* ---------- Plan de l'Orchestrateur ---------- */

export function PlanStepper({ plan }: { plan: PlanStep[] }) {
  return (
    <ol className="relative flex flex-col gap-1">
      {plan.map((s, i) => (
        <li key={s.step} className="relative flex items-center gap-3 rounded-xl px-2 py-2">
          {i < plan.length - 1 && (
            <span className="absolute left-[19px] top-[34px] h-[calc(100%-22px)] w-px bg-line">
              <motion.span
                className="absolute inset-x-0 top-0 bg-green"
                initial={false}
                animate={{ height: s.status === "done" || s.status === "skipped" ? "100%" : "0%" }}
                transition={{ duration: 0.4 }}
              />
            </span>
          )}
          <StepDot status={s.status} />
          <span className={`${AGENT[s.actor].chip} rounded-full px-2 py-0.5 text-[11px] font-semibold`}>{AGENT[s.actor].name}</span>
          <span className={`text-[14px] ${s.status === "pending" ? "text-muted" : s.status === "skipped" ? "text-muted line-through" : "text-ink"}`}>{s.title}</span>
        </li>
      ))}
    </ol>
  );
}

function StepDot({ status }: { status: PlanStep["status"] }) {
  if (status === "running")
    return <span className="relative z-10 h-6 w-6 flex-none animate-spin rounded-full border-2 border-accent border-t-transparent" aria-label="en cours" />;
  if (status === "done")
    return (
      <motion.span initial={{ scale: 0.4 }} animate={{ scale: 1 }} className="relative z-10 grid h-6 w-6 flex-none place-items-center rounded-full bg-green text-[12px] text-white" aria-label="fait">
        ✓
      </motion.span>
    );
  if (status === "skipped") return <span className="relative z-10 grid h-6 w-6 flex-none place-items-center rounded-full bg-panel-2 text-[11px] text-muted" aria-label="passé">–</span>;
  return <span className="relative z-10 h-6 w-6 flex-none rounded-full border-2 border-line bg-panel" aria-label="à venir" />;
}

/* ---------- Fil des agents ---------- */

const hms = (ts: string) => new Date(ts).toLocaleTimeString("fr-FR");

function Typewriter({ text }: { text: string }) {
  const [n, setN] = useState(0);
  useEffect(() => {
    let i = 0;
    const id = setInterval(() => {
      i += 3;
      setN(Math.min(i, text.length));
      if (i >= text.length) clearInterval(id);
    }, 16);
    return () => clearInterval(id);
  }, [text]);
  return (
    <>
      {text.slice(0, n)}
      {n < text.length && <span className="ml-0.5 inline-block h-3.5 w-1.5 translate-y-0.5 animate-pulse bg-accent" />}
    </>
  );
}

export function Feed({ inv }: { inv: Investigation | null }) {
  const end = useRef<HTMLDivElement>(null);
  const count = inv?.messages.length ?? 0;
  // Fait défiler le panneau du fil seulement, jamais la page entière.
  useEffect(() => {
    const box = end.current?.closest(".overflow-y-auto");
    if (box) box.scrollTo({ top: box.scrollHeight, behavior: "smooth" });
  }, [count]);

  if (!inv) {
    return (
      <div className="grid min-h-[300px] place-items-center rounded-2xl border border-dashed border-line text-center text-muted">
        <div>
          <p className="text-[15px]">Aucune enquête en cours.</p>
          <p className="mt-1 text-[13px]">Lancez une panne de démo pour voir les agents au travail.</p>
        </div>
      </div>
    );
  }

  let critiques = 0;
  return (
    <div className="flex flex-col gap-1">
      <AnimatePresence initial={false}>
        {inv.messages.map((m, i) => {
          const verdict = m.kind === "critique" ? inv.debates[critiques++]?.verdict : undefined;
          return (
            <motion.div
              key={`${m.ts}-${i}`}
              initial={{ opacity: 0, y: 14, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
            >
              <Message m={m} verdict={verdict} />
            </motion.div>
          );
        })}
      </AnimatePresence>
      <div ref={end} />
    </div>
  );
}

// Aperçu des lignes renvoyées par l'outil : 5 lignes et 6 colonnes au plus, nombres arrondis.
function RowsTable({ rows }: { rows: Record<string, unknown>[] }) {
  const cols = Object.keys(rows[0] ?? {}).slice(0, 6);
  const cell = (v: unknown) => (typeof v === "number" ? (Number.isInteger(v) ? v.toLocaleString("fr-FR") : v.toPrecision(3)) : String(v ?? ""));
  return (
    <div className="mt-1.5 overflow-x-auto rounded-lg border border-line">
      <table className="w-full text-left font-mono text-[11px] tabular-nums">
        <thead className="bg-panel-2 text-muted">
          <tr>{cols.map((c) => <th key={c} className="px-2 py-1 font-semibold">{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.slice(0, 5).map((r, i) => (
            <tr key={i} className="border-t border-line">
              {cols.map((c) => <td key={c} className="whitespace-nowrap px-2 py-1">{cell(r[c])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > 5 && <p className="border-t border-line px-2 py-1 text-[11px] text-muted">+ {rows.length - 5} ligne(s)</p>}
    </div>
  );
}

const VERDICT: Record<string, { label: string; cls: string }> = {
  agree: { label: "d'accord", cls: "text-green" },
  compromise: { label: "compromis", cls: "text-amber" },
  disagree: { label: "désaccord", cls: "text-red" },
};

function Message({ m, verdict }: { m: AgentMessage; verdict?: string }) {
  const a = AGENT[m.agent] ?? AGENT.system;
  const [open, setOpen] = useState(false);
  const stats = m.latency_ms ? `${(m.latency_ms / 1000).toFixed(1)} s · ${(m.cost_usd ?? 0).toFixed(4)} $ · ${m.model ?? ""}` : null;
  const isTerm = m.agent === "orchestrator" && (m.kind === "thought" || m.kind === "proposal");

  return (
    <div className="flex gap-3 rounded-xl p-2.5 transition hover:bg-panel-2">
      <span className={`${a.chip} grid h-8 w-8 flex-none place-items-center rounded-[9px] text-[13px] font-bold`}>{a.initial}</span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-2">
          <strong className="text-[14px]">{a.name}</strong>
          <span className="text-[12px] text-muted tabular-nums">{hms(m.ts)}</span>
          {m.kind === "proposal" && <span className="text-[10.5px] font-bold uppercase tracking-wider text-accent">proposition</span>}
          {verdict && <span className={`text-[10.5px] font-bold uppercase tracking-wider ${VERDICT[verdict]?.cls}`}>{VERDICT[verdict]?.label}</span>}
          {m.kind === "verdict" && <span className="text-[10.5px] font-bold uppercase tracking-wider text-amber">verdict</span>}
        </div>

        {isTerm ? (
          <div className="mt-1.5 rounded-xl bg-term p-3 font-mono text-[12.5px] leading-relaxed text-term-ink">
            <div className="mb-2 flex items-center gap-1.5 text-[10.5px] text-term-muted">
              <i className="h-2 w-2 rounded-full bg-[#ff5f57]" />
              <i className="h-2 w-2 rounded-full bg-[#febc2e]" />
              <i className="h-2 w-2 rounded-full bg-[#28c840]" />
              <span className="ml-2">{m.kind === "proposal" ? "proposition" : "raisonnement"}</span>
            </div>
            <p className="whitespace-pre-wrap">
              <Typewriter text={m.text} />
            </p>
            {stats && <p className="mt-2 text-[10.5px] text-term-muted">{stats}</p>}
          </div>
        ) : m.kind === "tool_call" ? (
          <div className="mt-1.5">
            <button
              onClick={() => setOpen((o) => !o)}
              className="flex w-full items-center gap-2 overflow-hidden rounded-lg border border-line bg-panel-2 px-2.5 py-1.5 text-left font-mono text-[12px] text-muted transition hover:border-muted"
              aria-expanded={open}
            >
              <span className="flex-none rounded bg-panel px-1.5 py-0.5 text-[10px] font-bold text-ink">{m.sql ? "SQL" : "OUTIL"}</span>
              <span className="truncate">{m.text}</span>
              {m.sql && <span className="ml-auto flex-none">{open ? "▴" : "▾"}</span>}
            </button>
            <AnimatePresence>
              {open && m.sql && (
                <motion.pre
                  initial={{ height: 0, opacity: 0 }}
                  animate={{ height: "auto", opacity: 1 }}
                  exit={{ height: 0, opacity: 0 }}
                  className="mt-1.5 overflow-hidden whitespace-pre-wrap rounded-lg bg-term p-3 font-mono text-[12px] text-term-ink"
                >
                  {m.sql}
                </motion.pre>
              )}
            </AnimatePresence>
          </div>
        ) : m.kind === "tool_result" ? (
          // Le back met le SQL dans le résultat de l'outil : il s'ouvre d'un clic, avec les premières lignes.
          <div className="mt-1 border-l-2 border-line pl-3">
            <p className="text-[14px] text-ink/85">{m.text}</p>
            {m.sql && (
              <button
                onClick={() => setOpen((o) => !o)}
                className="mt-1.5 inline-flex items-center gap-1.5 rounded-md border border-line bg-panel-2 px-2 py-0.5 font-mono text-[11px] font-semibold text-muted transition hover:border-muted hover:text-ink"
                aria-expanded={open}
              >
                {m.sql.startsWith("--") ? "MODÈLE" : "SQL"} {open ? "▴" : "▾"}
              </button>
            )}
            <AnimatePresence>
              {open && m.sql && (
                <motion.div
                  initial={{ height: 0, opacity: 0 }}
                  animate={{ height: "auto", opacity: 1 }}
                  exit={{ height: 0, opacity: 0 }}
                  className="overflow-hidden"
                >
                  <pre className="mt-1.5 whitespace-pre-wrap rounded-lg bg-term p-3 font-mono text-[12px] text-term-ink">{m.sql}</pre>
                  {!!m.rows?.length && <RowsTable rows={m.rows} />}
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        ) : (
          <>
            <p className="mt-1 text-[14.5px] leading-relaxed">{m.text}</p>
            {stats && <p className="mt-1 text-[11.5px] text-muted">{stats}</p>}
          </>
        )}
      </div>
    </div>
  );
}

/* ---------- Décision ---------- */

const OUTCOME: Record<string, string> = { agreed: "Accord", compromise: "Compromis", judge: "Tranché par le Juge" };

export function DecisionCard({ inv, onApprove }: { inv: Investigation; onApprove: (a: "yes" | "no") => void }) {
  const d = inv.decision;
  if (!d) return null;
  const r = d.range;
  const fmt = (v: number) => (r.metric === "error_rate" ? fmtValue("error_rate", v) : r.metric === "p95_ms" ? `${Math.round(v)} ms` : `${Math.round(v)} req/s`);
  const secs = inv.finishedAt ? ((inv.finishedAt - inv.startedAt) / 1000).toFixed(1) : null;
  return (
    <motion.div
      initial={{ opacity: 0, y: 24, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ type: "spring", stiffness: 260, damping: 24 }}
      className="relative overflow-hidden rounded-[20px] border border-line bg-panel p-5 shadow-card"
    >
      <span className="absolute inset-x-0 top-0 h-1 bg-accent" />
      <p className="text-[11px] font-bold uppercase tracking-[0.1em] text-accent">
        Décision proposée · {OUTCOME[inv.outcome ?? ""] ?? inv.outcome}
      </p>
      <h3 className="mt-1.5 font-serif text-[30px] leading-tight tracking-tight">{d.headline}</h3>
      <p className="mt-1 text-[14px] text-muted">
        {ACTION_LABEL[d.action]} · cause : {d.cause.summary}
      </p>
      {d.condition && <p className="mt-2 rounded-lg bg-accent-soft px-3 py-2 text-[13.5px]">Condition : {d.condition}</p>}

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div className="rounded-xl bg-panel-2 p-3">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Sans action, dans {r.horizon_minutes} min</p>
          <p className="mt-1 text-[18px] font-semibold tabular-nums">
            {fmt(r.if_nothing.q10)} à {fmt(r.if_nothing.q90)}
          </p>
          <p className="text-[12px] text-muted">fourchette Timestral q10 à q90</p>
        </div>
        {d.impact && (
          <div className="rounded-xl bg-panel-2 p-3">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">En jeu</p>
            <p className="mt-1 text-[18px] font-semibold tabular-nums">
              {Math.round(d.impact.if_nothing.q10).toLocaleString("fr-FR")} à {Math.round(d.impact.if_nothing.q90).toLocaleString("fr-FR")}
            </p>
            <p className="text-[12px] text-muted">{d.impact.label}</p>
          </div>
        )}
      </div>

      <ul className="mt-4 space-y-1.5 text-[14px]">
        {d.evidence.map((e, i) => (
          <li key={i} className="flex gap-2">
            <span className="text-accent">●</span>
            {e.finding}
          </li>
        ))}
      </ul>
      <p className="mt-3 text-[13px] text-muted">À prévenir : {d.notify.join(", ")}</p>

      <div className="mt-5 flex flex-wrap items-center gap-3">
        {inv.status === "awaiting_approval" ? (
          <>
            <button onClick={() => onApprove("yes")} className="relative rounded-full bg-accent px-6 py-3 text-[15px] font-semibold text-accent-ink shadow-[0_10px_24px_var(--accent-soft)] transition hover:brightness-105">
              <motion.span className="absolute inset-0 rounded-full bg-accent" animate={{ scale: [1, 1.15], opacity: [0.45, 0] }} transition={{ duration: 1.4, repeat: Infinity }} />
              <span className="relative">Oui, je valide</span>
            </button>
            <button onClick={() => onApprove("no")} className="rounded-full bg-panel-2 px-5 py-3 text-[15px] font-semibold transition hover:bg-line">
              Non
            </button>
            {inv.mobilePath && (
              <Link href={inv.mobilePath} target="_blank" className="text-[13px] font-medium text-accent underline-offset-4 hover:underline">
                Ouvrir la page mobile ↗
              </Link>
            )}
          </>
        ) : (
          <StatusLine inv={inv} />
        )}
      </div>
      {inv.status === "awaiting_approval" && inv.mobilePath && <QrApprove path={inv.mobilePath} />}
      <p className="mt-4 flex flex-wrap items-center gap-x-3 border-t border-line pt-3 text-[12px] text-muted">
        <span>
          {secs && <>Enquête en {secs} s · </>}coût {inv.costUsd.toFixed(4)} $ · mode {inv.llmMode}
        </span>
        {inv.traceUrl ? (
          <a href={inv.traceUrl} target="_blank" rel="noreferrer" className="font-medium text-accent underline-offset-4 hover:underline">
            Trace Langfuse de cette enquête ↗
          </a>
        ) : (
          <span>trace Langfuse : off</span>
        )}
      </p>
    </motion.div>
  );
}

function StatusLine({ inv }: { inv: Investigation }) {
  const map: Record<string, { t: string; c: string }> = {
    running: { t: "Enquête en cours…", c: "text-muted" },
    approved: { t: "Validé. L'action part dans le bac à sable.", c: "text-green" },
    rejected: { t: "Refusé. Aucune action n'est lancée.", c: "text-red" },
    resolved: { t: "Résolu : la mesure est revenue dans la fourchette.", c: "text-green" },
  };
  const s = map[inv.status] ?? map.running;
  return (
    <div className="w-full">
      <p className={`text-[15px] font-semibold ${s.c}`}>{s.t}</p>
      <AnimatePresence>
        {inv.actions.length > 0 && (
          <motion.ul initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} className="mt-2 space-y-1.5">
            {inv.actions.map((a, i) => (
              <li key={i} className="rounded-lg bg-panel-2 px-3 py-2 text-[13px]">
                <span className="font-semibold">→ {a.to} :</span> {a.text}
              </li>
            ))}
          </motion.ul>
        )}
      </AnimatePresence>
    </div>
  );
}
