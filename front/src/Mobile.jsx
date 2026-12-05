import React, { useState } from "react";
import { approve as approveApi } from "./source.js";
import { lastRun } from "./useRun.js";
import { ThemeToggle } from "./theme.jsx";

const ACTION = { rollback: "Retour arrière", add_capacity: "Ajouter de la capacité", do_nothing: "Ne rien faire" };

// Page du téléphone : une ligne et un bouton.
export default function Mobile() {
  const params = new URLSearchParams(location.hash.split("?")[1] ?? "");
  const saved = lastRun();
  const runId = params.get("run") ?? saved?.runId;
  const decision = saved?.decision; // en réel : GET /api/runs/{id} (voir docs/CONTRAT.md)
  const [done, setDone] = useState(false);

  if (!decision) {
    return (
      <div className="mobile">
        <ThemeToggle />
        <div className="mobile-card"><p className="muted">Aucune décision à valider.</p></div>
      </div>
    );
  }
  const line =
    `${ACTION[decision.action]} ${decision.action_target}`.trim() +
    ` · attendu ${decision.forecast_range.q10} à ${decision.forecast_range.q90} ${decision.forecast_range.unit}`;

  return (
    <div className="mobile">
      <ThemeToggle />
      <div className="mobile-card">
        <span className="kicker">Sentinelle · décision à valider</span>
        <p className="mobile-line serif">{line}</p>
        {decision.condition && <p className="cond">Sous condition : {decision.condition}</p>}
        {done ? (
          <p className="ok">Validé. L'action part dans le bac à sable.</p>
        ) : (
          <button className="btn-accent big-btn" onClick={async () => { await approveApi(runId); setDone(true); }}>
            Oui, je valide
          </button>
        )}
      </div>
    </div>
  );
}
