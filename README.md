# Sentinelle

L'agent d'astreinte qui voit la panne venir.

Hackathon « Ahead of Time » (Mistral × ClickHouse), Paris, 5 décembre 2026. Track 2 : l'agent d'astreinte.

Timestral prévoit chaque service. Quand la réalité sort de la fourchette, des agents enquêtent, débattent et proposent un correctif chiffré. Un humain valide sur son téléphone. Langfuse trace tout.

> Timestral voit venir. Les agents débattent. L'humain décide.

## Pour l'équipe

- [docs/SPECS.md](docs/SPECS.md) : toutes les décisions.
- [docs/TACHES.md](docs/TACHES.md) : les jalons et qui fait quoi.
- Les issues : une par rôle. Assignez-vous la vôtre et cochez vos tâches.

## Stack

- Prévision : Timestral, en local sur CPU, appelé depuis ClickHouse.
- Agents : Mistral Large 4 (Orchestrateur, Juge) et Mistral Small (Critique).
- Données : ClickHouse.
- Traces et évaluation : Langfuse.
- App : React et FastAPI.

## Clés API

1. Copiez `.env.example` en `.env`.
2. Remplissez vos clés.
3. Ne commitez jamais `.env`. Ce dépôt est public, et il part au jury.

## Lancer en local

Back FastAPI (moteur, ClickHouse, Timestral, agents Mistral, flux SSE), Python 3.10 ou plus :

```bash
make install   # crée .venv et installe backend/requirements.txt
make test
cd backend && ../.venv/bin/python -m uvicorn sentinelle.api.main:app --port 8000
```

Sans clé, le back tourne en mode secours : chDB embarqué, agents à règles, prévision saisonnière. L'interface affiche le mode actif.

Front web (Next.js), dans un second terminal :

```bash
npm --prefix web install
npm --prefix web run dev   # http://localhost:3000
```

Le front lit le back sur `SENTINELLE_API` (par défaut `http://localhost:8000`). Sans back, il bascule en démo hors ligne. Détails dans [web/README.md](web/README.md).

Le format des échanges est dans [docs/CONTRATS.md](docs/CONTRATS.md).
