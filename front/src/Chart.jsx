import React from "react";

// Courbe en direct : la valeur observée, dans la fourchette de Timestral (q10 à q90).
export default function Chart({ points, unit }) {
  const W = 640, H = 220, P = { l: 44, r: 12, t: 12, b: 22 };
  if (!points.length) return <div className="chart-empty">En attente de données…</div>;

  const all = points.flatMap((p) => [p.observed, p.q10, p.q90]);
  const min = Math.min(...all), max = Math.max(...all);
  const pad = (max - min) * 0.1 || 1;
  const lo = min - pad, hi = max + pad;
  const x = (k) => P.l + (k / (points.length - 1)) * (W - P.l - P.r);
  const y = (v) => P.t + (1 - (v - lo) / (hi - lo)) * (H - P.t - P.b);

  const line = (key) => points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join(" ");
  const band =
    points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.q90).toFixed(1)}`).join(" ") +
    " " +
    [...points].reverse().map((p, i) => `L${x(points.length - 1 - i).toFixed(1)},${y(p.q10).toFixed(1)}`).join(" ") +
    " Z";

  const last = points[points.length - 1];
  const out = last.observed > last.q90 || last.observed < last.q10;
  const ticks = [lo + pad, (lo + hi) / 2, hi - pad];

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label="Valeur observée et fourchette prévue">
      {ticks.map((t, i) => (
        <g key={i}>
          <line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} className="grid" />
          <text x={P.l - 6} y={y(t) + 4} textAnchor="end" className="tick">
            {Math.abs(t) >= 100 ? Math.round(t) : t.toFixed(2)}
          </text>
        </g>
      ))}
      <path d={band} className="band" />
      <path d={line("q50")} className="median" />
      <path d={line("observed")} className={out ? "obs obs-out" : "obs"} />
      <circle cx={x(points.length - 1)} cy={y(last.observed)} r="4" className={out ? "dot dot-out" : "dot"} />
      <text x={W - P.r} y={H - 4} textAnchor="end" className="tick">
        {unit}
      </text>
    </svg>
  );
}
