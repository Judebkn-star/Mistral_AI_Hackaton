# Contrat des agents · Sentinelle

Ce fichier fixe les formats échangés entre les agents (Python), le back (FastAPI) et le front (React). Si un format change, modifiez ce fichier et prévenez l'équipe. Le code de référence est `agents/sentinelle_agents/schemas.py`.

## 1. Incident (entrée de l'enquête)

```json
{
  "incident_id": "inc-001",
  "service": "payment",
  "metric": "errors",
  "observed": 0.42,
  "forecast": { "q10": 0.00, "q50": 0.01, "q90": 0.03 },
  "anomaly_score": 14.2,
  "detected_at": "2026-12-05T12:40:00Z"
}
```

- `metric` : `throughput`, `latency_p95` ou `errors`.
- Le score d'anomalie vient de Timestral (la requête de détection de la personne SQL).

## 2. Décision (sortie finale, JSON fixe)

```json
{
  "incident_id": "inc-001",
  "service": "payment",
  "action": "rollback",
  "action_target": "payment v2.3",
  "forecast_range": { "q10": 0.00, "q50": 0.01, "q90": 0.03, "unit": "ratio d'erreurs" },
  "expected_if_no_action": { "q10": 0.30, "q50": 0.42, "q90": 0.55 },
  "evidence": [
    { "kind": "sql", "summary": "100 % des erreurs sur la version v2.3", "query": "SELECT ..." },
    { "kind": "change", "summary": "Déploiement v2.3 à 12h31, 9 min avant la panne" }
  ],
  "notify": [
    { "team": "paiement", "reason": "Propriétaire du service touché" },
    { "team": "support client", "reason": "Prévenir les clients pendant la panne" }
  ],
  "outcome": "agreement",
  "condition": null,
  "dissent": null,
  "requires_human_yes": true
}
```

- `action` : `rollback`, `add_capacity` ou `do_nothing` (menu fixe).
- `outcome` : `agreement`, `compromise` ou `disagreement` (après passage au Juge).
- `condition` : texte, seulement si `outcome = compromise`. Le « oui » humain est redemandé.
- `dissent` : texte, seulement si le Critique reste en désaccord après le Juge.
- `requires_human_yes` est toujours `true`. Aucune action ne part sans le « oui ».

## 3. Événements en direct (SSE ou WebSocket)

Chaque message est une enveloppe :

```json
{
  "id": 17,
  "ts": "2026-12-05T12:40:03Z",
  "run_id": "run-abc",
  "type": "agent_message",
  "agent": "critic",
  "data": {}
}
```

| `type` | `agent` | `data` |
|---|---|---|
| `run_started` | `system` | `{ "incident": Incident }` |
| `plan` | `orchestrator` | `{ "steps": [{ "n": 1, "actor": "orchestrator", "title": "..." }] }` |
| `step_started` | `orchestrator` | `{ "n": 1 }` |
| `tool_call` | `orchestrator` | `{ "tool": "sql", "input": "SELECT ...", "output": "...", "latency_ms": 120 }` |
| `agent_message` | `orchestrator`, `critic`, `judge` | `{ "text": "...", "verdict": "agree/compromise/disagree" (Critique), "latency_ms": 900, "cost_usd": 0.004, "model": "..." }` |
| `debate_round` | `system` | `{ "round": 1, "max_rounds": 2 }` |
| `decision` | `system` | `{ "decision": Decision }` |
| `human_requested` | `system` | `{ "summary": "une ligne", "approve_url": "..." }` |
| `human_approved` | `human` | `{ "approved": true }` |
| `run_finished` | `system` | `{ "trace_url": "...", "total_latency_ms": 0, "total_cost_usd": 0.0 }` |

Le plan liste chaque étape et son acteur : `orchestrator`, `critic`, `judge` ou `human`.

## 4. Points d'entrée du back (FastAPI)

Proposition, à valider avec la personne FastAPI :

- `POST /incidents/inject` avec `{ "scenario": "payment_v23" | "cart_slow" | "traffic_spike" }`.
- `GET /runs/{run_id}/events` : flux SSE des événements ci-dessus.
- `GET /runs/{run_id}` : décision, trace et coûts.
- `POST /runs/{run_id}/approve` : le « oui » humain, qui agit seulement dans le bac à sable.
- `GET /series/{service}/{metric}` : points de la courbe `[{ "ts", "observed", "q10", "q50", "q90" }]`. Le front utilise une série factice tant que ce point n'existe pas.
