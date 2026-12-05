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
        raise HTTPException(422, "métrique inconnue")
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
        raise HTTPException(422, "scénario inconnu")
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
        raise HTTPException(404, "enquête inconnue")
    return inv.model_dump(mode="json")


@app.post("/api/investigations/{iid}/approve")
async def approve(request: Request, iid: str, body: dict = Body(...)):
    answer = body.get("answer")
    if answer not in ("yes", "no"):
        raise HTTPException(422, "réponse attendue : yes ou no")
    try:
        status = await get_engine(request).approve(iid, answer)
    except KeyError:
        raise HTTPException(404, "enquête inconnue")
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


def _fmt(v, suffix="", nd=1):
    if v is None:
        return "—"
    if isinstance(v, (int, float)):
        return f"{v:.{nd}f}".rstrip("0").rstrip(".") + suffix
    return str(v)


def build_numbers(backtest, ev) -> list[dict]:
    lead = _find(backtest, "lead_time_min", "lead_time_minutes", "mean_lead_time_min", "lead_time")
    cause = _find(ev, "cause_found_rate", "cause_correct_rate", "cause_accuracy", "accuracy")
    n_runs = _find(ev, "n_runs", "runs", "n")
    cost = _find(ev, "avg_cost_usd", "mean_cost_usd", "cost_usd")
    dur = _find(ev, "avg_latency_s", "mean_latency_s", "avg_duration_s", "latency_s")
    saved = _find(ev, "payments_saved", "payments_saved_per_hour", "saved_payments")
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
    return [
        {"key": "lead_time", "label": "Avance sur la panne", "value": _fmt(lead, " min", 0),
         "detail": "Délai entre l'alerte de Sentinelle et la panne visible, sur la fenêtre jamais vue."},
        {"key": "cause_found", "label": "Cause trouvée", "value": cause_val,
         "detail": f"Sur {n_runs} enquêtes évaluées." if n_runs is not None else "Sur les enquêtes évaluées."},
        {"key": "cost_duration", "label": "Coût et durée d'une enquête", "value": cd,
         "detail": "Moyenne par enquête, de la détection à la proposition."},
        {"key": "payments_saved", "label": "Paiements sauvés", "value": _fmt(saved, "", 0),
         "detail": "Paiements évités en échec grâce à l'action validée, estimation."},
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
