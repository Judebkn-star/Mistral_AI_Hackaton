// Source des événements d'une enquête. Format : docs/CONTRAT.md, section 3.
//
// Deux modes :
//  - maquette (par défaut) : rejoue les fixtures générées par les agents Python (mode factice) ;
//  - réel (VITE_API=1)    : appelle le back FastAPI, via le proxy /api.
//
// Pour passer en réel : `VITE_API=1 npm run dev`.

import payment_v23 from "./fixtures/payment_v23.json";
import cart_slow from "./fixtures/cart_slow.json";
import traffic_spike from "./fixtures/traffic_spike.json";

export const SCENARIOS = [
  { id: "payment_v23", label: "Paiement cassé après v2.3" },
  { id: "cart_slow", label: "Le panier ralentit" },
  { id: "traffic_spike", label: "Pic de trafic après déploiement" },
];

const FIXTURES = { payment_v23, cart_slow, traffic_spike };
const REAL = import.meta.env.VITE_API === "1";

// Pause avant chaque événement, pour que la salle de contrôle se lise en direct.
const DELAY = { tool_call: 1200, agent_message: 1800, plan: 700, decision: 1200, run_finished: 600 };

/** Lance une enquête. `onEvent` reçoit chaque événement. Renvoie une fonction d'arrêt. */
export function startRun(scenario, onEvent) {
  return REAL ? startReal(scenario, onEvent) : startMock(scenario, onEvent);
}

function startMock(scenario, onEvent) {
  const events = FIXTURES[scenario];
  const runId = `run-${Math.random().toString(36).slice(2, 8)}`;
  let i = 0;
  let timer;
  const step = () => {
    if (i >= events.length) return;
    const ev = { ...events[i], run_id: runId, ts: new Date().toISOString() };
    i += 1;
    onEvent(ev);
    timer = setTimeout(step, DELAY[ev.type] ?? 400);
  };
  timer = setTimeout(step, 300);
  return () => clearTimeout(timer);
}

function startReal(scenario, onEvent) {
  let es;
  let closed = false;
  (async () => {
    const res = await fetch("/api/incidents/inject", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scenario }),
    });
    const { run_id } = await res.json();
    if (closed) return;
    es = new EventSource(`/api/runs/${run_id}/events`);
    es.onmessage = (m) => onEvent(JSON.parse(m.data));
  })().catch((e) => console.error("Back injoignable", e));
  return () => {
    closed = true;
    es?.close();
  };
}

/** Le « oui » humain. En maquette, on fait semblant. */
export async function approve(runId) {
  if (!REAL) return { approved: true };
  const res = await fetch(`/api/runs/${runId}/approve`, { method: "POST" });
  return res.json();
}

/** Série de démonstration pour la courbe. À remplacer par GET /series quand le back la fournit. */
export function mockSeries(incident, anomalous) {
  const n = 90;
  const f = incident?.forecast ?? { q10: 0.8, q50: 1, q90: 1.2 };
  const spread = f.q90 - f.q10;
  const points = [];
  for (let k = 0; k < n; k++) {
    const wave = Math.sin(k / 6) * spread * 0.18;
    const band = { q10: f.q10 + wave * 0.4, q50: f.q50 + wave * 0.4, q90: f.q90 + wave * 0.4 };
    let observed = f.q50 + wave + (Math.sin(k * 12.9898) * 0.5) * spread * 0.2;
    if (anomalous && k > n - 22) {
      const t = (k - (n - 22)) / 6;
      observed = f.q50 + Math.min(1, t) * (incident.observed - f.q50);
    }
    points.push({ k, observed, ...band });
  }
  return points;
}
