# Sentinelle · front web (Next.js)

Landing animée, salle de contrôle (`/salle`), tableau de bord (`/tableau`) et validation sur téléphone (`/m/<id>`).

## Lancer

```bash
npm --prefix web install
npm --prefix web run dev
```

Le front appelle `/api/*`. Next redirige ces appels vers le back FastAPI, sur `SENTINELLE_API` (par défaut `http://localhost:8000`).

Avec le back de `backend/` :

```bash
cd backend && ../.venv/bin/python -m uvicorn sentinelle.api.main:app --port 8000
SENTINELLE_API=http://localhost:8000 npm --prefix web run dev
```

Si le back ne répond pas, le front bascule sur un moteur de démo hors ligne (`src/lib/demo.ts`). Le badge de l'en-tête affiche alors « Démo hors ligne » au lieu de « En direct ».

## Démo avec le téléphone

```bash
npm --prefix web run build && npm --prefix web run start   # port 3000, version de production
scripts/tunnel.sh 3000                                     # tunnel cloudflared vers le port 3000
```

Copiez l'URL `https://….trycloudflare.com` dans `PUBLIC_URL` du `.env`, puis relancez le back. La carte de décision affiche alors un QR code vers `/m/<id>`, et le lien vers la trace Langfuse de l'enquête.

## Points à connaître

- Le contrat suivi est `docs/CONTRATS.md` §7. Le flux SSE `/api/stream` est lu dans `src/lib/store.tsx`.
- `compress: false` dans `next.config.ts` : le gzip de Next retenait les événements SSE par paquets.
- Le back envoie le temps simulé sans fuseau. `parseTs` (dans `src/lib/types.ts`) le lit en UTC.
- `/api/series` ne renvoie la prévision que pour l'heure suivante. Le graphique trace la fourchette là où elle existe, et la prévision à droite du point en direct.
