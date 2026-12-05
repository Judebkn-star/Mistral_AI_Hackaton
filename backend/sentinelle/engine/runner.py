"""Simulation engine: replay tick loop, detection, investigations, sandbox actions."""
from __future__ import annotations

import asyncio
import inspect
import logging
import threading
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

from sentinelle.config import Settings, get_settings
from sentinelle.db.store import GuardedStore
from sentinelle.engine import sandbox
from sentinelle.engine.bus import EventBus
from sentinelle.models import (AgentMessage, Decision, Event, Incident,
                               InvestigationSummary, PlanStep)

log = logging.getLogger("sentinelle.engine")
STEP = timedelta(minutes=5)


def default_deps() -> SimpleNamespace:
    from sentinelle import db, forecast
    from sentinelle.agents import pipeline
    from sentinelle.db import queries, scenarios, seed
    return SimpleNamespace(
        get_store=db.get_store, init_schema=db.init_schema, seed=seed, queries=queries,
        scenarios=scenarios, get_forecaster=forecast.get_forecaster,
        refresh_forecasts=forecast.refresh_forecasts,
        run_investigation=pipeline.run_investigation,
        context_cls=pipeline.InvestigationContext,
    )


def _now() -> datetime:
    return datetime.now()


def _ev(type_: str, data: dict[str, Any]) -> Event:
    return Event(type=type_, ts=_now(), data=data)


def _run_seed(deps, store, days: int = 4) -> None:
    seed = deps.seed
    if callable(seed):
        fn = seed
    else:
        fn = next((getattr(seed, n) for n in ("seed", "seed_history", "main", "run") if hasattr(seed, n)), None)
    if fn is None:
        raise RuntimeError("no seed function found in sentinelle.db.seed")
    params = list(inspect.signature(fn).parameters)
    if params and params[0] == "store":
        fn(store, days=days) if "days" in params else fn(store)
    elif params and params[0] == "argv":
        fn(["--days", str(days)])
    elif "days" in params:
        fn(days=days)
    else:
        fn()


class Engine:
    def __init__(self, settings: Settings | None = None, deps: Any = None) -> None:
        self.settings = settings or get_settings()
        self._deps = deps
        self.bus = EventBus()
        self.store = None
        self.ro_store = None
        self.ro_degraded = False
        self.forecaster = None
        self.investigations: dict[str, InvestigationSummary] = {}
        self.active_incidents: dict[str, str] = {}      # service -> incident_id
        self.last_points: list[dict] = []
        self.sim_start: datetime | None = None
        self.hist_end: datetime | None = None
        self.sim_next: datetime | None = None            # next bucket to replay
        self.sim_cur: datetime | None = None             # last replayed bucket
        self.tick_count = 0
        self._watch: dict[str, dict] = {}                # investigation_id -> {service, metric, ok}
        self._freeze: dict[str, tuple[datetime, str]] = {}  # service -> (last bucket before its outage, incident service)
        self._task: asyncio.Task | None = None
        self._inv_task: asyncio.Task | None = None
        self._lock = asyncio.Lock()
        self._dblock = threading.RLock()
        self.ready = asyncio.Event()

    @property
    def deps(self):
        if self._deps is None:
            self._deps = default_deps()
        return self._deps

    # ---- helpers ----
    def sim_now(self) -> datetime:
        return self.sim_cur or self.sim_start or datetime(2000, 1, 1)

    def _locked(self, fn, *a, **kw):
        with self._dblock:
            return fn(*a, **kw)

    async def db(self, fn, *a, **kw):
        return await asyncio.to_thread(self._locked, fn, *a, **kw)

    def publish(self, type_: str, data: dict[str, Any]) -> None:
        self.bus.publish(_ev(type_, data))

    # ---- lifecycle ----
    async def start(self) -> None:
        d, s = self.deps, self.settings
        self.store = await asyncio.to_thread(d.get_store, False)
        try:
            self.ro_store = await asyncio.to_thread(d.get_store, True)
        except Exception:
            # Never hand the admin store to the agents: wrap it in the read-only guard instead.
            log.exception("read-only store unavailable (check CLICKHOUSE_AGENT_USER/PASSWORD): agents get a guarded view")
            self.ro_store = GuardedStore(self.store)
            self.ro_degraded = True
        await self.db(d.init_schema, self.store)
        n = await self.db(lambda: self.store.query("SELECT count() AS n FROM sentinelle.requests_5m_history"))
        if not n or int(list(n[0].values())[0]) == 0:
            log.info("seeding history")
            await self.db(_run_seed, d, self.store, 4)
        self.forecaster = await asyncio.to_thread(d.get_forecaster)
        await self._init_clock()
        await self.db(d.scenarios.reset_live, self.store, self.sim_start)
        self.sim_next = self.sim_start
        await self._refresh_forecast()
        await self._load_points()
        self.ready.set()
        self._task = asyncio.create_task(self._loop())

    async def _load_points(self) -> None:
        try:
            self.last_points = await self.db(self.deps.queries.latest_points, self.store, self.sim_start)
        except Exception:
            log.warning("initial points unavailable", exc_info=True)
            self.last_points = []

    async def _init_clock(self) -> None:
        start, end = await self.db(self.deps.queries.history_bounds, self.store)
        self.hist_end = end
        self.sim_start = start + timedelta(days=2)
        self.sim_cur = None

    async def stop(self) -> None:
        for t in (self._task, self._inv_task):
            if t and not t.done():
                t.cancel()
        for t in (self._task, self._inv_task):
            if t:
                try:
                    await t
                except BaseException:
                    pass
        self._task = self._inv_task = None

    # ---- tick loop ----
    async def _loop(self) -> None:
        while True:
            t0 = asyncio.get_event_loop().time()
            try:
                async with self._lock:
                    await self._tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("tick failed")
            dt = asyncio.get_event_loop().time() - t0
            await asyncio.sleep(max(0.0, self.settings.tick_seconds - dt))

    async def _refresh_forecast(self) -> None:
        s = self.settings
        base = self.sim_cur or (self.sim_start - STEP)
        # Services with an open incident keep a band forecast from before the outage.
        self._freeze = {k: v for k, v in self._freeze.items() if v[1] in self.active_incidents}
        kw = {"frozen": {k: v[0] for k, v in self._freeze.items()}} if self._freeze else {}
        res = await self.db(self.deps.refresh_forecasts, self.store, self.forecaster,
                            base, s.forecast_horizon_steps, **kw)
        if not res:
            return
        series = [{"service": r.service, "metric": r.metric,
                   "points": [p.model_dump(mode="json") for p in r.points]} for r in res]
        self.publish("forecast", {
            "made_at": res[0].made_at.isoformat(), "model": res[0].model,
            "model_size": res[0].model_size, "series": series})

    def _replay(self, bucket: datetime) -> None:
        d = self.deps
        actives = d.scenarios.active_injections(self.store)
        for stmt in d.scenarios.tick_statements(bucket, actives):
            self.store.command(stmt)

    async def _tick(self) -> None:
        d, s = self.deps, self.settings
        if self.sim_next is None or self.hist_end is None:
            return
        if self.sim_next >= self.hist_end:
            await self._reset_state()
            return
        bucket = self.sim_next
        await self.db(self._replay, bucket)
        self.sim_cur = bucket
        self.sim_next = bucket + STEP
        self.tick_count += 1
        if self.tick_count % s.forecast_every_ticks == 0:
            try:
                await self._refresh_forecast()
            except Exception:
                log.exception("forecast failed")
        points = await self.db(d.queries.latest_points, self.store, self.sim_cur)
        self.last_points = points
        self.publish("tick", {"sim_now": self.sim_cur.isoformat(), "points": _jsonable(points)})
        await self._check_resolved(points)
        incidents = await self.db(d.queries.detect, self.store, self.sim_cur,
                                  s.detect_score, s.detect_consecutive)
        for inc in incidents or []:
            if inc.service in self.active_incidents:
                continue
            owner = self._freeze.get(inc.service, (None, None))[1]
            if owner in self.active_incidents:
                continue  # a downstream symptom of an open incident, not a new incident
            await self._new_incident(inc)

    async def _new_incident(self, inc: Incident) -> None:
        if self._inv_task and not self._inv_task.done():
            log.info("investigation already running, deferring incident %s (%s)", inc.incident_id, inc.service)
            return
        self.active_incidents[inc.service] = inc.incident_id
        # Freeze the band of the incident service and of every service out of band with it (a downstream
        # symptom such as checkout), from the last bucket before the outage: no refresh absorbs it.
        t_freeze = inc.ts - STEP
        for svc in {inc.service} | {p["service"] for p in self.last_points if p.get("out")}:
            self._freeze.setdefault(svc, (t_freeze, inc.service))
        try:
            await self.db(self.store.insert, "anomalies", [{
                "detected_at": inc.detected_at, "ts": inc.ts, "service": inc.service,
                "metric": inc.metric, "value": inc.value, "q10": inc.band.q10,
                "q50": inc.band.q50, "q90": inc.band.q90, "score": inc.score}])
        except Exception:
            log.warning("could not store anomaly", exc_info=True)
        self.publish("incident", inc.model_dump(mode="json"))
        self._inv_task = asyncio.create_task(self._investigate(inc))

    # ---- investigations ----
    async def _emit(self, ev: Event) -> None:
        try:
            self._track(ev)
        except Exception:
            log.exception("tracking event failed")
        self.bus.publish(ev)

    def _track(self, ev: Event) -> None:
        data, t = ev.data, ev.type
        iid = data.get("investigation_id")
        if t == "investigation_started":
            self.investigations[iid] = InvestigationSummary(
                investigation_id=iid, incident=Incident.model_validate(data["incident"]),
                status="running", plan=[PlanStep.model_validate(p) for p in data.get("plan", [])],
                started_at=ev.ts, llm_mode=data.get("llm_mode", "rules"))
            return
        inv = self.investigations.get(iid)
        if not inv:
            return
        if t == "plan_step":
            for p in inv.plan:
                if p.step == data["step"]:
                    p.status = data["status"]
        elif t == "agent_message":
            inv.messages.append(AgentMessage.model_validate(data))
        elif t == "decision":
            inv.outcome = data.get("outcome")
            inv.decision = Decision.model_validate(data["decision"])
        elif t == "approval_requested":
            inv.status = "awaiting_approval"
            for k in ("cost_usd", "latency_ms", "trace_url"):
                if data.get(k) is not None:
                    setattr(inv, k, data[k])

    async def _investigate(self, inc: Incident) -> None:
        d = self.deps
        ctx = d.context_cls(store=self.store, ro_store=self.ro_store, forecaster=self.forecaster,
                            settings=self.settings, sim_now=self.sim_now, emit=self._emit)
        try:
            summary = await d.run_investigation(inc, ctx)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("investigation failed")
            for inv in self.investigations.values():
                if inv.incident.incident_id == inc.incident_id and inv.status == "running":
                    inv.status = "failed"
                    inv.finished_at = _now()
            self.active_incidents.pop(inc.service, None)
            return
        if summary is not None:
            cur = self.investigations.get(summary.investigation_id)
            if cur is None or cur.status in ("running", "awaiting_approval"):
                if cur and cur.messages and not summary.messages:
                    summary.messages = cur.messages
                self.investigations[summary.investigation_id] = summary

    def list_investigations(self) -> list[InvestigationSummary]:
        items = sorted(self.investigations.values(), key=lambda i: i.started_at, reverse=True)
        return [i.model_copy(update={"messages": []}) for i in items]

    # ---- demo controls ----
    async def inject(self, scenario: str) -> dict:
        t0 = self.sim_next or self.sim_now()
        # a new injection is a new incident: free the services whose last investigation was rejected
        for iid, w in list(self._watch.items()):
            if w.get("release_only"):
                del self._watch[iid]
                self.active_incidents.pop(w["service"], None)
        async with self._lock:
            inj_id = await self.db(self.deps.scenarios.start, self.store, scenario, t0)
        data = {"injection_id": inj_id, "scenario": scenario, "sim_time": t0.isoformat()}
        self.publish("injection", data)
        return data

    async def approve(self, investigation_id: str, answer: str) -> str:
        inv = self.investigations.get(investigation_id)
        if inv is None:
            raise KeyError(investigation_id)
        if inv.status != "awaiting_approval":
            return inv.status
        if answer == "no":
            inv.status = "rejected"
            inv.finished_at = _now()
            # The service stays blocked while the metric is still out of band (no re-investigation loop
            # after a "no"), then frees itself once back in band, or right away on a new injection.
            self._watch[investigation_id] = {"service": inv.incident.service, "metric": inv.incident.metric,
                                             "ok": 0, "release_only": True}
            for p in inv.plan:
                if p.step == 8:
                    p.status = "done"
            self.publish("plan_step", {"investigation_id": investigation_id, "step": 8, "status": "done"})
            self.publish("approved", {"investigation_id": investigation_id, "answer": "no"})
            await self._mark_approved(investigation_id, 0)
            return "rejected"
        inv.status = "approved"
        for p in inv.plan:
            if p.step == 8:
                p.status = "done"
        self.publish("plan_step", {"investigation_id": investigation_id, "step": 8, "status": "done"})
        self.publish("approved", {"investigation_id": investigation_id, "answer": "yes"})
        await self._mark_approved(investigation_id, 1)
        dec = inv.decision
        fixed = False
        if dec is not None:
            try:
                async with self._lock:
                    fixed = bool(await self.db(sandbox.execute, self.deps, self.store, dec, self.sim_now()))
            except Exception:
                log.exception("sandbox action failed")
            msgs = sandbox.build_messages(dec)
            self.publish("action_executed", {"investigation_id": investigation_id, "action": dec.action,
                                             "sandbox": True, "fixed": fixed, "messages": msgs})
            text = sandbox.action_text(dec)
            if not fixed and dec.action != "do_nothing":
                text += (" It fixed no active outage (wrong service or wrong action): "
                         "the outage goes on.")
            am = AgentMessage(investigation_id=investigation_id, agent="system", step=8, kind="action",
                              text=text, ts=_now())
            inv.messages.append(am)
            self.publish("agent_message", am.model_dump(mode="json"))
        # Watch for the return to band. An action that fixed nothing only releases the service (on return
        # to band or a new injection), like a rejection: never a "resolved", never a service stuck forever.
        self._watch[investigation_id] = {"service": inv.incident.service,
                                         "metric": inv.incident.metric, "ok": 0,
                                         **({} if fixed or dec is None or dec.action == "do_nothing"
                                            else {"release_only": True})}
        return "approved"

    async def _mark_approved(self, iid: str, val: int) -> None:
        safe = iid.replace("'", "")
        try:
            await self.db(self.store.command,
                          f"ALTER TABLE sentinelle.investigations UPDATE approved = {val} "
                          f"WHERE investigation_id = '{safe}'")
        except Exception:
            log.debug("could not mark approval", exc_info=True)

    async def _check_resolved(self, points: list[dict]) -> None:
        for iid, w in list(self._watch.items()):
            p = next((p for p in points if p["service"] == w["service"] and p["metric"] == w["metric"]), None)
            if p is None:
                continue
            w["ok"] = 0 if p.get("out") else w["ok"] + 1
            if w["ok"] >= 2:
                del self._watch[iid]
                if w.get("release_only"):
                    self.active_incidents.pop(w["service"], None)
                    continue
                inv = self.investigations.get(iid)
                if inv:
                    inv.status = "resolved"
                    inv.finished_at = _now()
                self.active_incidents.pop(w["service"], None)
                self.publish("resolved", {"investigation_id": iid, "service": w["service"],
                                          "metric": w["metric"]})

    async def _reset_state(self) -> None:
        """Clear everything and restart the replay from the sim start. Caller holds _lock or is the loop."""
        if self._inv_task and not self._inv_task.done():
            self._inv_task.cancel()
            try:
                await self._inv_task
            except BaseException:
                pass
        await self._init_clock()
        await self.db(self.deps.scenarios.reset_live, self.store, self.sim_start)
        self.sim_next = self.sim_start
        self.sim_cur = None
        self.tick_count = 0
        self.investigations.clear()
        self.active_incidents.clear()
        self._watch.clear()
        self._freeze.clear()
        self.bus.clear()
        # tells the fronts to drop their series and investigation: sim time jumps back here
        self.publish("reset", {"sim_start": self.sim_start.isoformat()})
        try:
            await self._refresh_forecast()
        except Exception:
            log.exception("forecast failed after reset")
        await self._load_points()

    async def reset(self) -> None:
        async with self._lock:
            await self._reset_state()


def _jsonable(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        out.append({k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in r.items()})
    return out
