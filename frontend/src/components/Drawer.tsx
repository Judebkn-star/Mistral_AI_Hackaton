import { AgentMessage } from "../api";
import { MiniForecast } from "./Chart";

export const AGENT_LABEL: Record<string, string> = {
  orchestrator: "Orchestrateur", critic: "Critique", judge: "Juge", human: "Humain", system: "Système",
};

export function Drawer({ msg, onClose }: { msg: AgentMessage; onClose: () => void }) {
  const cols = msg.rows && msg.rows.length ? Object.keys(msg.rows[0]) : [];
  return (
    <>
      <div className="scrim" onClick={onClose} />
      <aside className="drawer">
        <button className="xbtn" onClick={onClose}>Fermer ✕</button>
        <h3>{AGENT_LABEL[msg.agent]} · étape {msg.step}</h3>
        <div style={{ color: "var(--mute)", fontSize: 14 }}>{msg.kind}</div>
        <p style={{ fontSize: 17, lineHeight: 1.45 }}>{msg.text}</p>
        {msg.sql && (<><h4>Requête SQL</h4><pre>{msg.sql}</pre></>)}
        {cols.length > 0 && (
          <>
            <h4>Résultat ({msg.rows!.length} ligne{msg.rows!.length > 1 ? "s" : ""})</h4>
            <div style={{ overflowX: "auto" }}>
              <table className="tbl">
                <thead><tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
                <tbody>{msg.rows!.slice(0, 30).map((r, i) => (
                  <tr key={i}>{cols.map((c) => <td key={c}>{fmtCell(r[c])}</td>)}</tr>
                ))}</tbody>
              </table>
            </div>
          </>
        )}
        {msg.forecast && (
          <>
            <h4>Prévision · {msg.forecast.model} · {msg.forecast.service}</h4>
            <MiniForecast forecast={{ metric: msg.forecast.metric, points: msg.forecast.points, model: msg.forecast.model }} />
          </>
        )}
        <h4>Détails</h4>
        <dl className="kv">
          <dt>Modèle</dt><dd>{msg.model ?? "—"}</dd>
          <dt>Latence</dt><dd>{msg.latency_ms != null ? `${msg.latency_ms} ms` : "—"}</dd>
          <dt>Coût</dt><dd>{msg.cost_usd != null ? `$${msg.cost_usd.toFixed(5)}` : "—"}</dd>
          <dt>Tokens</dt><dd>{msg.input_tokens != null ? `${msg.input_tokens} en · ${msg.output_tokens ?? 0} sortie` : "—"}</dd>
        </dl>
      </aside>
    </>
  );
}
function fmtCell(v: unknown) {
  if (typeof v === "number") return Number.isInteger(v) ? v : v.toFixed(4).replace(/0+$/, "");
  return String(v ?? "");
}
