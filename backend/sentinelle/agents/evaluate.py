"""cause_correct and the evaluation CLI (filled below)."""
from __future__ import annotations

from sentinelle.models import Decision


def cause_correct(decision: Decision, truth: dict) -> bool:
    """Same service and same action; for a version cause, also the same version."""
    if decision.cause.service != truth.get("service") or decision.action != truth.get("action"):
        return False
    if truth.get("dimension") == "version":
        return decision.cause.value == truth.get("value")
    return True


# ----------------------------------------------------------------------------- CLI
import argparse  # noqa: E402
import asyncio  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import tempfile  # noqa: E402
from datetime import timedelta  # noqa: E402

SCENARIO_NAMES = ["payment_v23", "cart_slow", "spike_after_deploy"]
STEP = timedelta(minutes=5)


async def _one_run(store, forecaster, settings, scenario: str, run: int) -> dict:
    from sentinelle.agents.pipeline import InvestigationContext, run_investigation
    from sentinelle.db import get_store, queries, scenarios
    from sentinelle.forecast.refresh import refresh_forecasts

    first, _end = queries.history_bounds(store)
    t = first + timedelta(days=2)
    scenarios.reset_live(store, t)
    n = 0

    def tick():
        nonlocal t, n
        for sql in scenarios.tick_statements(t, scenarios.active_injections(store)):
            store.command(sql)
        if n % settings.forecast_every_ticks == 0:
            refresh_forecasts(store, forecaster, t)
        cur = t
        t = t + STEP
        n += 1
        return cur

    for _ in range(36):                       # warm-up: 3 simulated hours of normal traffic
        tick()
    inj = scenarios.start(store, scenario, t)
    truth = scenarios.truth(store, inj)
    incident = None
    for _ in range(60):
        now = tick()
        found = queries.detect(store, now, settings.detect_score, settings.detect_consecutive)
        if found:
            incident = found[0]
            break
    if incident is None:
        return {"scenario": scenario, "run": run, "error": "no incident detected", "cause_correct": False}

    async def emit(_e):
        return None

    ctx = InvestigationContext(store=store, ro_store=get_store(True), forecaster=forecaster, settings=settings,
                               sim_now=lambda: now, emit=emit, pace=0.0)
    summary = await run_investigation(incident, ctx)
    ok = bool(summary.decision) and cause_correct(summary.decision, truth)
    return {"scenario": scenario, "run": run, "status": summary.status, "outcome": summary.outcome,
            "action": summary.decision.action if summary.decision else None,
            "cause_service": summary.decision.cause.service if summary.decision else None,
            "truth": truth, "cause_correct": ok, "latency_ms": summary.latency_ms, "cost_usd": summary.cost_usd,
            "trace_url": summary.trace_url, "headline": summary.decision.headline if summary.decision else None,
            "investigation_id": summary.investigation_id}


async def evaluate(runs: int) -> dict:
    from sentinelle.agents.tracing import get_tracer
    from sentinelle.config import get_settings
    from sentinelle.db import get_store, init_schema, seed as seedmod
    from sentinelle.forecast.models import get_forecaster

    settings = get_settings()
    store = get_store()
    init_schema(store)
    seedmod.seed(store, 4)
    forecaster = get_forecaster()
    tracer = get_tracer(settings)
    results = []
    for sc in SCENARIO_NAMES:
        for r in range(runs):
            res = await _one_run(store, forecaster, settings, sc, r)
            print(f"{sc} #{r}: cause_correct={res['cause_correct']} action={res.get('action')} outcome={res.get('outcome')}")
            results.append(res)
            if tracer.enabled and res.get("investigation_id"):
                tid = (res.get("trace_url") or "").rstrip("/").split("/")[-1]
                tracer.dataset_item("sentinelle-incidents", {"scenario": sc}, res["truth"], tid or None)
                if tid:
                    tracer.score_trace(tid, "cause_correct", 1.0 if res["cause_correct"] else 0.0)
    tracer.flush()
    good = sum(1 for r in results if r["cause_correct"])
    lat = [r["latency_ms"] for r in results if r.get("latency_ms")]
    cost = [r["cost_usd"] for r in results if r.get("cost_usd") is not None]
    return {"llm_mode": settings.llm_mode, "runs": results, "cause_correct": {"x": good, "y": len(results)},
            "avg_latency_ms": (sum(lat) / len(lat)) if lat else None,
            "avg_cost_usd": (sum(cost) / len(cost)) if cost else None}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    os.environ["CHDB_PATH"] = tempfile.mkdtemp(prefix="sentinelle_eval_") + "/chdb"
    from sentinelle.config import ROOT, get_settings
    get_settings.cache_clear()
    out = asyncio.run(evaluate(a.runs))
    path = a.out or str(ROOT / "docs" / "resultats_eval.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2, default=str)
    print(f"cause_correct {out['cause_correct']['x']}/{out['cause_correct']['y']} -> {path}")


if __name__ == "__main__":
    main()
