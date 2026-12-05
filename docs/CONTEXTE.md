# Contexte — Sentinelle

## Le hackathon

- **Événement** : Hackathon « Ahead of Time » (Mistral AI × ClickHouse), Albert School Paris, samedi 5 décembre 2026.
- **Piste** : Track 2 — *Agent d'astreinte* (prévision de séries temporelles + enquête multi-agents + supervision humaine).
- **Livrables** : dépôt GitHub public, courte vidéo de démo, lien du projet Langfuse (https://cloud.langfuse.com/project/cmxabd0t3014mad0j7byqu2k0).

## Le problème

À 3 heures du matin, un service de paiement commence à échouer après un déploiement ou un changement de configuration. Les seuils fixes classiques posent deux problèmes inverses :
- trop sensibles, ils noient l'équipe d'astreinte sous les fausses alertes (surtout la nuit à faible trafic) ;
- trop lâches, ils préviennent quand les clients constatent déjà la panne.

Même une fois l'alerte déclenchée, l'ingénieur d'astreinte perd 15 à 40 minutes à croiser métriques, versions, hôtes et déploiements récents avant d'oser lancer un rollback.

## La réponse : Sentinelle

> **Timestral voit venir. Les agents Mistral débattent. L'humain décide.**

Sentinelle relie en une seule boucle vérifiable quatre briques :

1. **Prévision continue (`Timestral-209M`, zéro-shot sur CPU)** : prévoit les 27 séries de la boutique en ligne (9 services × `rps`, `p95_ms`, `error_rate`) à horizon 1 heure avec une fourchette `q10–q90` rafraîchie toutes les 30 minutes simulées (chargement 2 s depuis le cache, inférence 1,8 s sur CPU).
2. **Détection calibrée (`ClickHouse Cloud` + `queries.py`)** : ouvre un incident après 2 points de 5 minutes consécutifs hors bande (`score > 0,5`) avec garde-fou de volume minimum sur `error_rate` (`>= 100` requêtes et `>= 15` erreurs) pour éliminer le bruit nocturne.
3. **Enquête contradictoire multi-agents (`Mistral Large 4` + `Mistral Small`)** :
   - **Orchestrateur (`mistral-large-4`)** : suit un plan fixe en 8 étapes et interroge ClickHouse en **lecture seule** (`run_sql`, `slice_breakdown`, `recent_changes`, `forecast_if_nothing`, `impact_estimate`).
   - **Critique (`mistral-small-latest`)** : contre-vérifie chaque affirmation avec les chiffres SQL (2 tours au plus).
   - **Juge (`mistral-large-4`)** : tranche uniquement si un désaccord persiste.
4. **Validation humaine & traçabilité (`Mobile /m/<id>` + `Langfuse`)** : un humain reçoit un résumé d'une ligne avec la fourchette chiffrée et tranche par « Oui » ou « Non » sur son téléphone. L'action issue d'un menu fixe (`rollback`, `scale_up`, `do_nothing`) s'exécute dans le bac à sable. Chaque étape, requête et coût est tracé dans Langfuse après masquage PII.

## Principes techniques non négociables

- **Zéro boîte noire** : chaque service externe a un repli local (`chDB`, `mock-seasonal`, agents à règles, traces coupées). L'interface affiche toujours le mode actif (`GET /api/health`) et ne cache jamais un mock.
- **Accès SQL lecture seule strict** : les agents lisent uniquement `requests_5m`, `metrics_5m`, `events`, `forecasts` et `anomalies` (`LIMIT 200`, timeout `5 s`, jamais `*_history` ni `sentinelle_admin`, jointures par virgule filtrées).
- **Preuve avant affirmation** : tous les chiffres présentés viennent de mesures reproductibles ([RESULTATS.md](RESULTATS.md), [resultats_backtest.json](resultats_backtest.json), [resultats_eval.json](resultats_eval.json)). Les limites et ratés sont documentés ouvertement.

## Organisation du dépôt

```text
.
├── backend/                  # API FastAPI, moteur de rejeu SSE, ClickHouse/chDB, Timestral, agents Mistral
│   ├── sentinelle/
│   │   ├── api/              # Routes REST + SSE /api/stream + /api/results
│   │   ├── agents/           # Orchestrateur, Critique, Juge, outils SQL, PII, Langfuse, evaluate.py
│   │   ├── db/               # Store ClickHouse Cloud / chDB, schéma, seed, scénarios, détection
│   │   ├── engine/           # Boucle de rejeu x60, bus SSE, exécution bac à sable
│   │   └── forecast/         # Timestral-209M, baselines, backtest, refresh
│   └── tests/                # 32 tests automatisés hors ligne (pytest)
├── web/                      # Front principal Next.js (DA Mistral × ClickHouse, 3D, briefing vocal ElevenLabs)
├── frontend/                 # Front léger React/Vite servi directement par FastAPI sur :8000
├── sql/                      # Scripts SQL & Python sur la vraie télémétrie Track 2 et UDF Timestral chDB
├── scripts/                  # Tunnel cloudflared pour la validation téléphone
├── docs/                     # Documentation projet, contrats, mesures, journal de bord et napkin
├── Makefile                  # Commandes install, seed, dev, demo, tunnel, test, backtest, eval
└── README.md                 # Point d'entrée jury
```

## Équipe

| Membre (GitHub) | Rôle principal |
|---|---|
| `aekzer` | Capitaine, intégration, API FastAPI & moteur temps réel |
| `Judebkn-star` | Front web, agents Python Mistral & Langfuse |
| `nataliamedranosow` | SQL ClickHouse, vraie télémétrie Track 2, Timestral & backtest |
| `Assokev` | Direction artistique Mistral × ClickHouse, pitch & vidéo de démo |
