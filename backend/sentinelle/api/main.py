"""FastAPI app: REST routes + SSE stream + static front (docs/CONTRATS.md, section 7)."""
from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sse_starlette.sse import EventSourceResponse

from sentinelle.config import ROOT, get_settings
from sentinelle.engine.runner import Engine
from sentinelle.models import METRIC_UNITS

log = logging.getLogger("sentinelle.api")
SCENARIOS = ("payment_v23", "cart_slow", "spike_after_deploy")
DIST = ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = None
    if os.environ.get("SENTINELLE_NO_ENGINE") != "1" and getattr(app.state, "engine", None) is None:
        engine = Engine()
        app.state.engine = engine
        await engine.start()
    try:
        yield
    finally:
        if engine:
            await engine.stop()


app = FastAPI(title="Sentinelle", lifespan=lifespan)
app.state.engine = None
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"],
                   allow_methods=["*"], allow_headers=["*"])


def get_engine(request: Request) -> Engine:
    eng = request.app.state.engine
    if eng is None:
        raise HTTPException(503, "moteur indisponible")
    return eng


@app.get("/api/health")
async def health(request: Request):
    s = get_settings()
    eng = request.app.state.engine
    fc = getattr(eng, "forecaster", None) if eng else None
    return {
        "db": s.db_mode, "llm": s.llm_mode,
        "forecaster": getattr(fc, "name", "n/a"), "tracing": s.tracing_mode,
        "sim_now": eng.sim_now().isoformat() if eng else None,
        "public_url": s.public_url,
        # "agent" : utilisateur en lecture seule ; "guarded" : connexion agent impossible, vue filtrée du store admin
        "agent_db": "guarded" if getattr(eng, "ro_degraded", False) else "agent",
    }


@app.get("/api/services")
async def services(request: Request):
    eng = get_engine(request)
    out: dict[str, dict] = {}
    for p in eng.last_points:
        e = out.setdefault(p["service"], {"service": p["service"], "status": "ok", "metrics": {}})
        e["metrics"][p["metric"]] = p["value"]
    for svc in eng.active_incidents:
        out.setdefault(svc, {"service": svc, "status": "ok", "metrics": {}})["status"] = "incident"
    return sorted(out.values(), key=lambda x: x["service"])


@app.get("/api/series")
async def series(request: Request, service: str, metric: str, hours: float = Query(6, gt=0, le=48)):
    eng = get_engine(request)
    if metric not in METRIC_UNITS:
        raise HTTPException(422, "unknown metric")
    q = eng.deps.queries
    end = eng.sim_now()
    start = end - timedelta(hours=hours)
    _, rows = await eng.db(q.series, eng.store, service, metric, start, end)
    try:
        _, band = await eng.db(q.forecast_band, eng.store, service, metric,
                               end - timedelta(minutes=5), end + timedelta(hours=1, minutes=5))
    except Exception:
        log.warning("forecast band failed", exc_info=True)
        band = []
    return {
        "service": service, "metric": metric, "unit": METRIC_UNITS[metric],
        "model": getattr(eng.forecaster, "name", "n/a"),
        "points": [{"ts": r["ts"], "value": r["value"]} for r in rows],
        "forecast": [{"ts": r["ts"], "q10": r["q10"], "q50": r["q50"], "q90": r["q90"]} for r in band],
    }


@app.post("/api/demo/inject")
async def inject(request: Request, body: dict = Body(...)):
    eng = get_engine(request)
    scenario = body.get("scenario")
    if scenario not in SCENARIOS:
        raise HTTPException(422, "unknown scenario")
    return await eng.inject(scenario)


@app.post("/api/demo/reset")
async def reset(request: Request):
    await get_engine(request).reset()
    return {}


@app.get("/api/investigations")
async def investigations(request: Request):
    return [i.model_dump(mode="json") for i in get_engine(request).list_investigations()]


@app.get("/api/investigations/{iid}")
async def investigation(request: Request, iid: str):
    inv = get_engine(request).investigations.get(iid)
    if inv is None:
        raise HTTPException(404, "unknown investigation")
    return inv.model_dump(mode="json")


@app.post("/api/investigations/{iid}/approve")
async def approve(request: Request, iid: str, body: dict = Body(...)):
    answer = body.get("answer")
    if answer not in ("yes", "no"):
        raise HTTPException(422, "expected answer: yes or no")
    try:
        status = await get_engine(request).approve(iid, answer)
    except KeyError:
        raise HTTPException(404, "unknown investigation")
    return {"status": status}


def _load_json(name: str):
    p = ROOT / "docs" / name
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def _find(d, *names):
    """First value for any of `names` found recursively in dicts/lists."""
    if isinstance(d, dict):
        for n in names:
            if n in d and d[n] is not None:
                return d[n]
        for v in d.values():
            r = _find(v, *names)
            if r is not None:
                return r
    elif isinstance(d, list):
        for v in d:
            r = _find(v, *names)
            if r is not None:
                return r
    return None


def _find_scalar(d, *names):
    """First scalar (int/float/str) value for any of `names` found recursively in dicts/lists."""
    if isinstance(d, dict):
        for n in names:
            v = d.get(n)
            if isinstance(v, (int, float, str)):
                return v
        for v in d.values():
            r = _find_scalar(v, *names)
            if r is not None:
                return r
    elif isinstance(d, list):
        for v in d:
            r = _find_scalar(v, *names)
            if r is not None:
                return r
    return None


def _fmt(v, suffix="", nd=1):
    if v is None:
        return "—"
    if isinstance(v, (int, float)):
        s = f"{v:.{nd}f}"
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        return s + suffix
    return str(v)


def build_numbers(backtest, ev) -> list[dict]:
    lead = _find_scalar(backtest, "lead_time_min", "mean_lead_time_min", "lead_time")
    if lead is None and isinstance(backtest, dict):
        ltm = backtest.get("lead_time_minutes")
        if isinstance(ltm, (int, float, str)):
            lead = ltm
        elif isinstance(ltm, dict):
            means = [v["mean"] for v in ltm.values() if isinstance(v, dict) and isinstance(v.get("mean"), (int, float))]
            if means:
                lead = sum(means) / len(means)
    cause = _find_scalar(ev, "cause_found_rate", "cause_correct_rate", "cause_accuracy", "accuracy")
    n_runs = _find_scalar(ev, "n_runs", "n")
    if isinstance(ev, dict):
        cc = ev.get("cause_correct")
        if isinstance(cc, dict) and isinstance(cc.get("x"), (int, float)) and isinstance(cc.get("y"), (int, float)) and cc["y"] > 0:
            if cause is None:
                cause = cc["x"] / cc["y"]
            if n_runs is None:
                n_runs = int(cc["y"])
        if n_runs is None and isinstance(ev.get("runs"), list):
            n_runs = len(ev["runs"])
    cost = _find_scalar(ev, "avg_cost_usd", "mean_cost_usd", "cost_usd")
    dur = _find_scalar(ev, "avg_latency_s", "mean_latency_s", "avg_duration_s", "latency_s")
    if dur is None:
        dur_ms = _find_scalar(ev, "avg_latency_ms", "mean_latency_ms")
        if isinstance(dur_ms, (int, float)):
            dur = dur_ms / 1000.0
    saved = _find_scalar(ev, "payments_saved", "payments_saved_per_hour", "saved_payments")
    if saved is None:
        saved = _find_scalar(backtest, "payments_saved", "payments_saved_per_hour", "saved_payments")
    if saved is None and isinstance(backtest, dict) and isinstance(backtest.get("payments_saved"), dict):
        ps = backtest["payments_saved"]
        if isinstance(ps.get("real_saved"), (int, float)):
            saved = ps["real_saved"]
        elif isinstance(ps.get("q50"), (int, float)) and ps["q50"] > 0:
            saved = ps["q50"]
    cause_val = "—"
    if isinstance(cause, (int, float)):
        cause_val = f"{cause * 100:.0f} %" if cause <= 1 else f"{cause:.0f} %"
    elif cause is not None:
        cause_val = str(cause)
    cd = "—"
    if cost is not None or dur is not None:
        parts = []
        if cost is not None:
            parts.append(_fmt(cost, " $", 3))
        if dur is not None:
            parts.append(_fmt(dur, " s", 0))
        cd = " · ".join(parts)
    saved_detail = "Failed payments avoided thanks to the approved action, estimate."
    if isinstance(backtest, dict) and isinstance(backtest.get("payments_saved"), dict):
        ps = backtest["payments_saved"]
        if isinstance(ps.get("q10"), (int, float)) and isinstance(ps.get("q90"), (int, float)) and ps.get("q90", 0) > 0:
            saved_detail = f"Forecast without action: q50 {_fmt(ps.get('q50'), '', 0)} (q10 {_fmt(ps['q10'], '', 0)} – q90 {_fmt(ps['q90'], '', 0)})."
    return [
        {"key": "lead_time", "label": "Lead over the outage", "value": _fmt(lead, " min", 0),
         "detail": "Time between the Sentinelle alert and the visible outage, on a window it had never seen."},
        {"key": "cause_found", "label": "Cause found", "value": cause_val,
         "detail": f"Over {n_runs} evaluated investigations." if n_runs is not None else "Over the evaluated investigations."},
        {"key": "cost_duration", "label": "Cost and duration of one investigation", "value": cd,
         "detail": "Average per investigation, from detection to proposal."},
        {"key": "payments_saved", "label": "Payments saved", "value": _fmt(saved, "", 0),
         "detail": saved_detail},
    ]


@app.get("/api/results")
async def results():
    bt = _load_json("resultats_backtest.json")
    ev = _load_json("resultats_eval.json")
    return {"backtest": bt, "eval": ev, "numbers": build_numbers(bt, ev)}


@app.get("/api/stream")
async def stream(request: Request):
    eng = get_engine(request)
    q = eng.bus.subscribe()

    async def gen():
        try:
            while True:
                ev = await q.get()
                yield {"data": ev.model_dump_json()}
        except asyncio.CancelledError:
            pass
        finally:
            eng.bus.unsubscribe(q)

    return EventSourceResponse(gen(), ping=15)


if DIST.is_dir():
    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(404)
        target = (DIST / full_path).resolve()
        if full_path and target.is_file() and DIST.resolve() in target.parents:
            return FileResponse(target)
        return FileResponse(DIST / "index.html")
