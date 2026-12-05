import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Le back FastAPI tourne sur le port 8000. Le proxy évite les soucis de CORS,
// et le tunnel cloudflared n'expose ainsi qu'un seul port.
export default defineConfig({
  plugins: [react()],
  server: {
    allowedHosts: true,
    proxy: { "/api": { target: "http://localhost:8000", rewrite: (p) => p.replace(/^\/api/, "") } },
  },
});
