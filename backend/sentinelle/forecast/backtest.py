"""`python -m sentinelle.forecast.backtest` : accuracy on the unseen last 24 h of history and lead time
on the 3 failures. WARNING: it uses (and overwrites) the live tables; run it with the engine stopped."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from sentinelle.config import ROOT, get_settings
from sentinelle.db import queries as q
from sentinelle.db import scenarios as sc
from sentinelle.db.store import Store, get_store, init_schema
from sentinelle.forecast.baselines import FixedThresholdBaseline, YesterdayBaseline
from sentinelle.forecast.models import Forecaster, get_forecaster
from sentinelle.forecast.refresh import refresh_forecasts

STEP = q.STEP
WATCH = {"payment_v23": ("payment", "error_rate"), "cart_slow": ("cart", "p95_ms"),
         "spike_after_deploy": ("frontend", "p95_ms")}


def _history_matrix(store: Store, start: datetime, end: datetime, keys):
    sel = ", ".join(f"{e} AS {m}" for m, e in q.METRIC_SQL.items())
    rows = store.query(f"SELECT ts, service, {sel} FROM sentinelle.requests_5m_history "
                       "WHERE ts >= %(a)s AND ts < %(b)s GROUP BY ts, service", {"a": start, "b": end})
    n = int((end - start) / STEP)
    mat = np.full((len(keys), n), np.nan)
    idx = {}
    for i, (s, m) in enumerate(keys):
        idx.setdefault(s, []).append((m, i))
    for r in rows:
        j = int((r["ts"] - start) / STEP)
        for m, i in idx[r["service"]]:
            mat[i, j] = float(r[m])
    return mat


def accuracy(store: Store, forecasters: list, h0: datetime, h1: datetime, ctx_steps: int, horizon: int = 12):
    keys = q.all_keys()
    start = h1 - timedelta(days=1)
    full = _history_matrix(store, h0, h1, keys)
    off = int((start - h0) / STEP)
    results = {f.name: dict(err=[], inside=[]) for f in forecasters}
    for o in range(off, full.shape[1] - horizon + 1, 12):
        ctx = full[:, max(0, o - ctx_steps):o]
        act = full[:, o:o + horizon]
        for f in forecasters:
            out = f.forecast(ctx, horizon)
            results[f.name]["err"].append(np.abs(out[..., 1] - act))
            results[f.name]["inside"].append((act >= out[..., 0]) & (act <= out[..., 2]))
    summary, rows = {}, []
    now = datetime.utcnow().replace(microsecond=0)
    for f in forecasters:
        err = np.concatenate(results[f.name]["err"], axis=1)
        ins = np.concatenate(results[f.name]["inside"], axis=1)
        has_band = f.name not in ("fixed-threshold", "same-hour-yesterday")
        rel = np.nanmean(err / np.maximum(np.nanmean(np.abs(full[:, off:]), axis=1)[:, None], 1e-9))
        summary[f.name] = dict(mae_relative=round(float(rel), 4),
                               coverage_80=round(float(np.nanmean(ins)), 3) if has_band else None)
        for i, (s, m) in enumerate(keys):
            rows.append(dict(run_at=now, window_start=start, window_end=h1, model=f.name, service=s, metric=m,
                             mae=float(np.nanmean(err[i])), coverage_80=float(np.nanmean(ins[i])) if has_band else float("nan"),
                             n=int(err.shape[1])))
    return summary, rows


def lead_time(store: Store, forecaster: Forecaster, scenario: str, t0: datetime, horizon_ticks: int = 12):
    svc, metric = WATCH[scenario]
    sc.reset_live(store, t0)
    now = t0 - STEP
    refresh_forecasts(store, forecaster, now, 12)
    _, base = q.series(store, svc, metric, t0 - timedelta(days=1), now)
    median = float(np.median([r["value"] for r in base]))
    sc.start(store, scenario, t0)
    t_band = t_thr = None
    thr_run = 0
    s = get_settings()
    for k in range(horizon_ticks):
        now = t0 + STEP * k
        for st in sc.tick_statements(now, sc.active_injections(store)):
            store.command(st)
        if k % 6 == 0:
            refresh_forecasts(store, forecaster, now, 12)
        if t_band is None and any(i.service == svc and i.metric == metric
                                  for i in q.detect(store, now, s.detect_score, s.detect_consecutive)):
            t_band = now
        if t_thr is None:
            v = q.series(store, svc, metric, now, now)[1][0]["value"]
            hit = (metric == "error_rate" and v > 0.05) or (metric == "p95_ms" and v > 2 * median)
            thr_run = thr_run + 1 if hit else 0
            if thr_run >= s.detect_consecutive:   # same persistence rule as the band: fair comparison
                t_thr = now
    cap = t0 + STEP * horizon_ticks
    tb, tt = t_band or cap, t_thr or cap
    return dict(scenario=scenario, t0=t0.isoformat(), band_detect=t_band.isoformat() if t_band else None,
                threshold_detect=t_thr.isoformat() if t_thr else None,
                minutes_advance=max(0.0, (tt - tb).total_seconds() / 60), band_minutes_after_t0=(tb - t0).total_seconds() / 60)


def failed_payments_per_hour(store: Store, t0: datetime) -> float:
    """Extra failed /charge payments per hour if payment_v23 is left alone, at the hour of t0."""
    r = store.query("SELECT sumIf(requests, endpoint = '/charge' AND host IN ('payment-1','payment-2')) AS req "
                    "FROM sentinelle.requests_5m_history WHERE service = 'payment' AND ts >= %(a)s AND ts < %(b)s",
                    {"a": t0, "b": t0 + timedelta(hours=1)})
    return float(r[0]["req"]) * 0.35


def run(store: Store | None = None, forecaster: Forecaster | None = None) -> dict:
    store = store or get_store()
    init_schema(store)
    forecaster = forecaster or get_forecaster()
    s = get_settings()
    h0, h1 = q.history_bounds(store)
    forecasters = [forecaster, YesterdayBaseline(), FixedThresholdBaseline()]
    summary, rows = accuracy(store, forecasters, h0, h1, s.context_steps)
    store.command(f"ALTER TABLE sentinelle.backtest_results DELETE WHERE run_at < now() + 1 SETTINGS mutations_sync = 2")
    store.insert("backtest_results", rows)
    win0 = h1 - timedelta(days=1)
    t0s = [win0 + timedelta(hours=h) for h in (4, 12, 19)]
    leads, saved_samples = [], []
    for scn in WATCH:
        for t0 in t0s:
            r = lead_time(store, forecaster, scn, t0)
            leads.append(r)
            if scn == "payment_v23":
                saved_samples.append(failed_payments_per_hour(store, t0) * r["minutes_advance"] / 60)
    sc.reset_live(store, win0)
    by = {}
    for r in leads:
        by.setdefault(r["scenario"], []).append(r["minutes_advance"])
    qs = np.quantile(saved_samples, [0.1, 0.5, 0.9]) if saved_samples else [0, 0, 0]
    out = dict(
        window={"start": win0.isoformat(), "end": h1.isoformat()},
        models=dict(summary, _forecaster=dict(name=forecaster.name, size=forecaster.size)),
        lead_time_minutes={k: dict(mean=float(np.mean(v)), values=v) for k, v in by.items()},
        lead_time_detail=leads,
        payments_saved=dict(label="paiements en échec évités (q10/q50/q90)", q10=float(qs[0]), q50=float(qs[1]),
                            q90=float(qs[2]), samples=saved_samples),
        notes=[f"Prévision : {forecaster.name} ({forecaster.size}). Données synthétiques rejouées.",
               "Avance = détection par seuil fixe (erreurs > 5 % ou p95 > 2x la médiane) moins détection par bande "
               "(2 points hors bande de suite) ; le seuil fixe doit aussi tenir 2 points de suite. 0 = pas d'avance ; plafond 60 min si le seuil ne se déclenche pas.",
               "Les pannes de la démo sont franches : le seuil fixe les voit presque aussi vite que la bande."])
    path = ROOT / "docs" / "resultats_backtest.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


if __name__ == "__main__":
    import time
    t = time.time()
    o = run()
    print(json.dumps({k: o[k] for k in ("window", "models", "lead_time_minutes", "payments_saved")}, indent=1,
                     ensure_ascii=False))
    print(f"done in {time.time() - t:.0f}s")
