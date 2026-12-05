import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useStore } from "../store";
import { TopBar } from "../components/TopBar";

const NAMES: Record<string, string> = { timestral: "Timestral", "mock-seasonal": "mock-seasonal", fixed: "Seuil fixe", threshold: "Seuil fixe", seasonal_naive: "Même heure la veille", naive: "Même heure la veille" };
function pretty(k: string) {
  const l = k.toLowerCase();
  if (/mock/.test(l)) return "mock-seasonal";
  if (/timestral/.test(l)) return "Timestral";
  if (/seuil|fixed|thresh/.test(l)) return "Seuil fixe";
  if (/veille|naive|seasonal|yesterday/.test(l)) return "Même heure la veille";
  return NAMES[k] ?? k;
}

/** Accepts several shapes: array of {model,mae,coverage_80}, {models: {name: {mae|mae_relative, coverage_80}}}, or {model: {mae, coverage_80}}. */
function backtestRows(bt: any): { model: string; mae: number; coverage: number | null }[] {
  if (!bt) return [];
  let arr: any[] = [];
  if (Array.isArray(bt)) arr = bt;
  else if (Array.isArray(bt.models)) arr = bt.models;
  else if (bt.models && typeof bt.models === "object") {
    arr = Object.entries(bt.models)
      .filter(([k, v]) => !k.startsWith("_") && v && typeof v === "object" && !Array.isArray(v))
      .map(([k, v]: any) => ({ model: k, ...v }));
  } else if (Array.isArray(bt.results)) arr = bt.results;
  else if (typeof bt === "object") {
    arr = Object.entries(bt)
      .filter(([k, v]) => !k.startsWith("_") && v && typeof v === "object" && !Array.isArray(v))
      .map(([k, v]: any) => ({ model: k, ...v }));
  }
  return arr.map((r) => {
    const rawCov = r.coverage_80 ?? r.coverage;
    return {
      model: pretty(String(r.model ?? r.name ?? "?")),
      mae: Number(r.mae ?? r.MAE ?? r.mae_relative ?? 0),
      coverage: rawCov == null ? null : Number(rawCov),
    };
  }).filter((r) => r.mae || r.coverage != null);
}

export default function Dashboard() {
  const { state } = useStore();
  const res = state.results;
  const rows = backtestRows(res?.backtest);
  const cov = rows.map((r) => ({
    ...r,
    coverage: r.coverage == null ? null : (r.coverage <= 1 ? r.coverage * 100 : r.coverage),
  }));
  return (
    <div className="dash">
      <TopBar />
      <div className="tiles">
        {(res?.numbers ?? []).slice(0, 4).map((n) => (
          <div className="tile" key={n.key}><div className="v tnum">{n.value}</div><div className="l">{n.label}</div><div className="dt">{n.detail}</div></div>
        ))}
        {!res && <div className="tile"><div className="l" style={{ color: "var(--mute)" }}>Résultats en cours de chargement…</div></div>}
      </div>
      <div className="two">
        <div className="panel">
          <h2>Backtest · erreur moyenne (MAE, plus bas = mieux)</h2>
          {cov.length ? (
            <div style={{ height: 240 }}>
              <ResponsiveContainer>
                <BarChart data={cov} margin={{ left: 0, right: 10, top: 6 }}>
                  <CartesianGrid stroke="#ffffff14" vertical={false} />
                  <XAxis dataKey="model" interval={0} stroke="#8d97b8" tick={{ fill: "#c6cde6", fontSize: 13 }} tickLine={false} />
                  <YAxis stroke="#8d97b8" tick={{ fill: "#8d97b8", fontSize: 13 }} tickLine={false} axisLine={false} width={50} />
                  <Tooltip contentStyle={{ background: "#0b1020", border: "1px solid #243056", borderRadius: 10 }} cursor={{ fill: "#ffffff08" }} />
                  <Bar dataKey="mae" name="MAE" fill="#d4a63a" radius={[4, 4, 0, 0]} maxBarSize={80} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <div className="empty">Pas de backtest disponible.</div>}
        </div>
        <div className="panel">
          <h2>Comparaison des détecteurs</h2>
          {cov.length ? (
            <table className="tbl big">
              <thead><tr><th>Méthode</th><th>MAE</th><th>Couverture 80 %</th></tr></thead>
              <tbody>{cov.map((r) => (
                <tr key={r.model} style={r.model === "Timestral" ? { color: "var(--gold)", fontWeight: 600 } : undefined}>
                  <td>{r.model}</td><td className="tnum">{r.mae.toFixed(3)}</td><td className="tnum">{r.coverage == null ? "—" : `${r.coverage.toFixed(0)} %`}</td>
                </tr>))}</tbody>
            </table>
          ) : <div className="empty">—</div>}
        </div>
      </div>
      <div className="panel">
        <h2>Enquêtes</h2>
        <table className="tbl big">
          <thead><tr><th>Service</th><th>Durée</th><th>Coût</th><th>Issue</th><th>Cause juste</th><th>Trace</th></tr></thead>
          <tbody>
            {state.list.map((i) => (
              <tr key={i.investigation_id}>
                <td>{i.incident.service} · {i.incident.metric}</td>
                <td className="tnum">{i.latency_ms != null ? `${(i.latency_ms / 1000).toFixed(1)} s` : "—"}</td>
                <td className="tnum">{i.cost_usd != null ? `$${i.cost_usd.toFixed(4)}` : "—"}</td>
                <td>{i.outcome ? ({ agreed: "Accord", compromise: "Compromis", judge: "Juge" } as any)[i.outcome] : i.status}</td>
                <td>{i.cause_correct == null ? "—" : i.cause_correct ? <span className="ok-c">✓</span> : <span className="ko-c">✗</span>}</td>
                <td>{i.trace_url ? <a href={i.trace_url} target="_blank" rel="noreferrer">Langfuse ↗</a> : "—"}</td>
              </tr>
            ))}
            {!state.list.length && <tr><td colSpan={6} style={{ color: "var(--mute)" }}>Aucune enquête pour l'instant.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
