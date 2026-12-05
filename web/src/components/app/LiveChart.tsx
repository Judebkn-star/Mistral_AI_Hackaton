"use client";

import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { fmtValue, type Metric, type SeriesPoint } from "@/lib/types";

// La mesure en direct dans la fourchette de Timestral (q10 à q90). Une seule série : pas de boîte de légende,
// mais une légende de lecture sous la courbe. Survol : réticule et infobulle.
const H = 280;
const P = { l: 58, r: 16, t: 16, b: 28 };
const hhmm = (ts: string) => new Date(ts).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", timeZone: "UTC" });

export default function LiveChart({ points, metric }: { points: SeriesPoint[]; metric: Metric }) {
  const wrap = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(720);
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    if (!wrap.current) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(320, e.contentRect.width)));
    ro.observe(wrap.current);
    return () => ro.disconnect();
  }, [points.length >= 2]); // l'élément observé change quand les données arrivent

  if (points.length < 2) {
    return (
      <div ref={wrap} className="grid h-[280px] place-items-center text-muted">
        En attente des données…
      </div>
    );
  }

  const vals = points.flatMap((p) => [p.value, p.q10, p.q90]);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = (hi - lo) * 0.12 || 1;
  lo = Math.max(0, lo - pad);
  hi += pad;
  const x = (i: number) => P.l + (i / (points.length - 1)) * (w - P.l - P.r);
  const y = (v: number) => P.t + (1 - (v - lo) / (hi - lo)) * (H - P.t - P.b);
  const line = (k: "value" | "q50") => points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[k]).toFixed(1)}`).join("");
  const band =
    points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.q90).toFixed(1)}`).join("") +
    [...points].reverse().map((p, j) => `L${x(points.length - 1 - j).toFixed(1)},${y(p.q10).toFixed(1)}`).join("") +
    "Z";
  const ticks = [0, 0.5, 1].map((f) => lo + pad * 0.5 + f * (hi - lo - pad));
  const last = points[points.length - 1];
  const hp = hover != null ? points[hover] : null;

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * w;
    const i = Math.round(((px - P.l) / (w - P.l - P.r)) * (points.length - 1));
    setHover(Math.max(0, Math.min(points.length - 1, i)));
  };

  return (
    <div ref={wrap} className="relative">
      <svg
        viewBox={`0 0 ${w} ${H}`}
        width="100%"
        height={H}
        className="block touch-none"
        role="img"
        aria-label={`Mesure ${metric} et fourchette prévue par Timestral`}
        onPointerMove={onMove}
        onPointerLeave={() => setHover(null)}
      >
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={P.l} x2={w - P.r} y1={y(t)} y2={y(t)} stroke="var(--line)" />
            <text x={P.l - 10} y={y(t) + 4} textAnchor="end" className="fill-[var(--muted)] text-[11px] tabular-nums">
              {fmtValue(metric, t)}
            </text>
          </g>
        ))}
        {points.map((p, i) =>
          i % 12 === 0 ? (
            <text key={p.ts} x={x(i)} y={H - 8} textAnchor="middle" className="fill-[var(--muted)] text-[11px] tabular-nums">
              {hhmm(p.ts)}
            </text>
          ) : null,
        )}
        <path d={band} fill="var(--band)" />
        <path d={line("q50")} fill="none" stroke="var(--muted)" strokeWidth={1} strokeDasharray="3 4" />
        <path d={line("value")} fill="none" stroke="var(--ink)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {points.map((p, i) =>
          i > 0 && p.out ? (
            <line key={`s${i}`} x1={x(i - 1)} y1={y(points[i - 1].value)} x2={x(i)} y2={y(p.value)} stroke="var(--red)" strokeWidth={2.4} strokeLinecap="round" />
          ) : null,
        )}
        {points.map((p, i) =>
          p.out ? <circle key={`d${i}`} cx={x(i)} cy={y(p.value)} r={4} fill="var(--red)" stroke="var(--panel)" strokeWidth={2} /> : null,
        )}
        <motion.circle
          cx={x(points.length - 1)}
          cy={y(last.value)}
          r={10}
          fill={last.out ? "var(--red)" : "var(--ink)"}
          initial={{ opacity: 0.35, scale: 0.5 }}
          animate={{ opacity: [0.35, 0], scale: [0.5, 1.6] }}
          transition={{ duration: 1.6, repeat: Infinity }}
          style={{ transformOrigin: `${x(points.length - 1)}px ${y(last.value)}px` }}
        />
        <circle cx={x(points.length - 1)} cy={y(last.value)} r={4.5} fill={last.out ? "var(--red)" : "var(--ink)"} stroke="var(--panel)" strokeWidth={2} />
        {hp && hover != null && (
          <g pointerEvents="none">
            <line x1={x(hover)} x2={x(hover)} y1={P.t} y2={H - P.b} stroke="var(--muted)" strokeDasharray="2 3" />
            <circle cx={x(hover)} cy={y(hp.value)} r={5} fill={hp.out ? "var(--red)" : "var(--ink)"} stroke="var(--panel)" strokeWidth={2} />
          </g>
        )}
      </svg>
      {hp && hover != null && (
        <div
          className="pointer-events-none absolute top-2 z-10 w-[190px] rounded-xl border border-line bg-panel p-3 text-[12px] shadow-card"
          style={{ left: Math.min(Math.max(x(hover) / w, 0), 1) * 100 + "%", transform: `translateX(${x(hover) > w * 0.65 ? "-108%" : "8%"})` }}
        >
          <p className="font-mono text-muted">{hhmm(hp.ts)} (simulé)</p>
          <p className="mt-1 text-[16px] font-semibold tabular-nums">{fmtValue(metric, hp.value)}</p>
          <p className="text-muted">
            Fourchette {fmtValue(metric, hp.q10)} à {fmtValue(metric, hp.q90)}
          </p>
          {hp.out && <p className="mt-1 font-semibold text-red">▲ Hors fourchette</p>}
        </div>
      )}
      <div className="mt-2 flex flex-wrap gap-5 pl-[58px] text-[12px] text-muted">
        <span className="flex items-center gap-1.5"><i className="h-2.5 w-4 rounded-sm bg-[var(--band)]" />Fourchette Timestral (q10 à q90)</span>
        <span className="flex items-center gap-1.5"><i className="h-0 w-4 border-t border-dashed border-muted" />Médiane prévue</span>
        <span className="flex items-center gap-1.5"><i className="h-0.5 w-4 bg-ink" />Mesuré</span>
        <span className="flex items-center gap-1.5"><i className="h-0.5 w-4 bg-red" />Hors fourchette</span>
      </div>
    </div>
  );
}
