from __future__ import annotations

import logging
from datetime import datetime, timedelta

import numpy as np

from sentinelle.config import get_settings
from sentinelle.db import queries as q
from sentinelle.db.store import Store
from sentinelle.forecast.models import Forecaster
from sentinelle.models import ForecastPoint, ForecastResult

log = logging.getLogger("sentinelle.forecast")
STEP = timedelta(minutes=5)
MAX_FROZEN_STEPS = 48  # 4 h: past that, an open incident gets a fresh band again


def refresh_forecasts(store: Store, forecaster: Forecaster, sim_now: datetime,
                      horizon_steps: int | None = None,
                      frozen: dict[str, datetime] | None = None) -> list[ForecastResult]:
    """Forecast every key from the live context ending at sim_now.
    `frozen` maps a service with an open incident to the last bucket before its outage: its band is
    forecast from that older context, so the outage never enters the context and the band does not
    absorb it (otherwise the outage reads "in band", blocks re-detection and fakes a "resolved")."""
    s = get_settings()
    horizon = horizon_steps or s.forecast_horizon_steps
    keys = q.all_keys()
    ctx = q.context_matrix(store, keys, sim_now, s.context_steps)
    out = np.array(forecaster.forecast(ctx, horizon), copy=True)
    for svc, t in (frozen or {}).items():
        lag = int((q.floor5(sim_now) - q.floor5(t)) / STEP)
        if lag <= 0 or lag + horizon > MAX_FROZEN_STEPS:
            continue
        idx = [i for i, (k, _) in enumerate(keys) if k == svc]
        if not idx:
            continue
        try:
            sub = forecaster.forecast(q.context_matrix(store, [keys[i] for i in idx], t, s.context_steps),
                                      lag + horizon)
        except Exception as e:  # noqa: BLE001 - a long horizon must never cost the other services their band
            log.warning("frozen forecast failed for %s (%s): fresh band instead", svc, e)
            continue
        for j, i in enumerate(idx):
            out[i] = sub[j, lag:lag + horizon]
    results, rows = [], []
    for i, (svc, m) in enumerate(keys):
        pts = []
        for k in range(1, horizon + 1):
            q10, q50, q90 = (float(v) for v in out[i, k - 1])
            if np.isnan(q50):
                continue
            ts = sim_now + k * STEP
            pts.append(ForecastPoint(ts=ts, q10=q10, q50=q50, q90=q90))
            rows.append(dict(made_at=sim_now, ts=ts, step=k, service=svc, metric=m, q10=q10, q50=q50,
                             q90=q90, model=forecaster.name, model_size=forecaster.size))
        results.append(ForecastResult(service=svc, metric=m, made_at=sim_now, model=forecaster.name,
                                      model_size=forecaster.size, points=pts))
    store.insert("forecasts", rows)
    return results
