"""Deterministic synthetic history. `python -m sentinelle.db.seed [--days 4]`."""
from __future__ import annotations

import argparse
import time
from datetime import datetime, timedelta, timezone

import numpy as np

from sentinelle.db.store import Store, get_store, init_schema

STEP = timedelta(minutes=5)

SERVICES: dict[str, dict] = {
    # version, endpoints, base rps per endpoint, p95 base (ms), error rate base
    "frontend": dict(version="v5.0", endpoints=["/", "/product", "/cart"], rps=[40, 30, 15], p95=120, err=0.004),
    "checkout": dict(version="v3.4", endpoints=["/place-order"], rps=[12], p95=260, err=0.006),
    "payment": dict(version="v2.2", endpoints=["/charge", "/refund"], rps=[10, 1.5], p95=300, err=0.005),
    "cart": dict(version="v1.8", endpoints=["/add", "/get"], rps=[14, 25], p95=60, err=0.003),
    "product-catalog": dict(version="v4.1", endpoints=["/list", "/get", "/search"], rps=[30, 35, 12], p95=90, err=0.002),
    "currency": dict(version="v1.3", endpoints=["/convert", "/rates"], rps=[28, 5], p95=40, err=0.002),
    "shipping": dict(version="v2.0", endpoints=["/quote", "/ship"], rps=[11, 4], p95=180, err=0.007),
    "recommendation": dict(version="v1.6", endpoints=["/list", "/similar"], rps=[22, 10], p95=210, err=0.008),
    "ad": dict(version="v1.1", endpoints=["/get", "/click"], rps=[18, 3], p95=70, err=0.01),
}
REGION_OF_HOST = {1: "eu-west", 2: "eu-west", 3: "us-east"}
DETAIL = {"deploy": "Déploiement {service} {version}", "config": "Mise à jour de configuration {service}"}


def seasonality(hours: np.ndarray) -> np.ndarray:
    h = hours % 24
    def g(c, w):
        d = np.minimum(np.abs(h - c), 24 - np.abs(h - c))
        return np.exp(-(d / w) ** 2)
    return 0.30 + 0.60 * g(13, 2.0) + 0.75 * g(20.5, 2.2)


def default_end() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0)


def generate(days: int = 4, end: datetime | None = None, seed: int = 42):
    rng = np.random.default_rng(seed)
    end = end or default_end()
    n = days * 288
    start = end - n * STEP
    ts_list = [start + i * STEP for i in range(n)]
    hours = np.array([t.hour + t.minute / 60 for t in ts_list])
    season = seasonality(hours)
    rows: list[dict] = []
    for svc, cfg in SERVICES.items():
        for ep, base in zip(cfg["endpoints"], cfg["rps"]):
            for hi in (1, 2, 3):
                host = f"{svc}-{hi}"
                share = (1 / 3) * rng.uniform(0.9, 1.1)
                lam = base * share * 300 * season
                noise = rng.normal(1.0, 0.06, n)
                req = np.maximum(rng.poisson(lam * np.clip(noise, 0.5, 1.5)), 0)
                err_rate = cfg["err"] * rng.uniform(0.8, 1.2) * (1 + 0.3 * (season > 0.8))
                err = rng.binomial(req, np.clip(err_rate, 0, 0.5))
                p95 = cfg["p95"] * rng.uniform(0.95, 1.05) * (0.85 + 0.3 * season) * rng.lognormal(0, 0.05, n)
                for i in range(n):
                    rows.append(dict(ts=ts_list[i], service=svc, endpoint=ep, version=cfg["version"],
                                     region=REGION_OF_HOST[hi], host=host, requests=int(req[i]),
                                     errors=int(err[i]), p95_ms=round(float(p95[i]), 2)))
    events = []
    names = list(SERVICES)
    for d in range(days):
        for _ in range(int(rng.integers(2, 4))):
            svc = names[int(rng.integers(len(names)))]
            kind = "deploy" if rng.random() < 0.6 else "config"
            t = start + timedelta(days=d, minutes=5 * int(rng.integers(0, 288)))
            ver = SERVICES[svc]["version"] if kind == "deploy" else ""
            events.append(dict(ts=t, service=svc, kind=kind, version=ver,
                               detail=DETAIL[kind].format(service=svc, version=ver)))
    events.sort(key=lambda e: e["ts"])
    return rows, events


def seed(store: Store, days: int = 4, end: datetime | None = None) -> dict:
    init_schema(store)
    for t in ("requests_5m_history", "events_history"):
        store.command(f"TRUNCATE TABLE sentinelle.{t}")
    rows, events = generate(days, end)
    store.insert("requests_5m_history", rows)
    store.insert("events_history", events)
    return {"rows": len(rows), "events": len(events)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=4)
    a = ap.parse_args()
    t0 = time.time()
    r = seed(get_store(), a.days)
    print(f"seed ok: {r} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
