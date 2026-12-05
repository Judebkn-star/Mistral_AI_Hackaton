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

Agents (Python), sans clés, avec les faux scénarios :

```bash
cd agents
pip install -e ".[dev]"
python -m sentinelle_agents.cli --stub traffic_spike   # ou payment_v23, cart_slow
pytest
```

Front (React), en maquette :

```bash
cd front
npm install
npm run dev            # http://localhost:5173
VITE_API=1 npm run dev # contre le back FastAPI sur le port 8000
```

Le format des échanges est dans [docs/CONTRAT.md](docs/CONTRAT.md).
