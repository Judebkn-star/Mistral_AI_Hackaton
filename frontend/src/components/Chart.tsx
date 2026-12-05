import { useMemo } from "react";
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, XAxis, YAxis, Tooltip } from "recharts";
import { ForecastPoint, Metric, METRIC_LABEL, SeriesPoint, fmtMetric } from "../api";

const parseTs = (ts: string) => Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(ts) ? ts : `${ts}Z`);

export function buildRows(points: SeriesPoint[], forecast: ForecastPoint[]) {
  const m = new Map<number, any>();
  for (const p of points) {
    const t = parseTs(p.ts);
    m.set(t, {
      t, value: p.value, out: !!p.out,
      band: p.q10 != null && p.q90 != null ? [p.q10, p.q90] : undefined,
      q50: p.q50,
    });
  }
  const lastActual = points.length ? parseTs(points[points.length - 1].ts) : 0;
  for (const f of forecast) {
    const t = parseTs(f.ts);
    if (t <= lastActual) continue;
    m.set(t, { ...(m.get(t) ?? { t }), band: [f.q10, f.q90], q50: f.q50 });
  }
  return { rows: [...m.values()].sort((a, b) => a.t - b.t), now: lastActual };
}

const hhmm = (t: number) => new Date(t).toISOString().slice(11, 16);

export function MainChart({ points, forecast, metric, height }: { points: SeriesPoint[]; forecast: ForecastPoint[]; metric: Metric; height?: number }) {
  const { rows, now } = useMemo(() => buildRows(points, forecast), [points, forecast]);
  if (!rows.length) return <div className="empty">En attente des données…</div>;
  const fmtY = (v: number) => (metric === "error_rate" ? `${(v * 100).toFixed(v < 0.1 ? 1 : 0)} %` : metric === "p95_ms" ? `${Math.round(v)}` : `${Math.round(v)}`);
  return (
    <ResponsiveContainer width="100%" height={height ?? "100%"}>
      <ComposedChart data={rows} margin={{ top: 24, right: 26, left: 4, bottom: 4 }}>
        <CartesianGrid stroke="#ffffff14" strokeWidth={1} vertical={false} />
        <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", "dataMax"]} tickFormatter={hhmm}
          stroke="#8d97b8" tick={{ fill: "#8d97b8", fontSize: 13 }} tickLine={false} axisLine={{ stroke: "#243056" }} minTickGap={50} />
        <YAxis stroke="#8d97b8" tick={{ fill: "#8d97b8", fontSize: 13 }} tickLine={false} axisLine={false} tickFormatter={fmtY} width={58}
          domain={[(min: number) => Math.max(0, min * 0.9), (max: number) => max * 1.1]} />
        <Tooltip
          contentStyle={{ background: "#0b1020", border: "1px solid #243056", borderRadius: 10, fontSize: 13 }}
          labelFormatter={(t) => hhmm(t as number)}
          formatter={(v: any, n: any) => [Array.isArray(v) ? `${fmtMetric(metric, v[0])} – ${fmtMetric(metric, v[1])}` : fmtMetric(metric, v as number), n === "band" ? "Fourchette q10–q90" : n === "q50" ? "Médiane prévue" : "Réel"]}
        />
        <Area dataKey="band" type="monotone" stroke="none" fill="#d4a63a" fillOpacity={0.2} isAnimationActive={false} connectNulls />
        <Line dataKey="q50" type="monotone" stroke="#d4a63a" strokeWidth={1.2} strokeDasharray="5 4" dot={false} isAnimationActive={false} connectNulls />
        <Line dataKey="value" type="monotone" stroke="#e8ecf8" strokeWidth={1.8} isAnimationActive={false} connectNulls={false}
          dot={(p: any) => (p.payload.out && p.cx != null ? <circle key={p.key ?? p.index} cx={p.cx} cy={p.cy} r={4.5} fill="#ff4d5e" stroke="#0b1020" strokeWidth={1} /> : <g key={p.key ?? p.index} />)}
          activeDot={{ r: 4, fill: "#e8ecf8" }} />
        <ReferenceLine x={now} stroke="#e8ecf8" strokeOpacity={0.55} strokeDasharray="2 3"
          label={{ value: "maintenant", position: "top", fill: "#e8ecf8", fontSize: 12, dy: -2 }} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function MiniForecast({ forecast }: { forecast: { metric: Metric; points: ForecastPoint[]; model: string } }) {
  const rows = forecast.points.map((p) => ({ t: parseTs(p.ts), band: [p.q10, p.q90], q50: p.q50 }));
  return (
    <ResponsiveContainer width="100%" height={150}>
      <ComposedChart data={rows} margin={{ top: 6, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid stroke="#ffffff14" vertical={false} />
        <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", "dataMax"]} tickFormatter={hhmm} stroke="#8d97b8" tick={{ fill: "#8d97b8", fontSize: 11 }} tickLine={false} />
        <YAxis stroke="#8d97b8" tick={{ fill: "#8d97b8", fontSize: 11 }} tickLine={false} axisLine={false} width={44}
          tickFormatter={(v) => (forecast.metric === "error_rate" ? `${(v * 100).toFixed(0)}%` : String(Math.round(v)))} />
        <Area dataKey="band" stroke="none" fill="#d4a63a" fillOpacity={0.22} isAnimationActive={false} />
        <Line dataKey="q50" stroke="#d4a63a" strokeWidth={1.4} strokeDasharray="5 4" dot={false} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function Spark({ points, bad }: { points: SeriesPoint[]; bad?: boolean }) {
  const pts = points.slice(-48);
  if (pts.length < 2) return <svg className="spark" />;
  const vs = pts.map((p) => p.value);
  const lo = Math.min(...vs), hi = Math.max(...vs), r = hi - lo || 1;
  const W = 84, H = 36;
  const d = pts.map((p, i) => `${i ? "L" : "M"}${((i / (pts.length - 1)) * W).toFixed(1)},${(H - 3 - ((p.value - lo) / r) * (H - 6)).toFixed(1)}`).join("");
  return (
    <svg className="spark" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
      <path d={d} fill="none" stroke={bad ? "#ff4d5e" : "#aeb8d8"} strokeWidth={1.4} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export { METRIC_LABEL };
