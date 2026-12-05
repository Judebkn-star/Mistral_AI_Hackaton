# Napkin — Erreurs rencontrées, pièges et corrections

Carnet honnête de tout ce qui a cassé pendant la journée et comment chaque problème a été résolu ou documenté.

---

## 1. ClickHouse Cloud & Fuseau horaire

- **Port 8443 bloqué sur le Wi-Fi de l'école**
  - *Symptôme* : connexion ClickHouse Cloud impossible en HTTPS sur 8443.
  - *Correction* : passage sur le **port 443** (`CLICKHOUSE_PORT=443`) et sélection dynamique de la base `sentinelle` après connexion sur `default`.
- **Décalage horaire `-1 h` (CET vs UTC) sur `ClickHouseStore.insert()`**
  - *Symptôme* : sur un Mac en heure de Paris (UTC+1), toutes les prévisions insérées étaient décalées d'une heure dans le passé (`11:00` au lieu de `12:00`), déclenchant immédiatement 8 services en fausse alerte au démarrage.
  - *Cause* : `clickhouse-connect` convertit les `datetime` Python naïfs en heure locale OS lors de `insert()`, alors que les requêtes SQL utilisaient des littéraux UTC.
  - *Correction* : attachement explicite `tzinfo=timezone.utc` sur tout `datetime` naïf dans `ClickHouseStore.insert()` (`backend/sentinelle/db/store.py`) et parsing UTC strict côté front (`parseTs`).

## 2. Prévision Timestral-209M & Détection

- **Téléchargement des poids bloqué par Xet**
  - *Symptôme* : le téléchargement Hugging Face des 837 Mo de `Timestral-209M` restait figé sur le client Xet derrière proxy.
  - *Correction* : `HF_HUB_DISABLE_XET=1` par défaut dans `TimestralForecaster` et dans la commande de lancement.
- **Repli sur `mock-seasonal` au tout premier démarrage**
  - *Symptôme* : le timeout de chargement (`40 s`) expirait avant la fin du premier téléchargement (62 s), basculant silencieusement le moteur en `mock-seasonal` alors que le cache finissait de se remplir en arrière-plan.
  - *Correction* : une fois les poids en cache, le chargement prend ~2 s ; le badge d'en-tête affiche toujours explicitement `Timestral-209M` ou `mock-seasonal`.
- **Fausses alertes nocturnes sur `error_rate`**
  - *Symptôme* : la nuit à faible trafic, quelques erreurs isolées faisaient bondir la variance binomiale de `error_rate` au-delà de `q90`.
  - *Correction* : ajout d'un plancher de volume dans `detect()` (`min_error_requests=100`, `min_error_count=15`, `backend/sentinelle/db/queries.py`) avec test dédié.
- **Écrasement des tables live lors d'un backtest ou d'une éval**
  - *Symptôme* : `evaluate.py` et `backtest.py` touchaient ClickHouse Cloud si `.env` contenait `CLICKHOUSE_HOST`, et `evaluate.py` rafraîchissait la prévision pile sur `T0` (tick 36 multiple de 6), contaminant la bande avec la panne.
  - *Correction* : isolation forcée sur chDB temporaire dans `evaluate.py` (`CLICKHOUSE_HOST=""`), warm-up ramené à 33 ticks et filtrage des incidents à `ts >= t0`.
- **0 minute d'avance sur les pannes en échelon (limite assumée)**
  - *Constat* : sur la vraie panne Track 2 comme sur nos 3 pannes injectées, le saut d'erreur est brutal ; un seuil fixe calibré alerte sur le même pas de 5 min.
  - *Position* : dit honnêtement dans `docs/RESULTATS.md`, le tableau de bord et le pitch. Le gain mesuré de Timestral est **4 fausses alertes contre 11** (Track 2) et **−29 % de MAE** contre « même heure la veille ».

## 3. Moteur, Scénarios & Tests

- **Ligne résiduelle `spike_after_deploy` après `reset_live()`**
  - *Symptôme* : après un test `spike_after_deploy` corrigé par `scale_up`, `reset_live()` passait `active = 0` sans vider `fixed_by = 'scale_up'`, ce qui laissait le trafic `frontend`/`checkout` multiplié par 3 lors des runs suivants.
  - *Correction* : `TRUNCATE TABLE sentinelle_admin.injections` dans `reset_live()`.
- **Deadlock d'un service dans `active_incidents`**
  - *Symptôme* : lorsqu'un deuxième service détectait une anomalie pendant qu'une enquête tournait déjà, il était inscrit dans `active_incidents` puis ignoré — bloquant définitivement toute future enquête sur ce service.
  - *Correction* : sortie anticipée dans `_new_incident()` avant ajout à `active_incidents` si une enquête est déjà en cours.
- **Flakiness de `test_engine_real.py` dans la suite complète**
  - *Symptôme* : `test_engine_real` expirait par intermittence en suite complète alors qu'il passait seul en 13 s.
  - *Cause* : collision de `CHDB_PATH` entre `test_db.py` et `test_engine_real.py`, fuite des clés `.env` (Langfuse/ClickHouse) dans les tests hors ligne, et saturation de la file SSE non drainée.
  - *Correction* : isolation globale des variables d'environnement dans `backend/tests/conftest.py`, `tmp_path` dédié dans `test_engine_real.py` et drain asynchrone du bus → **32/32 tests verts**.

## 4. Agents, Sécurité & Front

- **Bypass SQL par jointure virgule (`FROM requests_5m, sentinelle_admin.injections`)**
  - *Correction* : durcissement de `guard_sql()` dans `backend/sentinelle/db/store.py` pour inspecter chaque table séparée par virgule.
- **`_fmt(0.0, " min", 0)` qui effaçait le zéro**
  - *Symptôme* : `"0".rstrip("0")` affichait `" min"` au lieu de `"0 min"` sur la tuile KPI 1.
  - *Correction* : ne retirer les zéros finaux que lorsqu'un point décimal est présent.
- **SSE retenu par la compression Next.js (`web/`)**
  - *Symptôme* : le proxy Next.js bufferisait les événements SSE `/api/stream`.
  - *Correction* : `compress: false` dans `web/next.config.ts`.
- **Tunnel `cloudflared` bloqué sur le port 7844 du Wi-Fi de l'école**
  - *Constat* : UDP et TCP sortants sur `7844` sont bloqués par le réseau de l'établissement.
  - *Contournement* : `--protocol http2` dans `scripts/tunnel.sh` (fonctionnel dès qu'on passe sur un partage 4G/5G) ou IP locale directe `PUBLIC_URL=http://<ip-locale>:8000` sur le même Wi-Fi.
- **Score `cause_correct` strict à 2/3 malgré 3/3 bonnes actions**
  - *Constat* : sur `payment_v23`, l'Orchestrateur propose bien `rollback` sur `payment`, mais omet parfois la chaîne exacte `v2.3` dans `cause.value`. Conservé tel quel à **67 % (2/3)** par honnêteté scientifique.
