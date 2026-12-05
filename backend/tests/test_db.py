import importlib
from datetime import timedelta

import pytest

from sentinelle.db.store import StoreError


@pytest.fixture(scope="module")
def env(tmp_path_factory, monkeypatch_module=None):
    import os
    path = tmp_path_factory.mktemp("chdb")
    os.environ["CHDB_PATH"] = str(path)
    from sentinelle import config
    config.get_settings.cache_clear()
    from sentinelle.db import store as st
    st._stores.clear()
    st._chdb_session = None
    from sentinelle.db import queries as q, scenarios as sc, seed
    from sentinelle.db.store import get_store
    s = get_store()
    seed.seed(s, days=3)
    a, b = q.history_bounds(s)
    start = a + timedelta(days=2)
    sc.reset_live(s, start)
    yield dict(s=s, q=q, sc=sc, start=start, ro=get_store(readonly=True))


def tick(env, now, n=1):
    s, sc = env["s"], env["sc"]
    for k in range(n):
        for st in sc.tick_statements(now + timedelta(minutes=5 * k), sc.active_injections(s)):
            s.command(st)


def test_seed_counts(env):
    s = env["s"]
    r = s.query("SELECT uniqExact(service) a, uniqExact(host) h FROM sentinelle.requests_5m_history")[0]
    assert r["a"] == 9 and r["h"] == 27
    assert s.query("SELECT count() c FROM sentinelle.events_history")[0]["c"] >= 6


def test_tick_copies_bucket(env):
    s = env["s"]
    s.command("TRUNCATE TABLE sentinelle.requests_5m")
    tick(env, env["start"])
    live = s.query("SELECT count() c FROM sentinelle.requests_5m")[0]["c"]
    hist = s.query("SELECT count() c FROM sentinelle.requests_5m_history WHERE ts = %(t)s", {"t": env["start"]})[0]["c"]
    assert live == hist > 0


def test_payment_injection_and_fix(env):
    s, q, sc, start = env["s"], env["q"], env["sc"], env["start"]
    sc.reset_live(s, start)
    iid = sc.start(s, "payment_v23", start)
    tick(env, start, 4)
    _, rows = q.slice_breakdown(s, "payment", "error_rate", "host", start)
    by = {r["value"]: r["incident"] for r in rows}
    assert by["payment-1"] > 0.2 and by["payment-2"] > 0.2 and by["payment-3"] < 0.05
    _, rows = q.slice_breakdown(s, "payment", "error_rate", "version", start)
    assert {r["value"] for r in rows} == {"v2.3", "v2.2"}
    _, ch = q.recent_changes(s, start + timedelta(minutes=15), service="payment")
    assert ch and ch[0]["version"] == "v2.3"
    assert sc.apply_action(s, iid, "scale_up", start) is False
    assert sc.apply_action(s, iid, "rollback", start + timedelta(minutes=15)) is True
    assert sc.active_injections(s) == []
    assert sc.truth(s, iid)["value"] == "v2.3"
    tick(env, start + timedelta(minutes=20))
    rows = s.query("SELECT sum(errors)/sum(requests) e FROM sentinelle.requests_5m WHERE service='payment' AND ts=%(t)s",
                   {"t": start + timedelta(minutes=20)})
    assert rows[0]["e"] < 0.05


def test_spike_not_fixed_by_rollback(env):
    s, sc, start = env["s"], env["sc"], env["start"]
    sc.reset_live(s, start)
    iid = sc.start(s, "spike_after_deploy", start)
    assert sc.apply_action(s, iid, "rollback", start) is False
    assert sc.apply_action(s, iid, "scale_up", start) is True
    assert sc.active_injections(s)[0]["mode"] == "traffic_only"


def test_detect_after_injection(env):
    from sentinelle.forecast import MockSeasonalForecaster, refresh_forecasts
    s, q, sc, start = env["s"], env["q"], env["sc"], env["start"]
    sc.reset_live(s, start)
    now = start - timedelta(minutes=5)
    f = MockSeasonalForecaster()
    refresh_forecasts(s, f, now, 12)
    found = None
    inj_at = start + timedelta(minutes=5 * 4)
    for k in range(12):
        now += timedelta(minutes=5)
        if now == inj_at:
            sc.start(s, "payment_v23", now)
        tick(env, now)
        if k % 6 == 0:
            refresh_forecasts(s, f, now, 12)
        inc = [i for i in q.detect(s, now) if i.service == "payment"]
        if inc and now >= inj_at:
            found = (now, inc[0])
            break
    assert found and found[0] - inj_at <= timedelta(minutes=15)
    assert found[1].metric == "error_rate" and found[1].score > 0.5


def test_detect_ignores_low_volume_error_rate(env):
    s, q, sc, start = env["s"], env["q"], env["sc"], env["start"]
    sc.reset_live(s, start)
    t0, t1 = start, start + timedelta(minutes=5)
    s.insert("requests_5m", [
        dict(ts=t0, service="payment", endpoint="/charge", version="v2.2", region="eu-west", host="payment-1",
             requests=20, errors=8, p95_ms=300.0),
        dict(ts=t1, service="payment", endpoint="/charge", version="v2.2", region="eu-west", host="payment-1",
             requests=20, errors=8, p95_ms=300.0),
    ])
    s.insert("forecasts", [
        dict(made_at=t0 - timedelta(minutes=5), ts=t0, step=1, service="payment", metric="error_rate",
             q10=0.002, q50=0.005, q90=0.01, model="mock-seasonal", model_size="n/a"),
        dict(made_at=t0 - timedelta(minutes=5), ts=t1, step=2, service="payment", metric="error_rate",
             q10=0.002, q50=0.005, q90=0.01, model="mock-seasonal", model_size="n/a"),
    ])
    inc = [i for i in q.detect(s, t1) if i.service == "payment" and i.metric == "error_rate"]
    assert inc == []


def test_ro_guard(env):
    ro = env["ro"]
    assert ro.query("SELECT count() c FROM sentinelle.requests_5m")[0]["c"] >= 0
    assert len(ro.query("SELECT * FROM sentinelle.metrics_5m")) <= 200
    for bad in ["INSERT INTO sentinelle.events VALUES (1)",
                "SELECT * FROM sentinelle.requests_5m_history",
                "SELECT * FROM sentinelle_admin.injections",
                "SELECT * FROM system.tables",
                "SELECT * FROM events; DROP TABLE events",
                "SELECT * FROM sentinelle.events e JOIN sentinelle.events_history h ON 1",
                "SELECT * FROM requests_5m, sentinelle_admin.injections",
                "SELECT * FROM requests_5m r,sentinelle_admin.injections i WHERE 1",
                "SELECT * FROM requests_5m AS r, (SELECT 1) x, sentinelle.requests_5m_history"]:
        with pytest.raises(StoreError):
            ro.query(bad)
    with pytest.raises(StoreError):
        ro.command("TRUNCATE TABLE sentinelle.events")


def test_action_must_target_the_right_service(env):
    """Two outages at once: a rollback aimed at cart fixes cart, never payment."""
    from types import SimpleNamespace
    from sentinelle.engine import sandbox
    from sentinelle.models import Decision
    s, sc, start = env["s"], env["sc"], env["start"]
    sc.reset_live(s, start)
    pay = sc.start(s, "payment_v23", start)
    cart = sc.start(s, "cart_slow", start + timedelta(minutes=5))
    assert sc.apply_action(s, pay, "rollback", start, service="cart") is False
    zero = {"q10": 0, "q50": 0, "q90": 0}
    d = Decision.model_validate({
        "action": "rollback", "target": {"service": "cart"},
        "cause": {"service": "cart", "dimension": "config", "value": None, "change": "", "summary": ""},
        "range": {"service": "cart", "metric": "p95_ms", "horizon_minutes": 60, "if_nothing": zero, "unit": "ms"},
        "impact": {"label": "x", "if_nothing": zero, "saved_if_action": zero},
        "evidence": [], "notify": [], "headline": "x"})
    assert sandbox.execute(SimpleNamespace(scenarios=sc), s, d, start + timedelta(minutes=10)) is True
    active = {r["injection_id"] for r in sc.active_injections(s)}
    assert active == {pay} and cart not in active


def test_frozen_band_keeps_outage_out(env):
    """An outage that lasts across refreshes must stay out of band for its service."""
    from sentinelle.forecast import MockSeasonalForecaster, refresh_forecasts
    s, q, sc, start = env["s"], env["q"], env["sc"], env["start"]
    sc.reset_live(s, start)
    f = MockSeasonalForecaster()
    refresh_forecasts(s, f, start - timedelta(minutes=5), 12)
    sc.start(s, "payment_v23", start)
    freeze = {"payment": start - timedelta(minutes=5)}
    now = start
    for k in range(18):  # 90 min of outage, 3 refreshes
        now = start + timedelta(minutes=5 * k)
        tick(env, now)
        if k % 6 == 5:
            refresh_forecasts(s, f, now, 12, frozen=freeze)
    pts = [p for p in q.latest_points(s, now) if p["service"] == "payment" and p["metric"] == "error_rate"]
    assert pts and pts[0]["out"], pts
    sc.reset_live(s, start)


def test_frozen_forecast_failure_keeps_other_bands(env):
    """If the long frozen forecast fails, every service still gets a band."""
    from sentinelle.forecast import MockSeasonalForecaster, refresh_forecasts
    s, start = env["s"], env["start"]

    class Picky(MockSeasonalForecaster):
        def forecast(self, context, horizon):
            if horizon > 12:
                raise RuntimeError("horizon too long")
            return super().forecast(context, horizon)

    res = refresh_forecasts(s, Picky(), start, 12, frozen={"payment": start - timedelta(minutes=30)})
    got = {(r.service, r.metric) for r in res if r.points}
    assert ("payment", "error_rate") in got and len(got) == 27
