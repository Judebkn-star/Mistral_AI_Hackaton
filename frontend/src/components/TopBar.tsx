import { NavLink } from "react-router-dom";
import { api, Scenario } from "../api";
import { useStore } from "../store";

function parseUtc(ts: string): Date {
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(ts) ? ts : `${ts}Z`);
}

function Clock() {
  const { state } = useStore();
  const t = state.simNow ? parseUtc(state.simNow) : null;
  return (
    <div className="clock">
      <small>Horloge simulée</small>
      {t ? `${t.toISOString().slice(11, 19)}` : "--:--:--"}
    </div>
  );
}

export function Badges() {
  const { state } = useStore();
  const h = state.health;
  const items: { live: boolean; label: string; val: string }[] = h ? [
    { live: /clickhouse|cloud/i.test(h.db) && !/chdb/i.test(h.db), label: "Base", val: /chdb/i.test(h.db) ? "chDB" : h.db === "clickhouse" ? "ClickHouse Cloud" : h.db },
    { live: !/mock/i.test(h.forecaster), label: "Prévision", val: h.forecaster },
    { live: /mistral/i.test(h.llm), label: "Agents", val: /mistral/i.test(h.llm) ? "Mistral" : "règles" },
    { live: /langfuse/i.test(h.tracing) || h.tracing === "on", label: "Traces", val: h.tracing === "off" ? "Langfuse off" : "Langfuse" },
  ] : [];
  return (
    <div className="badges">
      {items.map((b) => <div key={b.label} className={`badge ${b.live ? "live" : ""}`} title={b.label}><i /><b style={{ fontWeight: 600 }}>{b.val}</b></div>)}
      {!state.connected && <div className="badge"><i style={{ background: "var(--red)" }} /><span>flux déconnecté</span></div>}
    </div>
  );
}

export function TopBar({ demo }: { demo?: boolean }) {
  const { dispatch, reload } = useStore();
  const inject = (s: Scenario) => api.inject(s).catch(() => {});
  const reset = async () => { await api.reset().catch(() => {}); dispatch({ t: "clearInv" }); dispatch({ t: "sel", service: null, metric: null }); reload(); };
  return (
    <div className="topbar">
      <div className="brand"><span className="logo" />Sentinelle</div>
      <Clock />
      <nav className="nav">
        <NavLink to="/" end className={({ isActive }) => (isActive ? "on" : "")}>Salle de contrôle</NavLink>
        <NavLink to="/tableau" className={({ isActive }) => (isActive ? "on" : "")}>Tableau</NavLink>
      </nav>
      <Badges />
      {demo && (
        <div className="demo">
          <span className="lbl">Panne de démo</span>
          <button className="btn red" onClick={() => inject("payment_v23")}>Paiement cassé après le déploiement v2.3</button>
          <button className="btn red" onClick={() => inject("cart_slow")}>Panier qui ralentit</button>
          <button className="btn red" onClick={() => inject("spike_after_deploy")}>Pic de trafic juste après un déploiement</button>
          <button className="btn ghost" onClick={reset}>Réinitialiser</button>
        </div>
      )}
    </div>
  );
}
