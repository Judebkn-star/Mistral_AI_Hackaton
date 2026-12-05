import React, { useMemo, useState } from "react";
import Chart from "./Chart.jsx";
import { SCENARIOS, mockSeries } from "./source.js";

const ACTOR = {
  orchestrator: { name: "Orchestrateur", cls: "a-orch" },
  critic: { name: "Critique", cls: "a-critic" },
  judge: { name: "Juge", cls: "a-judge" },
  human: { name: "Humain", cls: "a-human" },
};
const ACTION = { rollback: "Retour arrière", add_capacity: "Ajouter de la capacité", do_nothing: "Ne rien faire" };
const OUTCOME = { agreement: "Accord", compromise: "Compromis", disagreement: "Désaccord" };

export default function ControlRoom({ run }) {
  const { state, start, approve } = run;
  const [selected, setSelected] = useState(null);
  const series = useMemo(
    () => (state.incident ? mockSeries(state.incident, true) : mockSeries(null, false)),
    [state.incident]
  );
  const mobileUrl = `${location.origin}${location.pathname}#/mobile`;

  return (
    <div className="room">
      <section className="panel">
        <h2>Pannes de démo</h2>
        <div className="buttons">
          {SCENARIOS.map((s) => (
            <button key={s.id} className="btn-red" disabled={state.running} onClick={() => start(s.id)}>
              {s.label}
            </button>
          ))}
        </div>
        {state.incident && (
          <p className="alert">
            <strong>{state.incident.service}</strong> · {state.incident.metric} à {state.incident.observed}, prévu entre{" "}
            {state.incident.forecast.q10} et {state.incident.forecast.q90}. Score d'anomalie {state.incident.anomaly_score}.
          </p>
        )}
        <Chart points={series} unit={state.incident?.metric ?? ""} />
        <h2>Plan de l'Orchestrateur</h2>
        <ol className="plan">
          {state.plan.length === 0 && <li className="muted">Lancez une panne pour voir le plan.</li>}
          {state.plan.map((s) => {
            const status = s.n < state.currentStep ? "done" : s.n === state.currentStep ? "now" : "todo";
            return (
              <li key={s.n} className={`step ${status}`}>
                <span className={`chip ${ACTOR[s.actor].cls}`}>{ACTOR[s.actor].name}</span> {s.title}
              </li>
            );
          })}
        </ol>
      </section>

      <section className="panel feed">
        <h2>Les agents au travail</h2>
        {state.feed.length === 0 && <p className="muted">Aucun message pour l'instant.</p>}
        {state.feed.map((ev) => (
          <FeedItem key={ev.id} ev={ev} onOpen={() => setSelected(ev.agent)} />
        ))}
        {state.decision && <DecisionCard d={state.decision} finished={state.finished} approved={state.approved} onApprove={approve} />}
        {state.decision && (
          <p className="muted small">
            Page mobile pour le « oui » : <a href={mobileUrl}>{mobileUrl}</a>
          </p>
        )}
      </section>

      {selected && <Drawer agent={selected} feed={state.feed} onClose={() => setSelected(null)} />}
    </div>
  );
}

function FeedItem({ ev, onOpen }) {
  const a = ACTOR[ev.agent] ?? ACTOR.orchestrator;
  if (ev.type === "tool_call") {
    return (
      <button className="msg tool" onClick={onOpen}>
        <span className={`chip ${a.cls}`}>{a.name}</span>
        <code>{ev.data.tool === "sql" ? "SQL" : "Timestral"}</code> {String(ev.data.input).slice(0, 90)}
        <span className="meta">{ev.data.latency_ms} ms</span>
      </button>
    );
  }
  return (
    <button className="msg" onClick={onOpen}>
      <span className={`chip ${a.cls}`}>{a.name}</span>
      {ev.data.verdict && <span className={`verdict v-${ev.data.verdict}`}>{ev.data.verdict}</span>}
      <p>{ev.data.text}</p>
      <span className="meta">
        {ev.data.latency_ms ?? "—"} ms · {(ev.data.cost_usd ?? 0).toFixed(4)} $
      </span>
    </button>
  );
}

function DecisionCard({ d, finished, approved, onApprove }) {
  return (
    <div className="decision">
      <h3>
        Décision : {ACTION[d.action]} {d.action_target && <em>({d.action_target})</em>}
      </h3>
      <p>
        {OUTCOME[d.outcome]} · retour attendu entre <strong>{d.forecast_range.q10}</strong> et{" "}
        <strong>{d.forecast_range.q90}</strong> {d.forecast_range.unit}
        {d.expected_if_no_action && <> (sans action : jusqu'à {d.expected_if_no_action.q90})</>}
      </p>
      {d.condition && <p className="cond">Condition : {d.condition}</p>}
      {d.dissent && <p className="cond">Désaccord du Critique : {d.dissent}</p>}
      <ul>{d.evidence.map((e, i) => <li key={i}>{e.summary}</li>)}</ul>
      <p className="small">À prévenir : {d.notify.map((n) => n.team).join(", ")}</p>
      {finished && (
        <p className="small muted">
          Durée {(finished.total_latency_ms / 1000).toFixed(1)} s · coût {finished.total_cost_usd.toFixed(4)} $
          {finished.trace_url && <> · <a href={finished.trace_url} target="_blank" rel="noreferrer">trace Langfuse</a></>}
        </p>
      )}
      {approved ? <p className="ok">Validé. L'action part dans le bac à sable.</p> : (
        <button className="btn-gold" onClick={onApprove}>Oui, j'approuve</button>
      )}
    </div>
  );
}

function Drawer({ agent, feed, onClose }) {
  const mine = feed.filter((e) => e.agent === agent);
  const calls = mine.filter((e) => e.type === "agent_message");
  const latency = calls.reduce((s, e) => s + (e.data.latency_ms ?? 0), 0);
  const cost = calls.reduce((s, e) => s + (e.data.cost_usd ?? 0), 0);
  return (
    <aside className="drawer">
      <button className="close" onClick={onClose}>Fermer</button>
      <h2>{ACTOR[agent]?.name}</h2>
      <p className="muted">
        {calls[0]?.data.model ?? "—"} · {calls.length} réponse(s) · {latency} ms · {cost.toFixed(4)} $
      </p>
      {mine.filter((e) => e.type === "tool_call").map((e) => (
        <div key={e.id} className="detail">
          <h4>{e.data.tool === "sql" ? "SQL" : "Prévision Timestral"} · {e.data.latency_ms} ms</h4>
          <pre>{typeof e.data.input === "string" ? e.data.input : JSON.stringify(e.data.input)}</pre>
          <pre className="out">{e.data.output}</pre>
        </div>
      ))}
      {calls.map((e) => (
        <div key={e.id} className="detail">
          <h4>Réponse · {e.data.tokens_in ?? 0} jetons en, {e.data.tokens_out ?? 0} out</h4>
          <p>{e.data.text}</p>
        </div>
      ))}
    </aside>
  );
}
