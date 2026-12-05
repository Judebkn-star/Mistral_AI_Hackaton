"""The 5 investigation tools (same for LLM and rules modes). Every call returns {sql, rows, summary, ...}."""
from __future__ import annotations

import asyncio
import logging
import json
import math
from datetime import datetime, timedelta
from typing import Any, Callable

import numpy as np

from sentinelle.config import Settings
from sentinelle.models import Band, ForecastPoint, ForecastResult, Incident, METRIC_UNITS

log = logging.getLogger("sentinelle.agents.tools")

UI_ROWS = 50
LLM_ROWS = 30
SERVICES = ["frontend", "checkout", "payment", "cart", "product-catalog", "currency", "shipping",
            "recommendation", "ad"]
METRICS = ["rps", "p95_ms", "error_rate"]
DIMENSIONS = ["version", "region", "endpoint", "host"]

TOOL_SCHEMAS: list[dict] = [
    {"type": "function", "function": {
        "name": "run_sql",
        "description": "Exécute un SELECT en lecture seule sur requests_5m (ts, service, endpoint, version, region, host, requests, errors, p95_ms), "
                       "metrics_5m (ts, service, metric, value), events (ts, service, kind, version, detail), forecasts, anomalies. LIMIT 200, 5 s.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "slice_breakdown",
        "description": "Compare la fenêtre de l'incident à l'heure d'avant, par dimension. Colonnes : value, baseline, incident, delta, share_of_requests.",
        "parameters": {"type": "object", "properties": {
            "service": {"type": "string", "enum": SERVICES},
            "metric": {"type": "string", "enum": METRICS},
            "dimension": {"type": "string", "enum": DIMENSIONS},
            "since": {"type": "string", "description": "ISO UTC, début de l'incident (défaut : début de l'incident courant)"}},
            "required": ["service", "metric", "dimension"]}}},
    {"type": "function", "function": {
        "name": "recent_changes",
        "description": "Changements (déploiement, config, rollback, scale) dans les 90 minutes avant l'incident, lus dans events.",
        "parameters": {"type": "object", "properties": {
            "before": {"type": "string", "description": "ISO UTC (défaut : début de l'incident)"},
            "minutes": {"type": "integer"}, "service": {"type": "string"}}, "required": []}}},
    {"type": "function", "function": {
        "name": "forecast_if_nothing",
        "description": "Timestral : fourchette q10/q50/q90 de la mesure à l'horizon si on ne fait rien.",
        "parameters": {"type": "object", "properties": {
            "service": {"type": "string", "enum": SERVICES}, "metric": {"type": "string", "enum": METRICS},
            "horizon_minutes": {"type": "integer"}}, "required": ["service", "metric"]}}},
    {"type": "function", "function": {
        "name": "impact_estimate",
        "description": "Requêtes (ou paiements) en échec par heure si on ne fait rien : q10, q50, q90.",
        "parameters": {"type": "object", "properties": {"service": {"type": "string", "enum": SERVICES}},
                       "required": ["service"]}}},
]


def clean(v: Any) -> Any:
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, datetime):
        return v.isoformat(sep=" ")
    return v


def clean_rows(rows: list[dict] | None, n: int = UI_ROWS) -> list[dict]:
    return [{k: clean(v) for k, v in dict(r).items()} for r in (rows or [])[:n]]


def fmt(metric: str, v: Any) -> str:
    if v is None:
        return "n/d"
    v = float(v)
    if metric == "error_rate":
        return f"{v * 100:.1f} %"
    if metric == "p95_ms":
        return f"{v:.0f} ms"
    return f"{v:.1f} req/s"


def parse_dt(s: Any, default: datetime) -> datetime:
    if isinstance(s, datetime):
        return s
    if not s:
        return default
    try:
        return datetime.fromisoformat(str(s).replace("Z", "").replace("T", " ")[:19])
    except ValueError:
        return default


def llm_view(res: dict) -> str:
    """What the LLM sees of a tool result: sql, <= 30 rows, summary, band."""
    out = {"sql": res.get("sql"), "rows": res.get("rows", [])[:LLM_ROWS], "summary": res.get("summary")}
    if res.get("band"):
        out["band"] = res["band"].model_dump()
    if res.get("extra"):
        out["extra"] = res["extra"]
    return json.dumps(out, default=str, ensure_ascii=False)


class Toolbox:
    def __init__(self, store, forecaster, settings: Settings, sim_now: Callable[[], datetime],
                 incident: Incident, queries: Any = None, context_steps: int | None = None,
                 context_store: Any = None):
        # context_store: fixed-function reads (context_matrix) need an unlimited store; the read-only guard adds LIMIT 200
        self.store, self.forecaster, self.settings = store, forecaster, settings
        self.context_store = context_store or store
        self.sim_now, self.incident = sim_now, incident
        self._queries = queries
        self.context_steps = context_steps or settings.context_steps
        self.cache: dict[str, dict] = {}

    @property
    def q(self):
        if self._queries is None:
            from sentinelle.db import queries
            self._queries = queries
        return self._queries

    async def call(self, name: str, args: dict | None) -> dict:
        args = args or {}
        key = name + json.dumps(args, sort_keys=True, default=str)
        if key in self.cache:
            return self.cache[key]
        fn = getattr(self, "t_" + name, None)
        if fn is None:
            return {"sql": None, "rows": [], "summary": f"Outil inconnu : {name}"}
        try:
            res = await fn(**args)
        except TypeError as e:
            res = {"sql": None, "rows": [], "summary": f"Arguments invalides pour {name} : {e}"}
        except Exception as e:  # tool errors go back to the agent, not up the stack
            res = {"sql": None, "rows": [], "summary": f"Erreur de l'outil {name} : {e}"}
        self.cache[key] = res
        return res

    # ------------------------------------------------------------------ tools
    async def t_run_sql(self, query: str) -> dict:
        rows = await asyncio.to_thread(self.store.query, query)
        rows = clean_rows(rows, 200)
        head = f"{len(rows)} ligne(s)."
        if rows:
            head += " Première ligne : " + ", ".join(f"{k}={v}" for k, v in list(rows[0].items())[:6])
        return {"sql": query, "rows": rows[:UI_ROWS], "summary": head}

    async def t_slice_breakdown(self, service: str, metric: str, dimension: str, since: str | None = None) -> dict:
        since_dt = parse_dt(since, self.incident.ts)
        sql, rows = await asyncio.to_thread(self.q.slice_breakdown, self.store, service, metric, dimension, since_dt)
        rows = clean_rows(rows)
        ranked = sorted(rows, key=lambda r: abs((r.get("delta") or 0) * (r.get("share_of_requests") or 1)), reverse=True)
        bits = []
        for r in ranked[:3]:
            share = r.get("share_of_requests")
            bits.append(f"{dimension} {r.get('value')} : {fmt(metric, r.get('incident'))} contre {fmt(metric, r.get('baseline'))} "
                        f"(delta {fmt(metric, r.get('delta'))}" + (f", {share * 100:.0f} % des requêtes)" if share is not None else ")"))
        summary = f"{service}, {metric} par {dimension} : " + ("; ".join(bits) if bits else "aucune donnée")
        if dimension == "version":
            note = await self._versions_note(service, since_dt)
            if note:
                summary += ". " + note
        return {"sql": sql, "rows": rows, "summary": summary}

    async def _versions_note(self, service: str, since_dt: datetime) -> str:
        """Compare versions side by side in the same window. A per-version rps delta mostly shows which
        share of hosts moved to the new version, so it cannot prove the version is at fault: the quality
        metrics (p95, errors) of the versions against each other can."""
        try:
            per: dict[str, dict] = {}
            tot_inc = tot_base = 0.0
            for m in ("rps", "p95_ms", "error_rate"):
                _, rows = await asyncio.to_thread(self.q.slice_breakdown, self.store, service, m, "version", since_dt)
                for r in clean_rows(rows):
                    per.setdefault(str(r.get("value")), {})[m] = r.get("incident")
                    if m == "rps":
                        tot_inc += float(r.get("incident") or 0)
                        tot_base += float(r.get("baseline") or 0)
            traffic = f"Trafic total de {service} : x{tot_inc / tot_base:.1f} par rapport à l'heure d'avant." if tot_base > 0 else ""
            if len(per) < 2:
                return ("Une seule version en service : la version seule ne peut pas expliquer l'écart. " + traffic).strip()
            side = " ; ".join(f"{v} : p95 {fmt('p95_ms', d.get('p95_ms'))}, erreurs {fmt('error_rate', d.get('error_rate'))}"
                              for v, d in per.items())
            ratios = {}
            for m in ("p95_ms", "error_rate"):
                vals = [(float(d[m]), v) for v, d in per.items() if d.get(m) is not None]
                if len(vals) >= 2 and min(vals)[0] > 0:
                    ratios[m] = (max(vals)[0] / min(vals)[0], max(vals)[1], min(vals)[1])
            worst = max(ratios.items(), key=lambda kv: kv[1][0]) if ratios else None
            if worst and worst[1][0] >= 1.5:
                verdict = (f"La version {worst[1][1]} est nettement pire que {worst[1][2]} "
                           f"({'p95' if worst[0] == 'p95_ms' else 'erreurs'} x{worst[1][0]:.1f}).")
            elif worst:
                verdict = ("Les versions sont dégradées de la même façon (écart max x"
                           f"{worst[1][0]:.2f}) : la nouvelle version n'explique pas l'écart.")
            else:
                verdict = ""
            return (f"Qualité par version dans la même fenêtre : {side}. {verdict} {traffic} "
                    "Le débit par version suit la part des hosts passée sur chaque version.").strip()
        except Exception as e:  # noqa: BLE001
            log.warning("versions note: %s", e)
            return ""

    async def t_recent_changes(self, before: str | None = None, minutes: int = 90, service: str | None = None) -> dict:
        before_dt = parse_dt(before, self.incident.ts)
        sql, rows = await asyncio.to_thread(self.q.recent_changes, self.store, before_dt, minutes, service)
        rows = clean_rows(rows)
        if rows:
            bits = [f"{r.get('ts')} {r.get('service')} {r.get('kind')} {r.get('version') or ''} ({r.get('detail')})".replace("  ", " ")
                    for r in rows[:4]]
            summary = f"{len(rows)} changement(s) dans les {minutes} min avant l'incident : " + "; ".join(bits)
        else:
            summary = f"Aucun changement dans les {minutes} min avant l'incident."
        return {"sql": sql, "rows": rows, "summary": summary}

    async def _forecast(self, service: str, metric: str, horizon_minutes: int = 60) -> ForecastResult:
        steps = max(1, int(horizon_minutes) // 5)
        now = self.sim_now()
        ctx = await asyncio.to_thread(self.q.context_matrix, self.context_store, [(service, metric)], now, self.context_steps)
        out = await asyncio.to_thread(self.forecaster.forecast, np.asarray(ctx, dtype=float), steps)
        arr = np.asarray(out)[0]
        pts = [ForecastPoint(ts=now + timedelta(minutes=5 * (i + 1)), q10=float(arr[i, 0]), q50=float(arr[i, 1]),
                             q90=float(arr[i, 2])) for i in range(arr.shape[0])]
        return ForecastResult(service=service, metric=metric, made_at=now,  # type: ignore[arg-type]
                              model=getattr(self.forecaster, "name", "forecaster"),
                              model_size=str(getattr(self.forecaster, "size", "n/a")), points=pts)

    async def t_forecast_if_nothing(self, service: str, metric: str, horizon_minutes: int = 60) -> dict:
        fr = await self._forecast(service, metric, horizon_minutes)
        last = fr.points[-1]
        band = Band(q10=last.q10, q50=last.q50, q90=last.q90)
        summary = (f"Si on ne fait rien, {service} {metric} dans {horizon_minutes} min : {fmt(metric, band.q50)} "
                   f"(q10 {fmt(metric, band.q10)}, q90 {fmt(metric, band.q90)}), modèle {fr.model}.")
        sql = f"-- {fr.model} sur le contexte {service}/{metric} jusqu'à {fr.made_at:%H:%M} (context_matrix)"
        rows = [{"ts": p.ts.isoformat(sep=' '), "q10": round(p.q10, 4), "q50": round(p.q50, 4), "q90": round(p.q90, 4)}
                for p in fr.points]
        return {"sql": sql, "rows": rows, "summary": summary, "forecast": fr, "band": band,
                "extra": {"horizon_minutes": horizon_minutes, "metric": metric, "service": service, "unit": METRIC_UNITS[metric]}}

    async def t_impact_estimate(self, service: str) -> dict:
        fe = await self._forecast(service, "error_rate", 60)
        fr = await self._forecast(service, "rps", 60)
        n = min(len(fe.points), len(fr.points))
        # failed requests per hour = error_rate x rps x 3600, averaged over the horizon, quantile by quantile
        def agg(q: str) -> float:
            return float(np.mean([max(getattr(fe.points[i], q), 0) * max(getattr(fr.points[i], q), 0) * 3600 for i in range(n)]))
        lo, mid, hi = sorted((agg("q10"), agg("q50"), agg("q90")))
        band = Band(q10=lo, q50=mid, q90=hi)
        label = "paiements en échec par heure" if service == "payment" else "requêtes en échec par heure"
        summary = (f"Si on ne fait rien : ~{mid:.0f} {label} (q10 {lo:.0f}, q90 {hi:.0f}).")
        sql = f"-- error_rate x rps x 3600 sur l'horizon 60 min ({fe.model})"
        return {"sql": sql, "rows": [{"label": label, "q10": round(lo), "q50": round(mid), "q90": round(hi)}],
                "summary": summary, "band": band, "forecast": fe, "extra": {"label": label}}
