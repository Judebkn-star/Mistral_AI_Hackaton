# Contrats techniques de Sentinelle

Ce fichier fixe les interfaces entre les parties. Les décisions produit sont dans [SPECS.md](SPECS.md). Les modèles partagés sont dans `backend/sentinelle/models.py`, et la configuration dans `backend/sentinelle/config.py`. Seul l'intégrateur modifie ces 3 fichiers.

## 1. Modes : tout tourne sans clé, et l'UI dit toujours ce qui est réel

| Service | Avec clé (`.env`) | Sans clé (dev) |
|---|---|---|
| ClickHouse | ClickHouse Cloud | chDB embarqué dans `.data/chdb`, même dialecte SQL |
| Mistral | agents LLM (Large : Orchestrateur, Juge ; Small : Critique) | agents à règles, mêmes outils, même JSON, mode `rules` |
| Timestral | `TimestralForecaster` (209M ; 5M pour aller vite) | `mock-seasonal`, affiché comme tel |
| Langfuse | 1 trace par enquête, scores, dataset | `off` ; les sorties d'agents restent dans ClickHouse |

`GET /api/health` renvoie les 4 modes. L'UI les montre en badges. Aucun mode n'est caché.

## 2. Arborescence et propriétaires

| Dossier | Propriétaire |
|---|---|
| `backend/sentinelle/db/`, `backend/sentinelle/forecast/`, `sql/` | données |
| `backend/sentinelle/agents/` | agents |
| `backend/sentinelle/engine/`, `backend/sentinelle/api/`, `scripts/`, `Makefile` | back |
| `frontend/` | front |
| `models.py`, `config.py`, `docs/CONTRATS.md`, `backend/requirements.txt` | intégrateur |

Imports depuis `backend/` : `from sentinelle.models import Incident`. Commande type : `cd backend && ../.venv/bin/python -m sentinelle.db.seed`.

## 3. Tables ClickHouse

DDL dans `backend/sentinelle/db/schema.sql`, idempotent (`CREATE ... IF NOT EXISTS`).

Base `sentinelle` :

| Table | Colonnes | Rôle |
|---|---|---|
| `requests_5m_history` | ts DateTime, service, endpoint, version, region, host (LowCardinality(String)), requests UInt32, errors UInt32, p95_ms Float32 | Source rejouée. Dev : générée. Réel : non mappée (la vraie télémétrie n a ni version ni hôte), voir `sql/02_load_real.py` et `docs/DONNEES.md`. |
| `events_history` | ts DateTime, service, kind ('deploy','config','rollback','scale'), version String, detail String (français) | Changements de la source. |
| `requests_5m` | même schéma que `requests_5m_history` | Le « direct » : rempli seau par seau par le rejeu, pannes appliquées. |
| `events` | même schéma que `events_history` | Changements du « direct ». |
| `metrics_5m` | VUE : ts, service, metric, value | rps = sum(requests)/300 ; error_rate = sum(errors)/sum(requests) (fraction) ; p95_ms = avgWeighted(p95_ms, requests). |
| `forecasts` | made_at DateTime, ts DateTime, step UInt16, service, metric, q10, q50, q90 Float64, model, model_size | Chaque prévision, avec son heure et la taille du modèle. |
| `anomalies` | detected_at, ts, service, metric, value, q10, q50, q90, score | Sorties de la détection. |
| `agent_outputs` | investigation_id, ts DateTime64(3), agent, step UInt8, kind, text, payload String (JSON), model, latency_ms UInt32, cost_usd Nullable(Float64), input_tokens UInt32, output_tokens UInt32 | Chaque sortie d'agent. |
| `investigations` | investigation_id, started_at, finished_at, service, metric, outcome, action, decision String (JSON), approved Nullable(UInt8), cost_usd Nullable(Float64), latency_ms UInt32, llm_mode, trace_url, cause_correct Nullable(UInt8) | Une ligne par enquête. |
| `backtest_results` | run_at, window_start, window_end, model, service, metric, mae Float64, coverage_80 Float64, n UInt32 | Backtest sur la fenêtre jamais vue. |

Base `sentinelle_admin` : table `injections` (injection_id, started_at, scenario, active UInt8, fixed_by String, truth String JSON).

**Accès des agents :** lecture seule, uniquement `requests_5m`, `metrics_5m`, `events`, `forecasts`, `anomalies`. Jamais `*_history` (c'est le futur), jamais `sentinelle_admin` (c'est la réponse). En chDB, un garde-fou applique la même règle (SELECT seul, liste de tables, LIMIT, 5 s).

## 4. Les 3 pannes du bouton de démo

Code : `backend/sentinelle/db/scenarios.py`. T0 = heure simulée du clic. Aucune réponse n'est écrite dans les agents.

| Scénario | Ce qui change dans les données | Vérité | Ce qui répare |
|---|---|---|---|
| `payment_v23` | Event (T0, payment, deploy, v2.3, « Déploiement payment v2.3 »). Dès T0, 2 hôtes sur 3 de payment passent en v2.3 ; sur v2.3, errors = 35 % des requêtes de `/charge`. Effet en aval : erreurs de checkout à 20 %. | payment, version, v2.3, `rollback` | `rollback` : retour en v2.2, event `rollback`. |
| `cart_slow` | Event (T0, cart, config, '', « Config cart : pool Redis 50 → 5 »). p95 de cart × 4 sur tous les hôtes ; p95 de checkout × 1,5. | cart, config, `rollback` | `rollback` de la config. |
| `spike_after_deploy` | Event (T0, frontend, deploy, v5.1). 2 hôtes sur 3 en v5.1. À T0 + 5 min, trafic × 3 sur frontend et checkout, sans event. p95 de frontend × 2,5 et erreurs × 2 sur les deux versions. | frontend, traffic, `scale_up` | `scale_up` : p95 et erreurs normales, le trafic reste × 3. Un `rollback` ne répare pas. |

## 5. Le moteur (back)

Horloge simulée : départ = début de l'historique + 2 jours de contexte. Chaque tick (5 s réelles) avance de 5 minutes : rejeu × 60. Au démarrage, `scenarios.reset_live` copie l'historique avant le départ dans les tables du direct, puis une première prévision tourne.

À chaque tick :
1. Rejeu : exécuter `scenarios.tick_statements(bucket, actives)` (copie du seau, pannes appliquées).
2. Tous les 6 ticks : `forecast.refresh_forecasts(...)`.
3. Détection : `queries.detect(...)`. Un incident naît après 2 points de suite hors bande, avec un score > 0,5. Un seul incident actif par service. Les anomalies vont dans `anomalies`.
4. Émettre `tick`.

Nouvel incident : lancer `agents.pipeline.run_investigation` en tâche asyncio, une enquête à la fois.
« Oui » humain : `scenarios.apply_action(...)` dans le bac à sable. Émettre `approved` et `action_executed` (messages simulés aux équipes), puis `resolved` quand la mesure revient dans la bande. « Non » : statut `rejected`. Le service redevient libre quand la mesure revient dans la bande, ou dès la prochaine injection.
Fin de l'historique : reprise au départ.

## 6. L'enquête (agents)

Plan affiché, toujours le même :

| Étape | Titre | Acteur |
|---|---|---|
| 1 | Trouver la mesure hors fourchette | orchestrator |
| 2 | Trouver le service touché | orchestrator |
| 3 | Découper par version, région, endpoint et machine | orchestrator |
| 4 | Chercher un changement juste avant | orchestrator |
| 5 | Proposer une action du menu, avec la fourchette de Timestral | orchestrator |
| 6 | Contre-vérifier avec les chiffres (2 tours au plus) | critic |
| 7 | Trancher le désaccord (seulement s'il reste) | judge |
| 8 | Valider sur le téléphone | human |

Outils (`agents/tools.py`), les mêmes pour le mode LLM et le mode règles. Chaque appel renvoie `{sql, rows, summary}`, et l'UI montre le SQL :
- `run_sql(query)` : SELECT seul, tables autorisées, LIMIT 200, 5 s au plus.
- `slice_breakdown(service, metric, dimension, since)` : la fenêtre de l'incident contre l'heure d'avant, par `version`, `region`, `endpoint` ou `host`.
- `recent_changes(before, minutes=90, service=None)` : lit `events`.
- `forecast_if_nothing(service, metric, horizon_minutes=60)` : Timestral sur le contexte jusqu'à maintenant, fourchette à l'horizon.
- `impact_estimate(service)` : requêtes (ou paiements) en échec par heure si on ne fait rien, en q10, q50 et q90.

Débat : l'Orchestrateur propose une `Decision`. Le Critique répond par un `CritiqueVerdict` chiffré. En cas de désaccord, l'Orchestrateur révise, 2 tours au plus. Issues : `agreed`, `compromise` (avec `Decision.condition`) ou `judge` (le Juge rend la `Decision` finale).

Mistral : sortie JSON validée par les modèles Pydantic, avec un nouvel essai si le JSON est invalide. Le texte envoyé au LLM a ses IP, e-mails et identifiants masqués.
Langfuse : 1 trace par enquête, 1 span par étape, 1 generation par appel LLM (usage et coût), score `cause_correct`.
Mode règles : même enchaînement, avec des pauses de 0,6 s entre messages pour que l'UI reste lisible.

```python
@dataclass
class InvestigationContext:
    store: Store                 # lecture-écriture (moteur)
    ro_store: Store              # lecture seule (agents)
    forecaster: Forecaster
    settings: Settings
    sim_now: Callable[[], datetime]
    emit: Callable[[Event], Awaitable[None]]

async def run_investigation(incident: Incident, ctx: InvestigationContext) -> InvestigationSummary
def cause_correct(decision: Decision, truth: dict) -> bool   # agents/evaluate.py
```

La pipeline émet `investigation_started`, `plan_step`, `agent_message`, `debate`, `decision` et `approval_requested`. Elle écrit `agent_outputs` et `investigations`.

## 7. API (back), port 8000

| Route | Réponse |
|---|---|
| `GET /api/health` | `{db, llm, forecaster, tracing, sim_now, public_url, agent_db}` (`agent_db` : `agent` ou `guarded` si la connexion de l'agent a échoué) |
| `GET /api/services` | `[{service, status: "ok"/"incident", metrics: {rps, p95_ms, error_rate}}]` |
| `GET /api/series?service=&metric=&hours=6` | `{service, metric, unit, model, points: [{ts, value}], forecast: [{ts, q10, q50, q90}]}` |
| `POST /api/demo/inject` `{scenario}` | `{injection_id, scenario, sim_time}` |
| `POST /api/demo/reset` | `{}` |
| `GET /api/investigations` | liste d'`InvestigationSummary` sans `messages` |
| `GET /api/investigations/{id}` | `InvestigationSummary` complet |
| `POST /api/investigations/{id}/approve` `{answer: "yes"/"no"}` | `{status}` |
| `GET /api/results` | `{backtest, eval, numbers: [{key, label, value, detail}]}`, lu dans `docs/resultats_backtest.json` et `docs/resultats_eval.json` |
| `GET /api/stream` | SSE, une ligne `data: <Event JSON>` par événement |

Événements SSE (`Event.type` → `Event.data`) :

| type | data |
|---|---|
| `tick` | `{sim_now, points: [{service, metric, ts, value, q10, q50, q90, out}]}` |
| `forecast` | `{made_at, model, model_size, series: [{service, metric, points: [{ts, q10, q50, q90}]}]}` |
| `injection` | `{injection_id, scenario, sim_time}` |
| `incident` | `Incident` |
| `investigation_started` | `{investigation_id, incident, plan, llm_mode}` |
| `plan_step` | `{investigation_id, step, status}` |
| `agent_message` | `AgentMessage` |
| `debate` | `{investigation_id, round, verdict, reason}` |
| `decision` | `{investigation_id, outcome, decision}` |
| `approval_requested` | `{investigation_id, mobile_path: "/m/<id>"}` |
| `approved` | `{investigation_id, answer}` |
| `action_executed` | `{investigation_id, action, sandbox: true, messages: [{to, text}]}` |
| `resolved` | `{investigation_id, service, metric}` |
| `reset` | `{sim_start}` : le temps simulé repart en arrière (remise à zéro, ou fin de l'historique). Le front vide ses séries et son enquête, puis recharge `/api/series`. |

FastAPI sert aussi `frontend/dist` sur `/`, avec un retour vers `index.html` pour les routes du front.

## 8. Front

Vite + React + TypeScript dans `frontend/`. Routes : `/` salle de contrôle, `/tableau` tableau de bord, `/m/:id` page mobile. En dev, Vite tourne sur 5173 avec un proxy `/api` vers 8000.

Look « salle de contrôle de nuit » : fond `#0b1020`, surfaces `#121a33`, texte `#e8ecf8`, or `#d4a63a` (agents, accents), rouge `#ff4d5e` (pannes seulement), vert `#3ccf91` (résolu). La bande de prévision est en or translucide.

## 9. Règles communes

- Noms de code en anglais. Tout texte visible en français.
- Python : `/home/user/sentinelle-app/.venv`. Une nouvelle dépendance s'ajoute à `backend/requirements.txt` (signale-la dans ton rapport).
- Aucune clé dans le code. Aucune commande git : l'intégrateur commite.
- Modifie seulement ton dossier. Un besoin hors de ton dossier va dans ton rapport final.
- Tests : `backend/tests/test_<module>.py`, lancés par `cd backend && ../.venv/bin/pytest -q`.
- Rapport final de 25 lignes au plus : fichiers créés, comment tester, ce qui manque, besoins hors de ton dossier.
