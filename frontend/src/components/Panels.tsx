import { useEffect, useRef, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { Action, AgentMessage, api, Decision, fmtRange, Metric, METRIC_LABEL, PlanStep } from "../api";
import { Inv } from "../store";
import { AGENT_LABEL } from "./Drawer";

export function PlanPanel({ plan }: { plan: PlanStep[] | undefined }) {
  const steps: PlanStep[] = plan && plan.length ? plan : [
    [1, "Trouver la mesure hors fourchette", "orchestrator"], [2, "Trouver le service touché", "orchestrator"],
    [3, "Découper par version, région, endpoint et machine", "orchestrator"], [4, "Chercher un changement juste avant", "orchestrator"],
    [5, "Proposer une action du menu, avec la fourchette de Timestral", "orchestrator"], [6, "Contre-vérifier avec les chiffres", "critic"],
    [7, "Trancher le désaccord", "judge"], [8, "Valider sur le téléphone", "human"],
  ].map(([step, title, actor]) => ({ step: step as number, title: title as string, actor: actor as any, status: "pending" as const }));
  return (
    <div className="panel">
      <h2>Plan de l'Orchestrateur <span className="sub">{plan?.length ? "" : "en veille"}</span></h2>
      <div className="plan">
        {steps.map((s) => (
          <div key={s.step} className={`step ${s.status}`}>
            <span className="ico">
              {s.status === "pending" && <span className="pend" />}
              {s.status === "running" && <span className="spin" />}
              {s.status === "done" && <svg width="18" height="18" viewBox="0 0 18 18"><circle cx="9" cy="9" r="8" fill="#3ccf9122" stroke="#3ccf91" /><path d="M5 9.4l2.7 2.6L13 6.6" stroke="#3ccf91" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>}
              {s.status === "skipped" && <span className="skip" />}
            </span>
            <span>{s.title}{s.status === "running" && <span className="dots"><b /><b /><b /></span>}</span>
            <span className={`actor a-${s.actor}`}>{AGENT_LABEL[s.actor]}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function Feed({ inv, onOpen }: { inv: Inv | null; onOpen: (m: AgentMessage) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const n = inv?.messages.length ?? 0;
  useEffect(() => { if (ref.current) ref.current.scrollTop = ref.current.scrollHeight; }, [n]);
  return (
    <div className="panel" style={{ minHeight: 0 }}>
      <h2>Fil des agents <span className="sub">{inv ? `${n} message${n > 1 ? "s" : ""} · ${inv.llm_mode === "mistral" ? "Mistral" : "règles"}` : ""}</span></h2>
      {!n ? <div className="empty">Aucune enquête en cours.<br />Déclenchez une panne de démo pour lancer les agents.</div> : (
        <div className="feed" ref={ref}>
          {inv!.messages.map((m, i) => (
            <div key={i} className={`msg a-${m.agent}`} onClick={() => onOpen(m)}>
              <div className="who">{AGENT_LABEL[m.agent]}{m.sql && <span className="tag">SQL</span>}</div>
              <div className="tx">{m.text}</div>
              <div className="meta">{m.latency_ms != null ? `${m.latency_ms} ms` : "—"} · {m.cost_usd != null ? `$${m.cost_usd.toFixed(4)}` : "—"}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export const ACTION_FR: Record<Action, string> = { rollback: "Revenir en arrière", scale_up: "Ajouter de la capacité", do_nothing: "Ne rien faire" };
const OUT_FR: Record<string, string> = { agreed: "Accord", compromise: "Compromis", judge: "Juge" };

export function targetText(d: Decision) {
  const t = d.target || {};
  const parts: string[] = [];
  if (t.service) parts.push(t.service);
  if (t.to_version) parts.push(`vers ${t.to_version}`);
  for (const [k, v] of Object.entries(t)) if (!["service", "to_version"].includes(k)) parts.push(`${k} ${v}`);
  return parts.join(" · ");
}

export function rangeSentence(d: Decision) {
  const r = fmtRange(d.range.metric, d.range.if_nothing, d.range.unit);
  return { r, text: `Si on ne fait rien, dans ${d.range.horizon_minutes} min : ` };
}

export function DecisionCard({ inv, publicUrl }: { inv: Inv | null; publicUrl: string }) {
  const [busy, setBusy] = useState(false);
  const d = inv?.decision;
  if (!inv || !d) {
    return <div className="decision idle">{inv ? "Les agents débattent… la décision apparaîtra ici." : "Salle de contrôle en veille · aucune décision à valider"}</div>;
  }
  const { r, text } = rangeSentence(d);
  const done = inv.resolved;
  const sent = !!inv.executed || inv.approved === "yes";
  const url = `${publicUrl}${inv.mobilePath ?? `/m/${inv.id}`}`;
  const validate = async () => { setBusy(true); try { await api.approve(inv.id, "yes"); } finally { setBusy(false); } };
  return (
    <div className={`decision ${done ? "done" : sent ? "done" : "pending"}`}>
      <div>
        <div className="d-action">
          <span>{ACTION_FR[d.action]}</span>
          {inv.outcome && <span className={`outcome o-${inv.outcome}`}>{OUT_FR[inv.outcome] ?? inv.outcome}</span>}
        </div>
        <div className="d-target">{targetText(d)}</div>
        <div className="d-cause">{d.cause.summary}</div>
        {d.condition && <div className="cond">Condition : {d.condition}</div>}
      </div>
      <div>
        <div className="d-range">{text}<em className="tnum">{r.q50}</em> <span className="tnum" style={{ color: "var(--mute)", fontSize: 16, fontWeight: 500 }}>(q10 {r.lo} – q90 {r.hi})</span></div>
        {d.impact && (() => { const i = fmtRange("rps", d.impact.if_nothing); return <div className="d-row">Impact : <b>{d.impact.label}</b> · <span className="tnum">{i.q50}</span> <span style={{ color: "var(--mute)" }}>({i.lo} – {i.hi})</span></div>; })()}
        {d.notify.length > 0 && <div className="d-row">À prévenir : <b>{d.notify.join(", ")}</b></div>}
        {inv.executed && (
          <div className="sent">{inv.executed.messages.map((m, i) => <div key={i}><b>{m.to}</b> · {m.text}</div>)}</div>
        )}
      </div>
      <div>
        {done ? (
          <div><div className="status-big">✓ Résolu</div><div style={{ color: "var(--mute)", marginTop: 4, fontSize: 14 }}>Action envoyée (bac à sable)</div></div>
        ) : sent ? (
          <div><div className="status-big" style={{ fontSize: 22 }}>✓ Action envoyée<br />(bac à sable)</div><div style={{ color: "var(--mute)", marginTop: 6 }}>En attente du retour dans la bande…</div></div>
        ) : inv.approved === "no" ? (
          <div className="status-big" style={{ color: "var(--mute)", fontSize: 22 }}>Refusée</div>
        ) : (
          <div className="qr">
            <div className="box"><QRCodeSVG value={url} size={104} level="M" /></div>
            <div className="t">Valider sur le téléphone</div>
            <button className="btn" disabled={busy} onClick={validate}>Valider ici</button>
          </div>
        )}
      </div>
    </div>
  );
}

export function metricTitle(service: string, metric: Metric) { return `${service} · ${METRIC_LABEL[metric]}`; }
