"""Baselines: fixed threshold (constant = median of the context, no band) and same time yesterday."""
from __future__ import annotations

import numpy as np

DAY = 288


class FixedThresholdBaseline:
    name = "fixed-threshold"
    size = "n/a"

    def forecast(self, context: np.ndarray, horizon: int) -> np.ndarray:
        med = np.nanmedian(context, axis=1)
        out = np.repeat(med[:, None, None], horizon, axis=1).repeat(3, axis=2)
        return out  # no band: q10 = q50 = q90


class YesterdayBaseline:
    name = "same-hour-yesterday"
    size = "n/a"

    def forecast(self, context: np.ndarray, horizon: int) -> np.ndarray:
        T = context.shape[1]
        idx = np.arange(T - DAY, T - DAY + horizon)
        y = context[:, idx]
        y = np.where(np.isnan(y), np.nanmedian(context, axis=1)[:, None], y)
        return np.repeat(y[:, :, None], 3, axis=2)
