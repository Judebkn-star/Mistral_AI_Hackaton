"""The 3 demo failures (docs/CONTRATS.md section 4). Nothing here is visible to the agents."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta

from sentinelle.db.store import Store, lit

STEP = timedelta(minutes=5)
INJ = "sentinelle_admin.injections"

SCENARIOS: dict[str, dict] = {
    "payment_v23": dict(
        title="Paiement cassé après le déploiement v2.3",
        description="Le service payment passe en v2.3 sur 2 hôtes sur 3 ; 35 % des paiements /charge échouent "
                    "sur v2.3 et le checkout monte à 20 % d'erreurs.",
        truth=dict(service="payment", dimension="version", value="v2.3", action="rollback")),
    "cart_slow": dict(
        title="Panier qui ralentit",
        description="Une configuration du panier réduit le pool Redis de 50 à 5 : la latence de cart est "
                    "multipliée par 4 et celle de checkout par 1,5.",
        truth=dict(service="cart", dimension="config", value=None, action="rollback")),
    "spike_after_deploy": dict(
        title="Pic de trafic juste après un déploiement",
        description="Frontend passe en v5.1 sur 2 hôtes sur 3, puis le trafic triple sur frontend et checkout : "
                    "latence x2,5 et erreurs x2 sur les deux versions. Un retour arrière ne répare rien.",
        truth=dict(service="frontend", dimension="traffic", value=None, action="scale_up")),
}


def _hosts(svc: str, ns=(1, 2)) -> str:
    return "(" + ",".join(lit(f"{svc}-{i}") for i in ns) + ")"


def start(store: Store, scenario: str, sim_now: datetime) -> str:
    sc = SCENARIOS[scenario]
    inj_id = uuid.uuid4().hex[:8]
    store.insert(INJ, [dict(injection_id=inj_id, started_at=sim_now, scenario=scenario, active=1,
                            fixed_by="", truth=json.dumps(sc["truth"], ensure_ascii=False))])
    if scenario == "payment_v23":
        ev = dict(ts=sim_now, service="payment", kind="deploy", version="v2.3", detail="Déploiement payment v2.3")
    elif scenario == "cart_slow":
        ev = dict(ts=sim_now, service="cart", kind="config", version="", detail="Config cart : pool Redis 50 → 5")
    else:
        ev = dict(ts=sim_now, service="frontend", kind="deploy", version="v5.1", detail="Déploiement frontend v5.1")
    store.insert("sentinelle.events", [ev])
    return inj_id


def active_injections(store: Store) -> list[dict]:
    """Injections that still alter replayed data. `mode` is 'full' or 'traffic_only'
    (spike fixed by scale_up: traffic stays x3, latency and errors back to normal)."""
    rows = store.query(f"SELECT injection_id, started_at, scenario, active, fixed_by, truth FROM {INJ} "
                       "ORDER BY started_at")
    out = []
    for r in rows:
        if r["active"]:
            r["mode"] = "full"
        elif r["scenario"] == "spike_after_deploy" and r["fixed_by"] == "scale_up":
            r["mode"] = "traffic_only"
        else:
            continue
        out.append(r)
    return out


def _transform(inj: dict, b: datetime, e: dict) -> None:
    sc, t0, mode = inj["scenario"], inj["started_at"], inj.get("mode", "full")
    if isinstance(t0, str):
        t0 = datetime.strptime(t0, "%Y-%m-%d %H:%M:%S")
    if b < t0:
        return
    req, err, p95, ver = e["req"], e["err"], e["p95"], e["ver"]
    if sc == "payment_v23":
        h = _hosts("payment")
        e["ver"] = f"if(service = 'payment' AND host IN {h}, 'v2.3', {ver})"
        e["err"] = (f"multiIf(service = 'payment' AND host IN {h} AND endpoint = '/charge', round({req} * 0.35), "
                    f"service = 'checkout', round({req} * 0.20), {err})")
    elif sc == "cart_slow":
        e["p95"] = f"multiIf(service = 'cart', {p95} * 4, service = 'checkout', {p95} * 1.5, {p95})"
    elif sc == "spike_after_deploy":
        h = _hosts("frontend")
        e["ver"] = f"if(service = 'frontend' AND host IN {h}, 'v5.1', {ver})"
        if b >= t0 + STEP:
            traffic = "service IN ('frontend', 'checkout')"
            e["req"] = f"if({traffic}, {req} * 3, {req})"
            if mode == "full":
                # error rate x2 on top of x3 traffic, p95 x2.5 on frontend
                e["err"] = f"if(service = 'frontend', round({err} * 6), if(service = 'checkout', {err} * 3, {err}))"
                e["p95"] = f"if(service = 'frontend', {p95} * 2.5, {p95})"
            else:
                e["err"] = f"if({traffic}, {err} * 3, {err})"


def tick_statements(bucket_ts: datetime, active: list[dict]) -> list[str]:
    e = dict(req="requests", err="errors", p95="p95_ms", ver="version")
    # spike first so that errors derived from requests see the new volume
    for inj in sorted(active, key=lambda i: i["scenario"] != "spike_after_deploy"):
        _transform(inj, bucket_ts, e)
    b = lit(bucket_ts)
    nxt = lit(bucket_ts + STEP)
    return [
        "INSERT INTO sentinelle.requests_5m (ts, service, endpoint, version, region, host, requests, errors, p95_ms) "
        f"SELECT ts, service, endpoint, {e['ver']}, region, host, toUInt32(round({e['req']})), "
        f"toUInt32(round({e['err']})), toFloat32({e['p95']}) "
        f"FROM sentinelle.requests_5m_history WHERE ts = {b}",
        "INSERT INTO sentinelle.events SELECT ts, service, kind, version, detail "
        f"FROM sentinelle.events_history WHERE ts >= {b} AND ts < {nxt}",
    ]


def _get(store: Store, injection_id: str) -> dict | None:
    r = store.query(f"SELECT injection_id, started_at, scenario, active, fixed_by, truth FROM {INJ} "
                    "WHERE injection_id = %(i)s", {"i": injection_id})
    return r[0] if r else None


def truth(store: Store, injection_id: str) -> dict:
    r = _get(store, injection_id)
    return json.loads(r["truth"]) if r else {}


def apply_action(store: Store, injection_id: str, action: str, sim_now: datetime,
                 service: str | None = None) -> bool:
    """Fix the injection only if the action AND, when given, the target service match the truth:
    a rollback aimed at cart must not repair the payment outage."""
    r = _get(store, injection_id)
    if not r or not r["active"]:
        return False
    t = json.loads(r["truth"])
    if action != t["action"]:
        return False
    if service is not None and service.strip().lower() != t["service"]:
        return False
    svc = t["service"]
    if r["scenario"] == "payment_v23":
        ev = dict(ts=sim_now, service="payment", kind="rollback", version="v2.2",
                  detail="Retour arrière payment v2.3 → v2.2")
    elif r["scenario"] == "cart_slow":
        ev = dict(ts=sim_now, service="cart", kind="rollback", version="",
                  detail="Retour arrière de la config cart : pool Redis 5 → 50")
    else:
        ev = dict(ts=sim_now, service=svc, kind="scale", version="",
                  detail="Montée en charge frontend : 3 → 9 instances")
    store.insert("sentinelle.events", [ev])
    store.command(f"ALTER TABLE {INJ} UPDATE active = 0, fixed_by = {lit(action)} "
                  f"WHERE injection_id = {lit(injection_id)} SETTINGS mutations_sync = 2")
    return True


def reset_live(store: Store, sim_start: datetime) -> None:
    for t in ("requests_5m", "events", "forecasts", "anomalies"):
        store.command(f"TRUNCATE TABLE sentinelle.{t}")
    s = lit(sim_start)
    store.command("INSERT INTO sentinelle.requests_5m SELECT * FROM sentinelle.requests_5m_history "
                  f"WHERE ts < {s}")
    store.command(f"INSERT INTO sentinelle.events SELECT * FROM sentinelle.events_history WHERE ts < {s}")
    store.command(f"TRUNCATE TABLE {INJ}")
