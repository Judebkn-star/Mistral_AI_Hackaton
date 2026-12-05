# Journal de bord — Samedi 5 décembre 2026

Chronologie réelle de la construction de Sentinelle pendant le hackathon « Ahead of Time » (Mistral AI × ClickHouse, Albert School Paris).

---

## 09h30 – 11h00 · Cadrage et contrats
- Choix de la **Track 2 (agent d'astreinte)** et définition de la boucle complète : prévision Timestral → détection hors fourchette → débat d'agents Mistral sur SQL ClickHouse → accord humain sur téléphone → traces Langfuse.
- Rédaction de [SPECS.md](SPECS.md), [TACHES.md](TACHES.md) et du contrat technique unique [CONTRATS.md](CONTRATS.md) + `backend/sentinelle/models.py` pour permettre aux 4 membres de coder en parallèle sans casser l'intégration.
- Mise en place du principe « zéro clé requise en dev » : chaque service dispose d'un repli honnête affiché dans l'UI.

## 11h00 – 13h00 · Premier socle fonctionnel (back, données, agents, front)
- **Données & SQL** : schéma ClickHouse (`requests_5m`, `metrics_5m`, `events`, `forecasts`, `anomalies`, `agent_outputs`, `investigations`, `backtest_results`), utilisateur lecture seule `sql/01_agent_ro.sql`, générateur déterministe 4 jours (65 664 lignes) et les 3 pannes injectables (`payment_v23`, `cart_slow`, `spike_after_deploy`).
- **Agents Mistral** : Orchestrateur (`mistral-large-4`), Critique (`mistral-small-latest`), Juge (`mistral-large-4`), garde-fou SQL lecture seule, masquage PII, traçage Langfuse OpenTelemetry v5.
- **Moteur & API** : boucle de rejeu ×60 (5 s réelles = 5 min simulées), flux SSE `/api/stream`, exécution bac à sable sur « oui » humain et suivi automatique du retour dans la bande (`resolved`).
- **Front** : première interface React/Vite (`frontend/`) + lancement du front Next.js (`web/`).

## 13h00 – 14h15 · Passage en mode 100 % réel (Timestral-209M, ClickHouse Cloud, Mistral, Langfuse)
- Connexion à **ClickHouse Cloud sur le port 443** (le port 8443 étant bloqué sur le Wi-Fi de l'école).
- Téléchargement et chargement de **Timestral-209M** sur CPU (`HF_HUB_DISABLE_XET=1`) : 2 s depuis le cache, 1,8 s d'inférence pour 27 séries.
- Validation en mode réel des 3 pannes de démo sans repli sur les règles (`payment_v23` → rollback `v2.2` en 24–41 s pour 0,02–0,05 \$, `cart_slow` → rollback config Redis, `spike_after_deploy` → `scale_up`).
- **Vraie télémétrie Track 2** (`otel_v2.otel_traces_1m`, 48 séries, panne réelle `payment` à ~39 % d'erreurs) : backtest Timestral-209M exécuté par Natalia → **4 fausses alertes contre 11** pour le seuil fixe, MAE inférieur sur toutes les métriques, **~47 800** échecs évitables sur 4 h, et test UDF Python Timestral dans chDB (3,4 s sur CPU).

## 14h15 – 15h15 · Intégration de bout en bout, débogage terrain et évaluation réelle
- Premier test navigateur complet du front connecté au vrai back : découverte et correction de 4 bugs critiques en conditions réelles (décalage horaire UTC/CET de `-1 h` sur `ClickHouseStore.insert`, ligne résiduelle `spike_after_deploy` dans `sentinelle_admin.injections`, blocage d'incidents concurrents dans `_new_incident`, formatage de `0 min` dans `build_numbers`).
- Ajout du garde-fou de volume minimum nocturne sur `error_rate` (`min_error_requests=100`, `min_error_count=15`) dans `queries.py` et fermeture de la faille de jointure par virgule dans `guard_sql`.
- Exécution de l'évaluation réelle `evaluate --runs 1` (Mistral Large 4 + Small + Timestral-209M + Langfuse) → [resultats_eval.json](resultats_eval.json) : **3/3** bon service + bonne action, **2/3 (67 %)** au critère strict `cause_correct`, **0,040 \$** et **46,7 s** en moyenne.
- Renforcement du masquage PII avant envoi vers Langfuse et ajout des tests associés (`backend/tests/test_pii_tracing.py`).

## 15h15 – 16h15 · Finition plateforme `web/`, DA Mistral × ClickHouse et revue finale jury
- Finalisation du front Next.js (`web/`) branché sur le vrai back FastAPI (`/api/*` avec `compress: false` pour le SSE temps réel) : identité visuelle Mistral × ClickHouse, scène pixel animée, carte des services, graphique avec bande figée pendant incident + projection `+1 h`, briefing vocal ElevenLabs (« Hear the 3 a.m. call »), validation mobile `/m/<id>` et QR code.
- Relecture complète du dépôt pour le rendu : 0 secret dans Git, suppression des outils d'éditeur locaux, **32/32 tests `pytest` verts**, builds `web/` et `frontend/` validés sans erreur, rédaction de [CONTEXTE.md](CONTEXTE.md), [JOURNAL_DE_BORD.md](JOURNAL_DE_BORD.md), [NAPKIN.md](NAPKIN.md) et mise à jour du [README.md](../README.md).
