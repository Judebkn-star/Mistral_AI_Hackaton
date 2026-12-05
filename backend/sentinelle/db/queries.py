"""Read-side helpers over the live tables. Functions that return SQL for display return (sql, rows)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import numpy as np

from sentinelle.db.store import Store, format_sql, lit
from sentinelle.models import Band, Incident

STEP = timedelta(minutes=5)
METRICS = ("rps", "p95_ms", "error_rate")
SERVICE_LIST = ["frontend", "checkout", "payment", "cart", "product-catalog",
                "currency", "shipping", "recommendation", "ad"]
EPS = 1e-6

# metric expressions over requests_5m (grouped by ts and service)
METRIC_SQL = {
    "rps": "sum(requests) / 300",
    "error_rate": "sum(errors) / greatest(sum(requests), 1)",
    "p95_ms": "sum(p95_ms * requests) / greatest(sum(requests), 1)",
}


def floor5(t: datetime) -> datetime:
    return t.replace(minute=t.minute - t.minute % 5, second=0, microsecond=0)


def history_bounds(store: Store) -> tuple[datetime, datetime]:
    """(first bucket, end): `end` is EXCLUSIVE, i.e. last bucket ts + 5 min."""
    r = store.query("SELECT min(ts) AS a, max(ts) AS b FROM sentinelle.requests_5m_history")[0]
    return r["a"], r["b"] + STEP


def score_of(metric: str, value: float, q10: float, q50: float, q90: float) -> float:
    width = max(q90 - q10, EPS + 0.02 * abs(q50))
    up = (value - q90) / width
    if metric == "rps":
        return max(up, (q10 - value) / width)
    return up


def is_out(metric: str, value: float, q10: float, q90: float) -> bool:
    if metric == "rps":
        return value > q90 or value < q10
    return value > q90


def _bands(store: Store, sim_now: datetime, t_from: datetime, t_to: datetime) -> dict:
    rows = store.query(
        "SELECT service, metric, ts, argMax(q10, made_at) AS q10, argMax(q50, made_at) AS q50, "
        "argMax(q90, made_at) AS q90 FROM sentinelle.forecasts "
        "WHERE ts >= %(a)s AND ts <= %(b)s AND made_at <= %(n)s GROUP BY service, metric, ts",
        {"a": t_from, "b": t_to, "n": sim_now})
    return {(r["service"], r["metric"], r["ts"]): r for r in rows}


def _live_metrics(store: Store, t_from: datetime, t_to: datetime) -> list[dict]:
    sel = ", ".join(f"{e} AS {m}" for m, e in METRIC_SQL.items())
    return store.query(
        f"SELECT ts, service, {sel}, sum(requests) AS total_requests, sum(errors) AS total_errors "
        "FROM sentinelle.requests_5m WHERE ts >= %(a)s AND ts <= %(b)s "
        "GROUP BY ts, service ORDER BY ts", {"a": t_from, "b": t_to})


def latest_points(store: Store, sim_now: datetime) -> list[dict]:
    got = store.query("SELECT max(ts) AS t FROM sentinelle.requests_5m WHERE ts <= %(n)s", {"n": sim_now})
    t = got[0]["t"] if got else None
    if not t or t.year < 2000:
        return []
    bands = _bands(store, sim_now, t, t)
    out = []
    for r in _live_metrics(store, t, t):
        for m in METRICS:
            b = bands.get((r["service"], m, t))
            v = float(r[m])
            q10 = q50 = q90 = None
            o = False
            if b:
                q10, q50, q90 = b["q10"], b["q50"], b["q90"]
                o = is_out(m, v, q10, q90)
            out.append(dict(service=r["service"], metric=m, ts=t, value=v, q10=q10, q50=q50, q90=q90, out=o))
    return out


def series(store: Store, service: str, metric: str, start: datetime, end: datetime):
    sql = (f"SELECT ts, {METRIC_SQL[metric]} AS value FROM sentinelle.requests_5m "
           f"WHERE service = %(s)s AND ts >= %(a)s AND ts <= %(b)s GROUP BY ts ORDER BY ts")
    shown = format_sql(sql, {"s": service, "a": start, "b": end})
    return shown, store.query(shown)


def forecast_band(store: Store, service: str, metric: str, start: datetime, end: datetime):
    sql = ("SELECT ts, argMax(q10, made_at) AS q10, argMax(q50, made_at) AS q50, argMax(q90, made_at) AS q90 "
           "FROM sentinelle.forecasts WHERE service = %(s)s AND metric = %(m)s AND ts >= %(a)s AND ts <= %(b)s "
           "GROUP BY ts ORDER BY ts")
    shown = format_sql(sql, {"s": service, "m": metric, "a": start, "b": end})
    return shown, store.query(shown)


def detect(store: Store, sim_now: datetime, score_min: float = 0.5, consecutive: int = 2,
           min_error_requests: int = 100, min_error_count: int = 15) -> list[Incident]:
    back = consecutive + 4
    t_to = floor5(sim_now)
    t_from = t_to - STEP * (back - 1)
    bands = _bands(store, sim_now, t_from, t_to)
    pts = _live_metrics(store, t_from, t_to)
    by_series: dict[tuple, list[tuple[datetime, float, int, int]]] = {}
    for r in pts:
        reqs = int(r.get("total_requests", 0) or 0)
        errs = int(r.get("total_errors", 0) or 0)
        for m in METRICS:
            by_series.setdefault((r["service"], m), []).append((r["ts"], float(r[m]), reqs, errs))
    incidents: list[Incident] = []
    anomalies = []
    for (svc, m), lst in by_series.items():
        lst.sort()
        scored = []
        for ts, v, reqs, errs in lst:
            b = bands.get((svc, m, ts))
            if not b:
                scored.append((ts, v, None, None))
                continue
            if m == "error_rate" and (reqs < min_error_requests or errs < min_error_count):
                scored.append((ts, v, b, None))
                continue
            o = is_out(m, v, b["q10"], b["q90"])
            scored.append((ts, v, b, score_of(m, v, b["q10"], b["q50"], b["q90"]) if o else None))
        if not scored:
            continue
        ts, v, b, sc = scored[-1]
        if sc is not None and ts == t_to:
            anomalies.append(dict(detected_at=sim_now, ts=ts, service=svc, metric=m, value=v,
                                  q10=b["q10"], q50=b["q50"], q90=b["q90"], score=sc))
        streak = []
        for item in reversed(scored):
            if item[3] is not None and item[3] > 0:
                streak.append(item)
            else:
                break
        streak.reverse()
        last = scored[-consecutive:]
        if len(last) < consecutive or any(x[3] is None or x[3] <= score_min for x in last):
            continue
        first = streak[0]
        incidents.append(Incident(
            incident_id=uuid.uuid4().hex[:8], service=svc, metric=m, ts=first[0], value=first[1],
            band=Band(q10=first[2]["q10"], q50=first[2]["q50"], q90=first[2]["q90"]),
            score=float(max(x[3] for x in streak)), detected_at=sim_now))
    if anomalies:
        store.insert("anomalies", anomalies)
    incidents.sort(key=lambda i: -i.score)
    return incidents


DIMENSIONS = ("version", "region", "endpoint", "host")


def slice_breakdown(store: Store, service: str, metric: str, dimension: str, since: datetime,
                    baseline_minutes: int = 60):
    if dimension not in DIMENSIONS:
        raise ValueError(f"dimension must be one of {DIMENSIONS}")
    inc = "ts >= %(since)s"
    base = "ts >= %(bstart)s AND ts < %(since)s"
    if metric == "rps":
        def expr(c):
            return f"sumIf(requests, {c}) / (300 * greatest(uniqExactIf(ts, {c}), 1))"
    elif metric == "error_rate":
        def expr(c):
            return f"sumIf(errors, {c}) / greatest(sumIf(requests, {c}), 1)"
    else:
        def expr(c):
            return f"sumIf(p95_ms * requests, {c}) / greatest(sumIf(requests, {c}), 1)"
    sql = (
        f"SELECT {dimension} AS value, "
        f"if(sumIf(requests, {base}) = 0, NULL, {expr(base)}) AS baseline, "
        f"{expr(inc)} AS incident, "
        f"incident - ifNull(baseline, 0) AS delta, "
        f"sumIf(requests, {inc}) / greatest(sum(sumIf(requests, {inc})) OVER (), 1) AS share_of_requests "
        f"FROM sentinelle.requests_5m WHERE service = %(svc)s AND ts >= %(bstart)s "
        f"GROUP BY {dimension} HAVING sumIf(requests, {inc}) > 0 ORDER BY abs(delta) DESC"
    )
    shown = format_sql(sql, {"svc": service, "since": since,
                             "bstart": since - timedelta(minutes=baseline_minutes)})
    return shown, store.query(shown)


def recent_changes(store: Store, before: datetime, minutes: int = 90, service: str | None = None):
    sql = ("SELECT ts, service, kind, version, detail FROM sentinelle.events "
           "WHERE ts <= %(b)s AND ts > %(a)s")
    p = {"b": before, "a": before - timedelta(minutes=minutes)}
    if service:
        sql += " AND service = %(s)s"
        p["s"] = service
    sql += " ORDER BY ts DESC"
    shown = format_sql(sql, p)
    return shown, store.query(shown)


def context_matrix(store: Store, keys: list[tuple[str, str]], end: datetime, steps: int) -> np.ndarray:
    """(B, steps) on the 5-min grid; last column is the bucket `end` (inclusive). NaN = missing."""
    end = floor5(end)
    start = end - STEP * (steps - 1)
    mat = np.full((len(keys), steps), np.nan)
    idx = {}
    for i, (s, m) in enumerate(keys):
        idx.setdefault(s, []).append((m, i))
    for r in _live_metrics(store, start, end):
        j = int((r["ts"] - start) / STEP)
        if 0 <= j < steps:
            for m, i in idx.get(r["service"], []):
                mat[i, j] = float(r[m])
    return mat


def all_keys() -> list[tuple[str, str]]:
    return [(s, m) for s in SERVICE_LIST for m in METRICS]
