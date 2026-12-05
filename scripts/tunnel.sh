#!/usr/bin/env bash
# Expose the local app through a Cloudflare quick tunnel, for the phone page.
# Default: port 8000 (FastAPI back + frontend/dist). For the Next.js front: scripts/tunnel.sh 3000
# (Next forwards /api/* to the back, so one tunnel serves the page and the API).
PORT="${1:-8000}"
if ! command -v cloudflared >/dev/null 2>&1; then
  echo "cloudflared est introuvable : brew install cloudflared" >&2
  exit 1
fi
echo "Tunnel vers http://localhost:${PORT}."
echo "Quand l'URL https://....trycloudflare.com s'affiche, copiez-la dans PUBLIC_URL du fichier .env, puis relancez le serveur."
echo "Note : si le réseau bloque le port 7844, passez sur un partage 4G/5G ou mettez PUBLIC_URL=http://<ip-locale>:${PORT} dans .env."
exec cloudflared tunnel --protocol http2 --url "http://localhost:${PORT}"
