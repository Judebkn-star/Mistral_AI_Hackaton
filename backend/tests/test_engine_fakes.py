import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace


from sentinelle.config import Settings
from sentinelle.engine.bus import EventBus
from sentinelle.engine.runner import Engine
from sentinelle.models import (Band, Cause, Decision, Event, ForecastRange,
                               ForecastResult, ForecastPoint, Incident,
                               InvestigationSummary, PlanStep)

T0 = datetime(2026, 1, 1)


def make_fakes():
    state = {"injected": False, "fixed": False, "detected": False}

    class Store:
        def query(self, sql, params=None):
            return [{"n": 1}]

        def command(self, sql):
            pass

        def insert(self, table, rows):
            pass

    store = Store()
    scenarios = SimpleNamespace(
        reset_live=lambda s, t: state.update(injected=False, fixed=False, detected=False),
        start=lambda s, sc, t: (state.update(injected=True, fixed=False), "inj1")[1],
        active_injections=lambda s: [{"injection_id": "inj1"}] if state["injected"] else [],
        tick_statements=lambda b, a: [],
        apply_action=lambda s, i, a, t, service=None: (state.update(fixed=True), True)[1],
    )

    def latest_points(s, now):
        out = state["injected"] and not state["fixed"]
        return [{"service": "payment", "metric": "error_rate", "ts": now, "value": 0.3 if out else 0.01,
                 "q10": 0.0, "q50": 0.01, "q90": 0.03, "out": out}]

    def detect(s, now, score, consec):
        if state["injected"] and not state["fixed"] and not state["detected"]:
            state["detected"] = True
            return [Incident(incident_id="inc1", service="payment", metric="error_rate", ts=now, value=0.3,
                             band=Band(q10=0, q50=0.01, q90=0.03), score=0.9, detected_at=now)]
        return []

    queries = SimpleNamespace(
        history_bounds=lambda s: (T0, T0 + timedelta(days=4)),
        latest_points=latest_points, detect=detect,
        series=lambda s, svc, m, a, b: ("SELECT 1", [{"ts": a, "value": 1.0}]),
        forecast_band=lambda s, svc, m, a, b: ("SELECT 2", [{"ts": b, "q10": 0, "q50": 1, "q90": 2}]),
    )

    def refresh(s, f, now, h, frozen=None):
        return [ForecastResult(service="payment", metric="error_rate", made_at=now, model="fake",
                               model_size="n/a", points=[ForecastPoint(ts=now, q10=0, q50=1, q90=2)])]

    async def run_investigation(incident, ctx):
        iid = "inv1"
        plan = [PlanStep(step=1, title="t", actor="orchestrator")]
        now = datetime.now()
        await ctx.emit(Event(type="investigation_started", ts=now, data={
            "investigation_id": iid, "incident": incident.model_dump(mode="json"),
            "plan": [p.model_dump() for p in plan], "llm_mode": "rules"}))
        dec = Decision(action="rollback", target={"service": "payment", "to_version": "v2.2"},
                       cause=Cause(service="payment", dimension="version", value="v2.3", summary="x"),
                       range=ForecastRange(service="payment", metric="error_rate", horizon_minutes=60,
                                           if_nothing=Band(q10=0, q50=1, q90=2), unit="%"),
                       notify=["équipe paiement"], headline="h")
        await ctx.emit(Event(type="decision", ts=now, data={
            "investigation_id": iid, "outcome": "agreed", "decision": dec.model_dump(mode="json")}))
        await ctx.emit(Event(type="approval_requested", ts=now,
                             data={"investigation_id": iid, "mobile_path": "/m/inv1"}))
        return None

    deps = SimpleNamespace(
        get_store=lambda ro=False: store, init_schema=lambda s: None, seed=lambda *a, **k: None,
        queries=queries, scenarios=scenarios, get_forecaster=lambda: SimpleNamespace(name="fake", size="n/a"),
        refresh_forecasts=refresh, run_investigation=run_investigation, context_cls=SimpleNamespace)
    return deps


