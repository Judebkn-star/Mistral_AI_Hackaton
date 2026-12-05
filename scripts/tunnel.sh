#!/usr/bin/env bash
# Expose the local app (port 8000) through a Cloudflare quick tunnel, for the phone page.
if ! command -v cloudflared >/dev/null 2>&1; then
  echo "cloudflared est introuvable : brew install cloudflared" >&2
  exit 1
fi
echo "Quand l'URL https://....trycloudflare.com s'affiche, copiez-la dans PUBLIC_URL du fichier .env, puis relancez le serveur."
exec cloudflared tunnel --url http://localhost:8000
