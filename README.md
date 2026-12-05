# Sentinelle

**L'agent d'astreinte qui voit la panne venir.**

Hackathon « Ahead of Time » (Mistral × ClickHouse), Albert School Paris, 5 décembre 2026 — Piste 2 (*agent d'astreinte*).

> Timestral prévoit chaque service. Quand la réalité sort de la fourchette, trois agents Mistral enquêtent en SQL sur ClickHouse, débattent et proposent un correctif chiffré. Un humain valide (« oui ») sur son téléphone. Langfuse trace chaque étape.

---

## Architecture en bref

1. **Prévision (`Timestral-209M`)** : prévoit les 27 séries (9 services × `rps`, `p95_ms`, `error_rate`) à horizon 1 h avec la fourchette `q10–q90`, sur CPU (chargement 2 s depuis le cache, inférence 1,8 s).
2. **Détection (`backend/sentinelle/db/queries.py`)** : un incident naît après 2 points de 5 min consécutifs hors bande avec un score > 0,5 (avec volume minimum sur `error_rate` pour éviter le bruit nocturne).
3. **Enquête multi-agents (`backend/sentinelle/agents/`)** :
   - **Orchestrateur (`mistral-large-4`)** : suit un plan fixe en 8 étapes et interroge ClickHouse en lecture seule (`run_sql`, `slice_breakdown`, `recent_changes`, `forecast_if_nothing`, `impact_estimate`).
   - **Critique (`mistral-small-latest`)** : contre-vérifie la cause et les chiffres (2 tours au plus).
   - **Juge (`mistral-large-4`)** : tranche uniquement si un désaccord persiste.
4. **Validation humaine (`/m/<id>`)** : QR code vers la page mobile « Oui / Non ». L'action choisie dans le menu fixe (`rollback`, `scale_up`, `do_nothing`) s'exécute dans le bac à sable puis la courbe revient dans la bande (`Résolu`).
5. **Traçabilité (`Langfuse`)** : 1 trace par enquête, 1 span par étape, 1 génération par appel LLM (latence, tokens, coût), masquage PII avant envoi, score `cause_correct` et dataset `sentinelle-incidents`.
   - Projet Langfuse : https://cloud.langfuse.com/project/cmxabd0t3014mad0j7byqu2k0

---

## Lancer la démo

### 1. Installation

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
# Pour les vraies prévisions Timestral-209M (CPU, torch >= 2.4) :
.venv/bin/pip install git+https://github.com/mistralai/timestral.git

cd frontend && npm install && npm run build && cd ..
```

### 2. Configuration (`.env`)

```bash
cp .env.example .env
```

- **Mode réel** : renseignez `MISTRAL_API_KEY`, `CLICKHOUSE_HOST` (port `443`), `CLICKHOUSE_PASSWORD`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`. Ne commitez jamais `.env`.
- **Mode 100 % local sans clé** : laissez les clés vides — tout tourne en local avec chDB embarqué, `mock-seasonal`, agents à règles et traces coupées.

### 3. Démarrage (back + fronts)

```bash
# Uniquement sans ClickHouse Cloud (remplit la base chDB locale avec 4 jours) :
cd backend && ../.venv/bin/python -m sentinelle.db.seed --days 4 && cd ..

# Lancer le back FastAPI (sert l'API + le front compilé frontend/dist sur http://localhost:8000) :
cd backend && HF_HUB_DISABLE_XET=1 ../.venv/bin/python -m uvicorn sentinelle.api.main:app --host 0.0.0.0 --port 8000
```

- **Front principal Next.js (`web/`)** — landing avec scène pixel Mistral & briefing vocal ElevenLabs, salle de contrôle (`/salle`), tableau de bord (`/tableau`), validation téléphone (`/m/<id>`) :

```bash
npm --prefix web install
npm --prefix web run dev   # http://localhost:3000 (redirige /api/* vers http://localhost:8000 ; voir web/README.md)
```

- **Interface compacte embarquée (`frontend/`)** — servie directement par FastAPI sur **http://localhost:8000** (`/` salle de contrôle, `/tableau`, `/m/<id>`).

### 4. Tunnel téléphone (QR code)

```bash
./scripts/tunnel.sh   # cloudflared tunnel --protocol http2 --url http://localhost:8000
```

Copiez l'URL `https://....trycloudflare.com` dans `PUBLIC_URL` du fichier `.env`, puis relancez le serveur.
*(Note : si un Wi-Fi d'école bloque le port 7844 de `cloudflared`, utilisez un partage de connexion 4G/5G ou mettez l'IP locale du poste, ex. `PUBLIC_URL=http://<ip-locale>:8000`, avec le téléphone sur le même réseau.)*

---

## Les 4 modes actifs (zéro boîte noire)

`GET /api/health` renvoie les 4 modes actifs ; la barre supérieure de l'interface les affiche en permanence par des badges (vert = réel, gris = repli local). Aucun mock n'est jamais caché.

| Service | Mode réel (avec `.env`) | Repli local (sans clé) |
|---|---|---|
| Base de données | `ClickHouse Cloud` (port 443) | `chDB` embarqué (`.data/chdb`), même SQL |
| Prévision | `Timestral-209M` (CPU, zéro-shot) | `mock-seasonal` |
| Agents | `Mistral` (`mistral-large-4` + `mistral-small-latest`) | `règles` (mêmes outils, même JSON) |
| Traces | `Langfuse` | `Langfuse off` (sorties stockées dans ClickHouse) |

---

## Les 3 pannes de démo

Déclenchables depuis les boutons de la salle de contrôle ou par `curl` :

```bash
curl -X POST http://localhost:8000/api/demo/inject -H 'content-type: application/json' -d '{"scenario":"payment_v23"}'
# Autres scénarios : cart_slow, spike_after_deploy
# Remise à zéro :   curl -X POST http://localhost:8000/api/demo/reset
# Valider (« oui ») : curl -X POST http://localhost:8000/api/investigations/<id>/approve -H 'content-type: application/json' -d '{"answer":"yes"}'
```

| Scénario | Panne injectée | Action attendue |
|---|---|---|
| `payment_v23` | Déploiement `payment` v2.3 sur 2 hôtes/3 : 35 % d'erreurs sur `/charge`, 20 % sur `checkout` en aval | `rollback` (`payment` → `v2.2`) |
| `cart_slow` | Config `cart` (pool Redis 50 → 5) : latence `p95` × 4 sur `cart`, × 1,5 sur `checkout` | `rollback` (config `cart`) |
| `spike_after_deploy` | Déploiement `frontend` v5.1 puis trafic × 3 sur `frontend` et `checkout` (un rollback ne répare pas) | `scale_up` (`frontend`) |

---

## Chiffres mesurés

Les chiffres affichés dans `/tableau` (`GET /api/results`) proviennent de [docs/RESULTATS.md](docs/RESULTATS.md), [docs/resultats_backtest.json](docs/resultats_backtest.json) et [docs/resultats_eval.json](docs/resultats_eval.json).

### 1. Prévision et détection (`Timestral-209M`, zéro-shot sur CPU)

- **Sur la vraie télémétrie Track 2** (`otel_v2.otel_traces_1m`, 48 séries, vraie panne `payment` à ~39 % d'erreurs sur 4 h) :
  - **Avance sur la panne vs seuil fixe** : **0 min** (panne brutale en échelon : les deux alertent 5 min après T0), mais **4 fausses alertes** pour Timestral contre **11** pour le seuil fixe.
  - **Erreur MAE (horizon 1 h)** : `rps` **0,71** (vs 1,14 seuil fixe et 1,87 même heure la veille) ; durée moyenne **15,1 ms** (vs 40,1 et 17,3) ; couverture `q10–q90` : **86 %**.
  - **Paiements sauvés** : **~47 800** échecs évités si rollback dès l'alerte (prévision 1 h : q50 2 738, q10–q90 : 8–10 045 ; réel 12 046 hors fourchette — limite détaillée dans [docs/RESULTATS.md](docs/RESULTATS.md)).
- **Sur l'historique de démo** (27 séries, 11 pannes `payment_v23`) :
  - **Avance vs seuil fixe** : **0 min** ; **1** fausse alerte pour Timestral contre **2** (seuil fixe) et **6** (même heure la veille).
  - **Erreur MAE** : **−29 %** sur `rps` (`0,43` vs `0,60`) et `p95_ms` (`2,93` vs `4,12`) contre « même heure la veille » ; couverture `q10–q90` : **81 %**.
  - **Paiements `/charge` sauvés dans l'heure** : **~3 145** (médiane ; prévu sans action : q50 **2 278**, fourchette `q10–q90` : **78–3 817**, réel dans la fourchette 11/11).

### 2. Évaluation des agents en mode réel (`evaluate --runs 1`, Mistral Large 4 + Small + Timestral-209M)

| Scénario | Service & action proposés | `cause_correct` strict | Issue | Durée | Coût |
|---|---|---|---|---|---|
| `payment_v23` | `payment` · `rollback` | `false` *(champ version non exact)* | Accord | 39,7 s | 0,0364 $ |
| `cart_slow` | `cart` · `rollback` | `true` | Accord | 71,2 s | 0,0485 $ |
| `spike_after_deploy` | `frontend` · `scale_up` | `true` | Accord | 29,3 s | 0,0364 $ |
| **Moyenne / total** | **3/3 bon service + bonne action** | **2/3 (67 %)** | **3/3 Accord** | **46,7 s** | **0,0404 $** |

---

## Garde-fous & tests

- **Accès SQL lecture seule** : les agents ne lisent que `requests_5m`, `metrics_5m`, `events`, `forecasts`, `anomalies` (jamais `*_history` ni `sentinelle_admin`), avec `LIMIT 200` et timeout 5 s.
- **Masquage PII** : IP, e-mails, clés et identifiants sont masqués avant envoi au LLM et à Langfuse.
- **Tests automatisés (32 tests verts, hors ligne)** :

```bash
cd backend && TIMESTRAL_ENABLED=false ../.venv/bin/pytest -q
```

---

## Documentation et équipe

- [docs/CONTEXTE.md](docs/CONTEXTE.md) : contexte hackathon, architecture détaillée et organisation du dépôt.
- [docs/JOURNAL_DE_BORD.md](docs/JOURNAL_DE_BORD.md) : chronologie réelle de la journée et décisions techniques.
- [docs/NAPKIN.md](docs/NAPKIN.md) : erreurs rencontrées, pièges terrain et corrections appliquées.
- [docs/CONTRATS.md](docs/CONTRATS.md) : contrats API, tables ClickHouse, SSE et plan en 8 étapes.
- [docs/RESULTATS.md](docs/RESULTATS.md) : backtest complet Timestral-209M (vraie télémétrie Track 2 + démo) et limites expliquées.
- [docs/DONNEES.md](docs/DONNEES.md) : schéma et analyse des données.
- [docs/PITCH.md](docs/PITCH.md) : script du pitch de 5 minutes.
- [docs/SPECS.md](docs/SPECS.md) : spécifications produit.

**Équipe** : `aekzer` (capitaine & FastAPI), `Judebkn-star` (front & agents), `nataliamedranosow` (SQL, données & Timestral), `Assokev` (design, pitch & vidéo).
