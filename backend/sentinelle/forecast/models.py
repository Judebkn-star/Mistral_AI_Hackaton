"""Forecasters. context: (B, T) float array, NaN = missing. Output: (B, horizon, 3) = q10, q50, q90."""
from __future__ import annotations

import logging
import time
from typing import Protocol

import numpy as np

log = logging.getLogger("sentinelle.forecast")
DAY = 288  # 5-minute buckets per day
Z80 = 1.2816


class Forecaster(Protocol):
    name: str
    size: str

    def forecast(self, context: np.ndarray, horizon: int) -> np.ndarray: ...


def _nanmean(a: np.ndarray, default: float = 0.0) -> float:
    a = a[~np.isnan(a)]
    return float(a.mean()) if a.size else default


class MockSeasonalForecaster:
    """Same time yesterday + decaying level shift from the recent past; band from the spread of
    day-over-day residuals. Honest stand-in for Timestral, labelled 'mock-seasonal'."""
    name = "mock-seasonal"
    size = "n/a"

    def __init__(self, inflate: float = 1.5, decay: float = 0.9):
        self.inflate = inflate
        self.decay = decay

    def _one(self, x: np.ndarray, horizon: int) -> np.ndarray:
        T = x.size
        out = np.zeros((horizon, 3))
        if np.all(np.isnan(x)):
            return out
        last = _nanmean(x[-3:], _nanmean(x))
        have_day = T > DAY + horizon
        if have_day:
            y = x[: T - DAY]               # values one day before each point of x[DAY:]
            cur = x[DAY:]
            m_ = (cur + y) / 2
            ok = ~np.isnan(m_) & (m_ > 1e-9)
            res = ((cur - y)[ok] / m_[ok])[-DAY:]   # relative day-over-day residual
            yday = np.array([_nanmean(x[T - DAY + k - 1: T - DAY + k + 2], last) for k in range(horizon)])
            recent_now = _nanmean(x[-6:], last)
            recent_y = _nanmean(x[T - DAY - 6: T - DAY], recent_now)
            shift = recent_now - recent_y
            med = yday + shift * self.decay ** np.arange(1, horizon + 1)
            sigma_rel = 1.4826 * np.median(np.abs(res - np.median(res))) / np.sqrt(2) * 1.1 if res.size > 20 else 0.0
            sigma = sigma_rel * max(float(np.mean(med)), 1e-9) if sigma_rel else 0.0
            sig_k = sigma_rel * np.maximum(med, 1e-9)
        else:
            d = np.diff(x)
            d = d[~np.isnan(d)]
            sigma = float(np.std(d)) / np.sqrt(2) if d.size > 5 else 0.1 * abs(last)
            med = np.full(horizon, last)
            sig_k = np.full(horizon, sigma)
        sig_k = np.maximum(sig_k, 1e-9 + 0.01 * np.abs(med))
        spread = sig_k * Z80 * self.inflate * (1 + 0.02 * np.arange(horizon))
        out[:, 1] = med
        out[:, 0] = med - spread
        out[:, 2] = med + spread
        if np.nanmin(x) >= 0:
            out = np.maximum(out, 0.0)
        return out

    def forecast(self, context: np.ndarray, horizon: int) -> np.ndarray:
        ctx = np.asarray(context, dtype=float)
        return np.stack([self._one(ctx[i], horizon) for i in range(ctx.shape[0])])


class TimestralForecaster:
    """Adapter on mistralai/timestral (CPU). Measured on 4 vCPU: 209M loads in 2 s from cache and
    forecasts 27 series x 576 points in about 1.8 s; 5M does it in 0.1 s."""

    def __init__(self, model_id: str = "mistralai/Timestral-5M"):
        import os
        # The Xet transfer client goes through cas-server.xethub.hf.co, which restrictive proxies
        # block; the plain HTTPS download (via the HF CDN) works everywhere.
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        from timestral import TimestralForecaster as _TF
        self.model_id = model_id
        self.model = _TF.from_pretrained(model_id)
        tail = model_id.rsplit("-", 1)[-1]
        self.size = tail
        self.name = f"Timestral-{tail}"

    def forecast(self, context: np.ndarray, horizon: int) -> np.ndarray:
        ctx = np.asarray(context, dtype=np.float32)
        fc = self.model.forecast(ctx, prediction_length=horizon)
        qs = []
        for q in (0.1, 0.5, 0.9):
            a = fc.quantile(q)
            a = a.detach().cpu().numpy() if hasattr(a, "detach") else np.asarray(a)
            qs.append(a.reshape(ctx.shape[0], horizon))
        out = np.stack(qs, axis=-1).astype(float)
        out[..., 0] = np.minimum(out[..., 0], out[..., 1])
        out[..., 2] = np.maximum(out[..., 2], out[..., 1])
        if np.nanmin(ctx) >= 0:
            out = np.maximum(out, 0.0)
        return out


def _load_with_timeout(model_id: str, timeout: float) -> TimestralForecaster:
    import threading
    box: dict = {}

    def run():
        try:
            box["f"] = TimestralForecaster(model_id)
        except BaseException as e:  # noqa: BLE001
            box["e"] = e
    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(timeout)
    if "f" in box:
        return box["f"]
    raise box.get("e") or TimeoutError(f"model load > {timeout}s (download blocked?)")


_forecaster: Forecaster | None = None


def get_forecaster(force_reload: bool = False) -> Forecaster:
    global _forecaster
    if _forecaster is not None and not force_reload:
        return _forecaster
    from sentinelle.config import get_settings
    s = get_settings()
    f: Forecaster
    if not s.timestral_enabled:
        log.warning("Timestral disabled by settings -> mock-seasonal")
        f = MockSeasonalForecaster()
    else:
        try:
            import timestral  # noqa: F401
            t0 = time.time()
            f = _load_with_timeout(s.timestral_model, 40.0)
            log.info("Timestral %s loaded in %.1fs", s.timestral_model, time.time() - t0)
        except Exception as e:  # ImportError, download failure, OOM ...
            log.warning("Timestral unavailable (%s: %s) -> mock-seasonal", type(e).__name__, e)
            f = MockSeasonalForecaster()
    _forecaster = f
    return f
