import type { NextConfig } from "next";

// En dev, /api part vers le back FastAPI (port 8000). Sans back, le front bascule en démo hors ligne.
const API = process.env.SENTINELLE_API ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  // Le gzip de Next retient les événements SSE de /api/stream par paquets : on le coupe.
  compress: false,
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API}/api/:path*` }];
  },
};

export default nextConfig;
