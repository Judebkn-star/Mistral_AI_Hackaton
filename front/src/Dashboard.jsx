import React from "react";

// Les chiffres viennent de docs/RESULTATS.md (tâche SQL, 15h15). Tant qu'ils manquent, on affiche « — ».
const FIGURES = [
  { n: 1, label: "Avance sur la panne, contre un seuil fixe", value: null },
  { n: 2, label: "Cause trouvée (score « cause juste »)", value: null },
  { n: 3, label: "Coût et durée d'une enquête", value: null },
  { n: 4, label: "Paiements sauvés (q90)", value: null },
];

const BACKTEST = [
  { model: "Timestral", lead: null, miss: null, falseAlarm: null },
  { model: "Seuil fixe", lead: null, miss: null, falseAlarm: null },
  { model: "Même heure la veille", lead: null, miss: null, falseAlarm: null },
];

export default function Dashboard({ run }) {
  const { finished } = run.state;
  const figures = FIGURES.map((f) =>
    f.n === 3 && finished
      ? { ...f, value: `${(finished.total_latency_ms / 1000).toFixed(1)} s · ${finished.total_cost_usd.toFixed(4)} $` }
      : f
  );
  const cell = (v, suffix = "") => (v == null ? "—" : `${v}${suffix}`);

  return (
    <div className="dash">
      <h1 className="dash-title serif">Ce que Sentinelle prouve</h1>
      <p className="muted">Mesuré sur une fenêtre jamais vue, contre deux baselines.</p>
      <h2>Les 4 chiffres</h2>
      <div className="figures">
        {figures.map((f) => (
          <div key={f.n} className="figure">
            <span className="num">CHIFFRE {f.n}</span>
            <span className="big serif">{f.value ?? "—"}</span>
            <span>{f.label}</span>
          </div>
        ))}
      </div>

      <h2>Backtest sur une fenêtre jamais vue</h2>
      <div className="table-wrap">
      <table>
        <thead>
          <tr><th>Modèle</th><th>Avance sur la panne</th><th>Pannes ratées</th><th>Fausses alertes</th></tr>
        </thead>
        <tbody>
          {BACKTEST.map((r) => (
            <tr key={r.model} className={r.model === "Timestral" ? "hl" : ""}>
              <td>{r.model}</td><td>{cell(r.lead, " min")}</td><td>{cell(r.miss)}</td><td>{cell(r.falseAlarm)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      <p className="muted small">Les résultats arrivent de Natalia (docs/RESULTATS.md). Les ratés sont expliqués à côté.</p>

      <h2>Trace du dernier run</h2>
      {finished?.trace_url ? (
        <p><a href={finished.trace_url} target="_blank" rel="noreferrer">Ouvrir dans Langfuse</a></p>
      ) : (
        <p className="muted">Pas de trace pour l'instant. Lancez une panne dans la salle de contrôle.</p>
      )}
    </div>
  );
}
