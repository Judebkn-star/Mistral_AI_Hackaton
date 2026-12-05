# Données : schéma et durée de la télémétrie

Mesuré le 5 décembre 2026 sur ClickHouse Cloud, base `sentinelle`. Contrat des tables : [CONTRATS.md](https://github.com/Judebkn-star/Mistral_AI_Hackaton/blob/claude/sentinelle-app/docs/CONTRATS.md) §3.

## Source rejouée : `sentinelle.requests_5m_history`

| Colonne | Type |
|---|---|
| ts | DateTime |
| service, endpoint, version, region, host | LowCardinality(String) |
| requests, errors | UInt32 |
| p95_ms | Float32 |

Une ligne = un service, un endpoint, une version, une région et un hôte, par tranche de 5 minutes.

## Durée et volume

| | |
|---|---|
| Début | 2026-12-01 12:00:00 |
| Fin | 2026-12-05 11:55:00 |
| Durée | 95 h 55 min, soit 4 jours (pas de 5 min) |
| Lignes | 65 664 |
| Requêtes (somme) | 57 620 865 |
| Erreurs (somme) | 268 805 (0,47 %) |
| Services | 9 |
| Endpoints | 16 |
| Versions | 9 : v1.1, v1.3, v1.6, v1.8, v2.0, v2.2, v3.4, v4.1, v5.0 |
| Régions | 2 : us-east, eu-west |
| Hôtes | 27 |

## Par service

| Service | Lignes | Requêtes | Taux d'erreur | p95 moyen (ms) |
|---|---|---|---|---|
| ad | 6 912 | 3 646 357 | 1,19 % | 71 |
| cart | 6 912 | 6 665 366 | 0,33 % | 61 |
| checkout | 3 456 | 2 100 939 | 0,62 % | 262 |
| currency | 6 912 | 5 892 638 | 0,20 % | 41 |
| frontend | 10 368 | 14 993 440 | 0,43 % | 120 |
| payment | 6 912 | 2 016 655 | 0,54 % | 307 |
| product-catalog | 10 368 | 13 794 672 | 0,22 % | 90 |
| recommendation | 6 912 | 5 776 215 | 0,89 % | 210 |
| shipping | 6 912 | 2 734 583 | 0,81 % | 187 |

## Changements : `sentinelle.events_history` (8 lignes)

Colonnes : ts DateTime, service, kind, version, detail.

| ts | Service | Type | Version |
|---|---|---|---|
| 2026-12-02 01:55 | payment | config | |
| 2026-12-02 10:45 | shipping | config | |
| 2026-12-02 15:15 | currency | deploy | v1.3 |
| 2026-12-03 03:30 | ad | config | |
| 2026-12-03 21:40 | product-catalog | config | |
| 2026-12-04 08:40 | ad | config | |
| 2026-12-04 14:35 | product-catalog | config | |
| 2026-12-05 00:30 | frontend | config | |

## Séries à prévoir

Vue `sentinelle.metrics_5m` (ts, service, metric, value), toutes les 5 minutes, par service :

| metric | Calcul |
|---|---|
| rps | somme des requêtes / 300 |
| error_rate | somme des erreurs / somme des requêtes (fraction) |
| p95_ms | p95 pondéré par les requêtes |

9 services × 3 mesures = 27 séries, 1 152 points chacune (4 jours à 5 min).

## Points à savoir

- **Origine non confirmée.** Ces 65 664 lignes sont probablement générées (mode dev du contrat). La vraie télémétrie de la track 2 est `otel_v2.otel_traces_1m` sur le serveur public `demo` (16 services, du 2026-10-22 au 2026-10-24, pas d une minute, sans version ni hôte) : voir [RESULTATS.md](RESULTATS.md).
- **Pas de panne dans l'historique.** Les 8 changements sont sans effet visible ; les pannes (`payment_v23`, `cart_slow`, `spike_after_deploy`) sont injectées au rejeu.
- **Fenêtre jamais vue pour le backtest :** à choisir en fin d'historique (par exemple le dernier jour, 2026-12-04 12:00 → 2026-12-05 11:55), après avoir fixé le contexte d'entraînement.
- **Tables du direct** (`requests_5m`, `events`) : vides jusqu'au démarrage du rejeu.

## Vraie télémétrie de la track 2

Source (lecture seule) : `otel_v2.otel_traces_1m` sur le serveur public `demo` (`sql-clickhouse.clickhouse.com`, utilisateur `demo`, sans mot de passe). Colonnes lues par `sql/02_load_real.py` : `Timestamp`, `ServiceName`, `count` (requêtes par minute), `StatusCode` (`'Error'` pour une erreur), `avg__Duration` (état d'agrégat, lu avec `avgMerge`) et `max__Duration` (durées en nanosecondes). Pas de version, d'hôte, d'endpoint ni de p95. 16 services, du 2026-10-22 02:30 au 2026-10-24 02:30. Colonnes déduites du script de chargement, non relues sur le serveur. Attention : la copie commence 2 h plus tôt que la source lue par `sql/chiffres_reels.py` (00:30 contre 02:30), probablement un décalage de fuseau horaire au chargement. À vérifier avant d'utiliser `otel_real_5m` pour une plage horaire précise.

Copie chez nous, au pas de 5 minutes : `sentinelle.otel_real_5m` (créée par `sql/02_load_real.py`, 9 360 lignes mesurées le 5 décembre 2026, du 2026-10-22 00:30 au 2026-10-24 00:30 dans la copie).

| Colonne | Type |
|---|---|
| ts | DateTime |
| service | LowCardinality(String) |
| requests, errors | UInt64 |
| avg_ms, max_ms | Float64 |

Vraie panne : `payment` à environ 39 % d'erreurs, du 2026-10-22 23:30 au 2026-10-23 03:30 (voir [RESULTATS.md](RESULTATS.md)).
