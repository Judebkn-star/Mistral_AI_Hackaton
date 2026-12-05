from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np

from sentinelle.config import get_settings
from sentinelle.db import queries as q
from sentinelle.db.store import Store
from sentinelle.forecast.models import Forecaster
from sentinelle.models import ForecastPoint, ForecastResult

STEP = timedelta(minutes=5)


def refresh_forecasts(store: Store, forecaster: Forecaster, sim_now: datetime,
                      horizon_steps: int | None = None) -> list[ForecastResult]:
    s = get_settings()
    horizon = horizon_steps or s.forecast_horizon_steps
    keys = q.all_keys()
    ctx = q.context_matrix(store, keys, sim_now, s.context_steps)
    out = forecaster.forecast(ctx, horizon)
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
