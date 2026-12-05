import os
os.environ.setdefault("TIMESTRAL_ENABLED", "false")
import numpy as np

from sentinelle.forecast import MockSeasonalForecaster, get_forecaster


def test_mock_shape_and_nan_safe():
    t = np.arange(576)
    x = 10 + 5 * np.sin(2 * np.pi * t / 288) + np.random.default_rng(0).normal(0, 0.3, 576)
    ctx = np.stack([x, np.full(576, np.nan), np.r_[np.full(500, np.nan), x[500:]]])
    out = MockSeasonalForecaster().forecast(ctx, 12)
    assert out.shape == (3, 12, 3)
    assert not np.isnan(out).any()
    assert (out[..., 0] <= out[..., 1]).all() and (out[..., 1] <= out[..., 2]).all()
    truth = 10 + 5 * np.sin(2 * np.pi * (576 + np.arange(12)) / 288)
    assert np.abs(out[0, :, 1] - truth).mean() < 1.0


def test_get_forecaster_returns_something():
    f = get_forecaster()
    assert f.name and f.size
