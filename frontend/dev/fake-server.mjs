// Fake Sentinelle backend (contract docs/CONTRATS.md section 7). Node built-ins only. Port 8001.
import http from "node:http";

const SERVICES = ["gateway", "frontend", "auth", "catalog", "search", "cart", "checkout", "payment", "notifications"];
const BASE = { gateway: 220, frontend: 180, auth: 60, catalog: 140, search: 90, cart: 70, checkout: 45, payment: 40, notifications: 25 };
const STEP = 5 * 60 * 1000;
let simNow = Date.UTC(2026, 11, 5, 14, 0, 0);
let incident = null; // {service,since}
let inv = null;
const invList = [];
const clients = new Set();
let results = null;

const rnd = (s) => { const x = Math.sin(s * 9301 + 49297) * 233280; return x - Math.floor(x); };
function truth(service, metric, t) {
  const h = (t / 3600000) % 24;
  const day = 1 + 0.25 * Math.sin(((h - 6) / 24) * 2 * Math.PI);
  const rps = BASE[service] * day;
  if (metric === "rps") return rps;
  if (metric === "p95_ms") return 120 + (SERVICES.indexOf(service) * 14) + 18 * Math.sin(((h - 5) / 24) * 2 * Math.PI);
  return 0.006 + 0.002 * Math.sin(h);
}
function value(service, metric, t) {
  let v = truth(service, metric, t) * (1 + (rnd(t / STEP + SERVICES.indexOf(service) * 7 + (metric.length)) - 0.5) * 0.06);
  if (incident && incident.service === service && metric === "error_rate" && t >= incident.since) {
    v = Math.min(0.35, 0.008 + ((t - incident.since) / STEP + 1) * 0.07);
  }
  return v;
}
function band(service, metric, t) {
  const m = truth(service, metric, t);
  const w = metric === "error_rate" ? 0.004 : m * 0.08;
  return { q10: Math.max(0, m - w), q50: m, q90: m + w };
}
const iso = (t) => new Date(t).toISOString().replace(".000Z", "Z");
function series(service, metric, hours = 6) {
  const n = Math.round((hours * 3600000) / STEP);
  const points = [], forecast = [];
  for (let i = n; i >= 0; i--) {
    const t = simNow - i * STEP, b = band(service, metric, t), v = value(service, metric, t);
    points.push({ ts: iso(t), value: v, ...b, out: v > b.q90 || v < b.q10 });
  }
  for (let i = 1; i <= 12; i++) {
    const t = simNow + i * STEP; let b = band(service, metric, t);
    if (incident && incident.service === service && metric === "error_rate") b = { q10: 0.003, q50: 0.006, q90: 0.011 };
    forecast.push({ ts: iso(t), ...b });
  }
  return { service, metric, unit: metric === "rps" ? "req/s" : metric === "p95_ms" ? "ms" : "%", model: "Timestral-209M", points, forecast };
}
const status = () => SERVICES.map((s) => ({
  service: s, status: incident && incident.service === s ? "incident" : "ok",
  metrics: Object.fromEntries(["rps", "p95_ms", "error_rate"].map((m) => [m, value(s, m, simNow)])),
}));

function send(e) {
  const line = `data: ${JSON.stringify({ ...e, ts: new Date().toISOString() })}\n\n`;
  for (const c of clients) c.write(line);
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function tick() {
  simNow += STEP;
  const pts = [];
  for (const s of SERVICES) for (const m of ["rps", "p95_ms", "error_rate"]) {
    const b = band(s, m, simNow), v = value(s, m, simNow);
    pts.push({ service: s, metric: m, ts: iso(simNow), value: v, ...b, out: v > b.q90 || v < b.q10 });
  }
  send({ type: "tick", data: { sim_now: iso(simNow), points: pts } });
  if (simNow % (STEP * 6) === 0) {
    send({ type: "forecast", data: { made_at: iso(simNow), model: "Timestral-209M", model_size: "209M", series: SERVICES.flatMap((s) => ["rps", "p95_ms", "error_rate"].map((m) => ({ service: s, metric: m, points: series(s, m, 0.01).forecast }))) } });
  }
}
setInterval(tick, 1000);

const PLAN = [
  [1, "Trouver la mesure hors fourchette", "orchestrator"], [2, "Trouver le service touché", "orchestrator"],
  [3, "Découper par version, région, endpoint et machine", "orchestrator"], [4, "Chercher un changement juste avant", "orchestrator"],
  [5, "Proposer une action du menu, avec la fourchette de Timestral", "orchestrator"], [6, "Contre-vérifier avec les chiffres (2 tours au plus)", "critic"],
  [7, "Trancher le désaccord (seulement s'il reste)", "judge"], [8, "Valider sur le téléphone", "human"],
].map(([step, title, actor]) => ({ step, title, actor, status: "pending" }));

let approveResolve = null;
async function playInvestigation() {
  const id = "inv_" + Math.random().toString(36).slice(2, 8);
  const inc = { incident_id: "inc_1", service: "payment", metric: "error_rate", ts: iso(simNow), value: 0.35, band: { q10: 0.003, q50: 0.006, q90: 0.011 }, score: 0.97, detected_at: iso(simNow) };
  const plan = PLAN.map((p) => ({ ...p }));
  inv = { investigation_id: id, incident: inc, status: "running", plan, messages: [], started_at: new Date().toISOString(), llm_mode: "rules", decision: null, outcome: null };
  send({ type: "incident", data: inc });
  send({ type: "investigation_started", data: { investigation_id: id, incident: inc, plan, llm_mode: "rules" } });
  const step = async (n, status) => { plan[n - 1].status = status; send({ type: "plan_step", data: { investigation_id: id, step: n, status } }); };
  const msg = async (m) => {
    const full = { investigation_id: id, ts: new Date().toISOString(), model: "règles", latency_ms: 40 + Math.floor(Math.random() * 400), cost_usd: null, ...m };
    inv.messages.push(full); send({ type: "agent_message", data: full }); await sleep(1800);
  };
  await sleep(1200);
  await step(1, "running");
  await msg({ agent: "orchestrator", step: 1, kind: "thought", text: "Le taux d'erreurs de payment est à 35 % alors que la fourchette Timestral va de 0,3 % à 1,1 %." });
  await step(1, "done"); await step(2, "running");
  await msg({ agent: "orchestrator", step: 2, kind: "tool_call", text: "Je compare les 9 services à leur fourchette : payment sort de la bande, checkout suit à 20 %.",
    sql: "SELECT service, avg(value) AS v\nFROM metrics_5m\nWHERE metric = 'error_rate' AND ts >= now() - INTERVAL 15 MINUTE\nGROUP BY service ORDER BY v DESC LIMIT 5",
    rows: [{ service: "payment", v: 0.35 }, { service: "checkout", v: 0.2 }, { service: "cart", v: 0.009 }, { service: "gateway", v: 0.006 }, { service: "auth", v: 0.006 }], latency_ms: 212 });
  await step(2, "done"); await step(3, "running");
  await msg({ agent: "orchestrator", step: 3, kind: "tool_result", text: "Par version : tout l'écart vient de v2.3 (/charge à 35 %), v2.2 reste à 0,6 %.",
    sql: "SELECT version, sum(errors)/sum(requests) AS error_rate, sum(requests) AS n\nFROM requests_5m WHERE service = 'payment' AND ts >= now() - INTERVAL 15 MINUTE\nGROUP BY version",
    rows: [{ version: "v2.3", error_rate: 0.35, n: 1840 }, { version: "v2.2", error_rate: 0.006, n: 920 }], latency_ms: 188 });
  await step(3, "done"); await step(4, "running");
  await msg({ agent: "orchestrator", step: 4, kind: "tool_result", text: "Changement juste avant : déploiement payment v2.3 à 14:00, soit 5 minutes avant la dérive.",
    sql: "SELECT ts, kind, version, detail FROM events WHERE service = 'payment' ORDER BY ts DESC LIMIT 3",
    rows: [{ ts: "2026-12-05 14:00:00", kind: "deploy", version: "v2.3", detail: "Déploiement payment v2.3" }], latency_ms: 94 });
  await step(4, "done"); await step(5, "running");
  const fc = series("payment", "error_rate", 0.1).forecast.map((f) => ({ ts: f.ts, q10: 0.18, q50: 0.34, q90: 0.41 }));
  await msg({ agent: "orchestrator", step: 5, kind: "tool_call", text: "Timestral : sans action, 34 % d'erreurs dans 60 min. Je propose de revenir en v2.2.",
    forecast: { service: "payment", metric: "error_rate", made_at: iso(simNow), model: "Timestral-209M", model_size: "209M", points: fc }, latency_ms: 640 });
  await step(5, "done"); await step(6, "running");
  await msg({ agent: "critic", step: 6, kind: "critique", text: "D'accord : 100 % de l'écart est sur v2.3, et un retour en v2.2 ne touche aucun autre service. Condition : si les erreurs restent > 2 % après 10 min, on redemande.", latency_ms: 530, model: "règles" });
  send({ type: "debate", data: { investigation_id: id, round: 1, verdict: "agree", reason: "100 % de l'écart est sur v2.3." } });
  await step(6, "done"); await step(7, "skipped"); await step(8, "running");
  const decision = {
    action: "rollback", target: { service: "payment", to_version: "v2.2" }, condition: null,
    cause: { service: "payment", dimension: "version", value: "v2.3", change: "Déploiement payment v2.3 à 14:00", summary: "Le déploiement de payment v2.3 casse /charge : 35 % d'erreurs sur 2 machines sur 3." },
    range: { service: "payment", metric: "error_rate", horizon_minutes: 60, if_nothing: { q10: 0.18, q50: 0.34, q90: 0.41 }, unit: "%" },
    impact: { label: "paiements en échec par heure", if_nothing: { q10: 410, q50: 760, q90: 920 }, saved_if_action: { q10: 380, q50: 720, q90: 900 } },
    evidence: [], notify: ["équipe paiement", "support client"], headline: "Revenir à payment v2.2 : v2.3 fait échouer 1 paiement sur 3.", confidence: 0.92,
  };
  inv.decision = decision; inv.outcome = "agreed"; inv.status = "awaiting_approval";
  send({ type: "decision", data: { investigation_id: id, outcome: "agreed", decision } });
  send({ type: "approval_requested", data: { investigation_id: id, mobile_path: `/m/${id}` } });
  await new Promise((r) => (approveResolve = r));
  await step(8, "done");
  send({ type: "approved", data: { investigation_id: id, answer: "yes" } });
  await sleep(600);
  send({ type: "action_executed", data: { investigation_id: id, action: "rollback", sandbox: true, messages: [
    { to: "équipe paiement", text: "Retour en v2.2 lancé sur payment (bac à sable). Merci de bloquer v2.3." },
    { to: "support client", text: "Des paiements ont échoué entre 14:00 et 14:10. Les nouveaux essais passent." } ] } });
  await sleep(5000);
  incident = null; inv.status = "resolved";
  send({ type: "resolved", data: { investigation_id: id, service: "payment", metric: "error_rate" } });
  invList.unshift({ ...inv, messages: undefined, finished_at: new Date().toISOString(), latency_ms: 31000, cost_usd: null, cause_correct: true, trace_url: null });
}

function resetAll() { incident = null; inv = null; approveResolve = null; }

results = {
  backtest: { models: [
    { model: "Timestral-209M", mae: 3.1, coverage_80: 0.81 },
    { model: "Seuil fixe", mae: 8.9, coverage_80: 0.52 },
    { model: "Même heure la veille", mae: 5.4, coverage_80: 0.67 } ] },
  eval: {},
  numbers: [
    { key: "detect", label: "Pannes détectées", value: "3 sur 3", detail: "sur les 3 pannes de démo" },
    { key: "mae", label: "Erreur de prévision", value: "−65 %", detail: "MAE vs seuil fixe" },
    { key: "cause", label: "Cause trouvée", value: "100 %", detail: "cause juste sur 3 enquêtes" },
    { key: "time", label: "Temps jusqu'à la décision", value: "31 s", detail: "contre 25 min d'astreinte manuelle" } ],
};

const json = (res, o, code = 200) => { res.writeHead(code, { "content-type": "application/json" }); res.end(JSON.stringify(o)); };
const body = (req) => new Promise((r) => { let b = ""; req.on("data", (c) => (b += c)); req.on("end", () => { try { r(JSON.parse(b || "{}")); } catch { r({}); } }); });

http.createServer(async (req, res) => {
  const u = new URL(req.url, "http://x");
  const p = u.pathname;
  if (p === "/api/stream") {
    res.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-cache", connection: "keep-alive", "x-accel-buffering": "no" });
    res.write(": hi\n\n"); clients.add(res); req.on("close", () => clients.delete(res)); return;
  }
  if (p === "/api/health") return json(res, { db: "chdb", llm: "rules", forecaster: "Timestral-209M", tracing: "off", sim_now: iso(simNow), public_url: null });
  if (p === "/api/services") return json(res, status());
  if (p === "/api/series") return json(res, series(u.searchParams.get("service"), u.searchParams.get("metric"), Number(u.searchParams.get("hours") || 6)));
  if (p === "/api/results") return json(res, results);
  if (p === "/api/demo/inject" && req.method === "POST") {
    const b = await body(req);
    if (b.scenario === "payment_v23" && !incident) { incident = { service: "payment", since: simNow }; send({ type: "injection", data: { injection_id: "i1", scenario: b.scenario, sim_time: iso(simNow) } }); setTimeout(playInvestigation, 3000); }
    return json(res, { injection_id: "i1", scenario: b.scenario, sim_time: iso(simNow) });
  }
  if (p === "/api/demo/reset" && req.method === "POST") { resetAll(); return json(res, {}); }
  if (p === "/api/investigations") return json(res, invList.concat(inv && inv.status !== "resolved" ? [{ ...inv, messages: undefined }] : []));
  let m = p.match(/^\/api\/investigations\/([^/]+)(\/approve)?$/);
  if (m) {
    if (m[2] && req.method === "POST") { const b = await body(req); if (inv && b.answer === "yes" && approveResolve) { inv.status = "approved"; approveResolve(); approveResolve = null; } return json(res, { status: "approved" }); }
    if (inv && inv.investigation_id === m[1]) return json(res, inv);
    const old = invList.find((i) => i.investigation_id === m[1]); if (old) return json(res, old);
    return json(res, { detail: "not found" }, 404);
  }
  json(res, { detail: "not found" }, 404);
}).listen(8001, () => console.log("fake server on :8001"));
