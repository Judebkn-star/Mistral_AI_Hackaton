"""Rule-based orchestrator, critic and judge. Same tools, same JSON, no scenario knowledge."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from sentinelle.agents.env import AgentEnv
from sentinelle.agents.tools import fmt
from sentinelle.models import (Band, Cause, CritiqueVerdict, Decision, Evidence, ForecastRange, Impact,
                               METRIC_UNITS)

FLOOR = {"error_rate": 0.01, "p95_ms": 20.0, "rps": 1.0}
TEAMS = {"payment": "payments", "cart": "cart", "frontend": "frontend", "checkout": "checkout",
         "product-catalog": "catalog", "currency": "currency", "shipping": "shipping",
         "recommendation": "recommendations", "ad": "ads"}


# ------------------------------------------------------------------ helpers
def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def degradation(metric: str, inc: Any, base: Any) -> float:
    """log2 of the floored ratio incident/baseline (> 0.58 means x1.5 worse)."""
    i, b = _num(inc), _num(base)
    if i is None or b is None:
        return 0.0
    f = FLOOR[metric]
    return math.log2((i + f) / (b + f))


def scan_sql(incident_ts, service: str | None = None) -> str:
    t = f"toDateTime('{incident_ts:%Y-%m-%d %H:%M:%S}')"
    w = f" AND service = '{service}'" if service else ""
    return (f"SELECT service, metric, avgIf(value, ts >= {t}) AS incident, avgIf(value, ts < {t}) AS baseline "
            f"FROM sentinelle.metrics_5m WHERE ts >= {t} - INTERVAL 60 MINUTE{w} GROUP BY service, metric ORDER BY service, metric")


def team_names(service: str, action: str, metric: str) -> list[str]:
    out = [f"{TEAMS.get(service, service)} team"]
    if action == "scale_up":
        out.append("infrastructure team")
    if metric == "error_rate" or service in ("payment", "checkout", "frontend"):
        out.append("customer support")
    return out


def version_stats(rows: list[dict], metric: str, svc_base: float | None) -> list[dict]:
    out = []
    for r in rows:
        inc, base = _num(r.get("incident")), _num(r.get("baseline"))
        if base is None or base <= 0:
            base = svc_base
        share = _num(r.get("share_of_requests")) or 0.0
        delta = (inc - base) if (inc is not None and base is not None) else 0.0
        out.append({"value": r.get("value"), "inc": inc, "base": base, "share": share,
                    "contrib": max(delta, 0.0) * share, "deg": degradation(metric, inc, base)})
    tot = sum(o["contrib"] for o in out) or 1.0
    for o in out:
        o["share_of_delta"] = o["contrib"] / tot
    return sorted(out, key=lambda o: o["contrib"], reverse=True)


def versions_similar(stats: list[dict]) -> bool:
    """True when the other versions degrade almost as much as the top one."""
    if len(stats) < 2:
        return False
    top = stats[0]["deg"]
    others = [s for s in stats[1:] if s["share"] >= 0.05]
    return bool(others) and top > 0.3 and all(o["deg"] >= 0.6 * top and o["deg"] > 0.4 for o in others)


@dataclass
class Analysis:
    root: str
    metric: str
    scan: dict[tuple[str, str], dict] = field(default_factory=dict)
    rps_ratio: float = 1.0
    vstats: list[dict] = field(default_factory=list)
    changes: list[dict] = field(default_factory=list)
    top_version: str | None = None
    prev_version: str | None = None
    deploy: dict | None = None
    config: dict | None = None
    evidence: list[Evidence] = field(default_factory=list)

    def ev(self, res: dict, finding: str | None = None) -> None:
        self.evidence.append(Evidence(sql=res.get("sql"), finding=finding or res.get("summary", "")))


def _rps_ratio(scan: dict, service: str) -> float:
    r = scan.get((service, "rps"))
    if not r:
        return 1.0
    i, b = _num(r.get("incident")), _num(r.get("baseline"))
    return (i / b) if (i is not None and b) else 1.0


def _key_changes(rows: list[dict], service: str | None = None) -> list[dict]:
    return [r for r in rows if r.get("kind") in ("deploy", "config") and (service is None or r.get("service") == service)]


# ------------------------------------------------------------------ orchestrator
async def propose(env: AgentEnv, revise_with: tuple[Decision, CritiqueVerdict] | None = None) -> Decision:
    inc = env.incident
    if revise_with is not None:
        return await _revise(env, *revise_with)

    A = Analysis(root=inc.service, metric=inc.metric)
    # 1. confirm the metric is out of band
    await env.advance(1)
    await env.say("orchestrator", 1, "thought",
                  f"{inc.service}: {inc.metric} = {fmt(inc.metric, inc.value)}, outside the Timestral band "
                  f"({fmt(inc.metric, inc.band.q10)} to {fmt(inc.metric, inc.band.q90)}, score {inc.score:.2f}). Checking the data.")
    res = await env.call("orchestrator", 1, "run_sql", {"query": scan_sql(inc.ts, inc.service)})
    A.ev(res)

    # 2. which service is really hit
    await env.advance(2)
    res = await env.call("orchestrator", 2, "run_sql", {"query": scan_sql(inc.ts)})
    A.ev(res)
    for r in res["rows"]:
        A.scan[(r["service"], r["metric"])] = r
    ch_all = await env.call("orchestrator", 2, "recent_changes", {"service": None})
    A.ev(ch_all)
    changed = {r["service"] for r in _key_changes(ch_all["rows"])}
    cands: dict[str, tuple[str, float]] = {}
    for (svc, met), r in A.scan.items():
        if met == "rps":
            continue
        d = degradation(met, r.get("incident"), r.get("baseline"))
        if d >= 0.58 and (svc not in cands or d > cands[svc][1]):
            cands[svc] = (met, d)
    if inc.service not in cands:
        cands[inc.service] = (inc.metric, degradation(inc.metric, inc.value, A.scan.get((inc.service, inc.metric), {}).get("baseline")))
    root = max(cands, key=lambda s: (s in changed, cands[s][1]))
    A.root, A.metric = root, cands[root][0]
    others = [s for s in cands if s != root]
    why = "a recent change precedes it" if root in changed else "it has the strongest relative degradation"
    await env.say("orchestrator", 2, "thought",
                  f"Degraded services: {', '.join(f'{s} ({cands[s][0]})' for s in cands)}. "
                  f"Root service: {root} ({why})" + (f"; {', '.join(others)} looks downstream." if others else "."))
    A.rps_ratio = _rps_ratio(A.scan, root)

    # 3. slice
    await env.advance(3)
    svc_base = _num(A.scan.get((root, A.metric), {}).get("baseline"))
    for dim in ("version", "host", "endpoint", "region"):
        res = await env.call("orchestrator", 3, "slice_breakdown", {"service": root, "metric": A.metric, "dimension": dim})
        if dim == "version":
            A.vstats = version_stats(res["rows"], A.metric, svc_base)
            A.ev(res)
    if A.vstats:
        top = A.vstats[0]
        A.top_version = str(top["value"]) if top["value"] is not None else None
        prev = [s for s in A.vstats[1:] if s["share"] > 0]
        A.prev_version = str(max(prev, key=lambda s: s["share"])["value"]) if prev else None
        await env.say("orchestrator", 3, "thought",
                      f"Version {top['value']} carries {top['share_of_delta'] * 100:.0f}% of the {A.metric} degradation.")

    # 4. recent changes on the root service
    await env.advance(4)
    res = await env.call("orchestrator", 4, "recent_changes", {"service": root})
    A.ev(res)
    A.changes = _key_changes(res["rows"], root)
    if A.top_version:
        A.deploy = next((c for c in A.changes if c.get("kind") == "deploy" and str(c.get("version")) == A.top_version), None)
    A.config = next((c for c in A.changes if c.get("kind") == "config"), None)
    if A.deploy and not A.prev_version:
        older = [c for c in res["rows"] if c.get("kind") == "deploy" and str(c.get("version")) != A.top_version]
        A.prev_version = str(older[0]["version"]) if older else None
    env.state["analysis"] = A

    # 5. choose
    await env.advance(5)
    top_share = A.vstats[0]["share_of_delta"] if A.vstats else 0.0
    if A.deploy and top_share >= 0.5:
        action = "rollback"
    elif A.config:
        action = "rollback"
    elif A.rps_ratio >= 2:
        action = "scale_up"
    else:
        action = "do_nothing"
    d = await build_decision(env, A, action)
    await env.say("orchestrator", 5, "proposal", f"I propose: {d.headline}")
    return d


async def _revise(env: AgentEnv, prev: Decision, verdict: CritiqueVerdict) -> Decision:
    A: Analysis = env.state["analysis"]
    counter = verdict.counter
    top_share = A.vstats[0]["share_of_delta"] if A.vstats else 0.0
    if prev.action == "rollback" and A.deploy and top_share >= 0.6 and counter and counter.action == "scale_up":
        await env.say("orchestrator", 5, "proposal",
                      f"I stand by it: version {A.top_version} carries {top_share * 100:.0f}% of the degradation and its deploy precedes the incident. "
                      f"{prev.headline}")
        return prev
    if counter is not None:
        await env.say("orchestrator", 5, "proposal", f"I accept the Critic's counter-proposal: {counter.headline}")
        return counter
    await env.say("orchestrator", 5, "proposal", f"I keep my proposal: {prev.headline}")
    return prev


async def build_decision(env: AgentEnv, A: Analysis, action: str, condition: str | None = None,
                         agent: str = "orchestrator", step: int = 5) -> Decision:
    root, metric = A.root, A.metric
    f = await env.call(agent, step, "forecast_if_nothing", {"service": root, "metric": metric, "horizon_minutes": 60})
    i = await env.call(agent, step, "impact_estimate", {"service": root})
    A.ev(f)
    A.ev(i)
    band: Band = i["band"]
    label = i["extra"]["label"]
    saved = "payments saved" if root == "payment" else "requests saved"
    rng = ForecastRange(service=root, metric=metric, horizon_minutes=60, if_nothing=f["band"], unit=METRIC_UNITS[metric])
    impact = Impact(label=label, if_nothing=band, saved_if_action=band if action != "do_nothing" else None)
    if action == "rollback" and A.deploy:
        target = {"service": root, "to_version": A.prev_version or "previous"}
        cause = Cause(service=root, dimension="version", value=A.top_version, change=A.deploy.get("detail"),
                      summary=f"Version {A.top_version} of {root} carries most of the {metric} degradation.")
        headline = f"Roll {root} back to {target['to_version']}: ~{band.q50:.0f} {saved} per hour (q90: {band.q90:.0f})"
    elif action == "rollback":
        target = {"service": root, "config": "previous"}
        cause = Cause(service=root, dimension="config", change=(A.config or {}).get("detail"),
                      summary=f"A configuration change on {root} precedes the {metric} degradation.")
        headline = f"Roll {root} back to its previous config: ~{band.q50:.0f} {saved} per hour (q90: {band.q90:.0f})"
    elif action == "scale_up":
        target = {"service": root, "capacity": "+50%"}
        cause = Cause(service=root, dimension="traffic",
                      summary=f"{root} traffic is ×{A.rps_ratio:.1f} versus the previous hour, with no change to explain it.")
        headline = (f"Add capacity to {root}: traffic ×{A.rps_ratio:.1f}, up to ~{band.q50:.0f} {label.replace(' per hour', '')} "
                    f"avoided per hour (q90: {band.q90:.0f})")
    else:
        target = {"service": root}
        cause = Cause(service=root, dimension="unknown", summary=f"No clear cause on {root}.")
        headline = f"Do nothing for now: {root} {metric} forecast at {fmt(metric, f['band'].q50)} in 1 h"
    conf = {"rollback": 0.8, "scale_up": 0.7, "do_nothing": 0.4}[action]
    return Decision(action=action, target=target, condition=condition, cause=cause, range=rng, impact=impact,  # type: ignore[arg-type]
                    evidence=list(A.evidence)[-8:], notify=team_names(root, action, metric), headline=headline,
                    confidence=conf)


# ------------------------------------------------------------------ critic
async def review(env: AgentEnv, decision: Decision) -> CritiqueVerdict:
    inc = env.incident
    svc, metric = decision.cause.service, decision.range.metric
    await env.say("critic", 6, "thought", f"Recomputing from the numbers: {svc} traffic and versions.")
    res = await env.call("critic", 6, "run_sql", {"query": scan_sql(inc.ts, svc)})
    scan = {(r["service"], r["metric"]): r for r in res["rows"]}
    ratio = _rps_ratio(scan, svc)
    base = _num(scan.get((svc, metric), {}).get("baseline"))
    vs = await env.call("critic", 6, "slice_breakdown", {"service": svc, "metric": metric, "dimension": "version"})
    stats = version_stats(vs["rows"], metric, base)
    similar = versions_similar(stats)
    hi = ratio >= 2
    deg_txt = ", ".join(f"{s['value']}: {fmt(metric, s['inc'])} vs {fmt(metric, s['base'])}" for s in stats[:3]) or "n/a"
    facts = f"{svc} traffic ×{ratio:.1f} versus the previous hour; {metric} by version: {deg_txt}"
    ev = [Evidence(sql=res.get("sql"), finding=res["summary"]), Evidence(sql=vs.get("sql"), finding=vs["summary"])]

    def mk(verdict: str, reason: str, counter_action: str | None = None, cond: str | None = None) -> CritiqueVerdict:
        return CritiqueVerdict(verdict=verdict, reason=reason, condition=cond, counter=None)  # type: ignore[arg-type]

    A: Analysis | None = env.state.get("analysis")
    if decision.action == "rollback" and decision.cause.dimension == "version":
        if hi and similar:
            return await _with_counter(env, A, "disagree", "scale_up",
                                       f"I disagree: {facts}. The other versions degrade almost as much: "
                                       f"load is the cause. A rollback will not fix it.")
        if hi or similar:
            cond = "Add capacity now; roll back if p95 does not drop within 10 minutes"
            return await _with_counter(env, A, "compromise", "scale_up",
                                       f"Mixed evidence: {facts}. " + ("Traffic is very high." if hi else "The other versions degrade too."),
                                       cond)
        return mk("agree", f"Agreed: {facts}. The degradation belongs to this version, not to load.")
    if decision.action == "rollback":
        if hi:
            cond = "Roll back to the previous config; add capacity if the reading does not recover within 10 minutes"
            return await _with_counter(env, A, "compromise", "rollback", f"Mixed evidence: {facts}. Traffic is also very high.", cond)
        return mk("agree", f"Agreed: {facts}. Traffic is normal, the config is the lead.")
    if decision.action == "scale_up":
        if hi:
            return mk("agree", f"Agreed: {facts}. Traffic justifies more capacity.")
        return await _with_counter(env, A, "disagree", "do_nothing",
                                   f"I disagree: {facts}. Traffic has not doubled, capacity is not the lever.")
    # do_nothing
    if max((s["deg"] for s in stats), default=0) > 0.58 or hi:
        return mk("compromise", f"With a caveat: {facts}. The degradation persists; watch it and review in 10 minutes.",
                  cond="Review the situation in 10 minutes")
    return mk("agree", f"Agreed: {facts}. Nothing abnormal to fix.")


async def _with_counter(env: AgentEnv, A: Analysis | None, verdict: str, action: str, reason: str,
                        cond: str | None = None) -> CritiqueVerdict:
    if A is None:
        return CritiqueVerdict(verdict=verdict, reason=reason, condition=cond)  # type: ignore[arg-type]
    counter = await build_decision(env, A, action, condition=cond if verdict == "compromise" else None, agent="critic", step=6)
    return CritiqueVerdict(verdict=verdict, reason=reason, counter=counter, condition=cond)  # type: ignore[arg-type]


# ------------------------------------------------------------------ judge
async def decide(env: AgentEnv, decision: Decision, critique: CritiqueVerdict) -> Decision:
    A: Analysis | None = env.state.get("analysis")
    inc = env.incident
    svc, metric = decision.cause.service, decision.range.metric
    await env.say("judge", 7, "thought", "Weighing both sets of evidence against the numbers.")
    res = await env.call("judge", 7, "run_sql", {"query": scan_sql(inc.ts, svc)})
    scan = {(r["service"], r["metric"]): r for r in res["rows"]}
    ratio = _rps_ratio(scan, svc)
    vs = await env.call("judge", 7, "slice_breakdown", {"service": svc, "metric": metric, "dimension": "version"})
    stats = version_stats(vs["rows"], metric, _num(scan.get((svc, metric), {}).get("baseline")))
    similar, hi = versions_similar(stats), ratio >= 2
    top_share = stats[0]["share_of_delta"] if stats else 0.0
    if A is None:
        await env.say("judge", 7, "verdict", "No analysis available: I keep the initial proposal.")
        return decision
    if hi and similar:
        final = await build_decision(env, A, "scale_up", agent="judge", step=7)
        why = (f"{svc} traffic is ×{ratio:.1f} and the other versions degrade almost as much "
               f"(version {stats[0]['value']} carries only {top_share * 100:.0f}% of the delta): load explains the outage.")
    elif A.deploy and top_share >= 0.8 and not hi:
        final = await build_decision(env, A, "rollback", agent="judge", step=7)
        why = f"Version {A.top_version} carries {top_share * 100:.0f}% of the delta and traffic is normal (×{ratio:.1f})."
    else:
        base = critique.counter or decision
        final = base.model_copy(update={"condition": critique.condition or "Check the reading again in 10 minutes; change the action if it does not drop"})
        why = f"Split evidence (traffic ×{ratio:.1f}, version {stats[0]['value'] if stats else 'n/a'} at {top_share * 100:.0f}% of the delta): I keep the action with a condition."
    await env.say("judge", 7, "verdict", f"Verdict: {final.headline}. {why}")
    return final
