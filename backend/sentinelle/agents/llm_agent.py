"""Shared LLM agent loop: tool calls (capped), then a validated JSON answer with one retry."""
from __future__ import annotations

import json
from typing import Any, Awaitable, Callable, Type, TypeVar

from pydantic import BaseModel, ValidationError

from sentinelle.agents.env import AgentEnv
from sentinelle.agents.pii import mask
from sentinelle.agents.tools import TOOL_SCHEMAS, llm_view
from sentinelle.models import Decision, METRIC_UNITS, Band, ForecastRange, Impact

T = TypeVar("T", bound=BaseModel)

METHOD = """Mandatory method, in this order:
1. Confirm the reading outside the band (run_sql on metrics_5m).
2. Find the affected service: compare all services; a downstream service (e.g. checkout) may only be a symptom. The root service is the one with a change just before, or the strongest relative degradation.
3. Break the root service down by version, host, endpoint and region (slice_breakdown).
4. Look for a change just before the incident (recent_changes): deploy, configuration, traffic spike.
5. Pick ONE action from the fixed menu: "rollback" (back to the previous version or config), "scale_up" (add capacity), "do_nothing". Then say whom to notify (team names in English, e.g. "payments team", "customer support").
Rules: every number comes from the tools, never from memory; answer in English; assume no scenario; the target service must be one of the listed service names, exactly; a rollback does not fix a traffic increase; a traffic increase of x2 or more with the same degradation on every version points to scale_up."""

DECISION_EXAMPLE = {
    "action": "rollback", "target": {"service": "<service>", "to_version": "<previous version>"}, "condition": None,
    "cause": {"service": "<service>", "dimension": "version|region|endpoint|host|config|traffic|unknown",
              "value": "<value>", "change": "<observed change>", "summary": "<English sentence>"},
    "range": {"service": "<service>", "metric": "error_rate", "horizon_minutes": 60,
              "if_nothing": {"q10": 0, "q50": 0, "q90": 0}, "unit": "%"},
    "impact": None,
    "evidence": [{"sql": "<SQL actually run>", "finding": "<finding with numbers, in English>"}],
    "notify": ["<x> team", "customer support"],
    "headline": "<one English line for the phone, with numbers>", "confidence": 0.8}

STEP_OF_TOOL = {"run_sql": 1, "slice_breakdown": 3, "recent_changes": 4, "forecast_if_nothing": 5, "impact_estimate": 5}


class AgentJSONError(Exception):
    pass


async def fill_tools(env: AgentEnv, data: dict, agent: str, step: int) -> dict:
    """Overwrite range and impact with real tool numbers (so they always come from Timestral)."""
    if not isinstance(data, dict) or not isinstance(data.get("cause"), dict):
        return data
    svc = data["cause"].get("service") or env.incident.service
    rng = data.get("range") if isinstance(data.get("range"), dict) else {}
    metric = rng.get("metric") if rng.get("metric") in METRIC_UNITS else env.incident.metric
    f = await env.call(agent, step, "forecast_if_nothing", {"service": svc, "metric": metric, "horizon_minutes": 60})
    if f.get("band"):
        data["range"] = ForecastRange(service=svc, metric=metric, horizon_minutes=60, if_nothing=f["band"],
                                      unit=METRIC_UNITS[metric]).model_dump()
    i = await env.call(agent, step, "impact_estimate", {"service": svc})
    if i.get("band"):
        band: Band = i["band"]
        data["impact"] = Impact(label=i["extra"]["label"], if_nothing=band,
                                saved_if_action=band if data.get("action") != "do_nothing" else None).model_dump()
        if data.get("action") == "scale_up":
            data["target"] = {"service": svc, "capacity": "+50%"}   # same target as the rules agent
        if data.get("action") == "rollback":
            tgt = data.get("target") if isinstance(data.get("target"), dict) else {}
            if data["cause"].get("dimension") == "config":
                data["target"] = {"service": svc, "config": "previous"}
            elif len(str(tgt.get("to_version") or "")) > 15:   # Mistral sometimes writes a sentence here
                data["target"] = {"service": svc, "to_version": "previous"}
        if len(str(data.get("headline") or "")) > HEADLINE_MAX:
            data["headline"] = _phone_headline(data, svc, band)
    return data


HEADLINE_MAX = 110   # the phone shows one line; Mistral Large tends to write a full paragraph


def _phone_headline(data: dict, svc: str, band: Band) -> str:
    """Same templates as the rules agent, filled with the tool numbers."""
    act, target = data.get("action"), data.get("target") or {}
    saved = "payments saved" if svc == "payment" else "requests saved"
    if act == "rollback" and target.get("to_version") and target["to_version"] != "previous":
        return f"Roll {svc} back to {target['to_version']}: ~{band.q50:.0f} {saved} per hour (q90: {band.q90:.0f})"
    if act == "rollback" and target.get("to_version"):
        return f"Roll {svc} back to its previous version: ~{band.q50:.0f} {saved} per hour (q90: {band.q90:.0f})"
    if act == "rollback":
        return f"Roll {svc} back to its previous config: ~{band.q50:.0f} {saved} per hour (q90: {band.q90:.0f})"
    if act == "scale_up":
        return f"Add capacity to {svc}: ~{band.q50:.0f} {saved} per hour (q90: {band.q90:.0f})"
    return f"Do nothing on {svc} for now"


async def run_llm_agent(env: AgentEnv, agent: str, step: int, model: str, system: str, user: str,
                        max_calls: int, schema: Type[T], track_steps: bool = False,
                        prepare: Callable[[dict], Awaitable[dict]] | None = None) -> T:
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    calls_done, cur_step, last = 0, 1, None
    final_text = ""
    for _ in range(max_calls + 2):
        offer = TOOL_SCHEMAS if calls_done < max_calls else None
        if offer is None:
            # No tools left: without this explicit ask, Mistral Large writes the tool calls it still
            # wants as JSON text, which then fails validation.
            hint = json.dumps(DECISION_EXAMPLE, ensure_ascii=False) if schema is Decision else ""
            messages.append({"role": "user", "content": (
                f"You have no tool calls left. With the results you already have, give your final answer now: "
                f"ONLY the {schema.__name__} JSON, no text around it." + (f" Structure: {hint}" if hint else ""))})
        r = await env.llm.chat(model, messages, tools=offer, json_mode=offer is None)
        _trace_gen(env, agent, model, messages, r)
        last = r
        if not r["tool_calls"] or offer is None:
            final_text = r["content"]
            if r["content"].strip():
                await env.say(agent, step, "thought", mask(r["content"])[:600] if not _looks_json(r["content"]) else
                              "Summary ready, validating the JSON.", **_stats(r))
            break
        messages.append({"role": "assistant", "content": r["content"] or "",
                         "tool_calls": [{"id": c["id"], "type": "function",
                                         "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}} for c in r["tool_calls"]]})
        for c in r["tool_calls"]:
            if calls_done >= max_calls:
                messages.append({"role": "tool", "tool_call_id": c["id"], "name": c["name"],
                                 "content": "Call limit reached."})
                continue
            calls_done += 1
            if track_steps:
                cur_step = max(cur_step, STEP_OF_TOOL.get(c["name"], cur_step))
                if c["name"] == "run_sql" and calls_done > 1:
                    cur_step = max(cur_step, 2)
                await env.advance(cur_step)
            res = await env.call(agent, cur_step if track_steps else step, c["name"], c["arguments"], llm_stats=r)
            messages.append({"role": "tool", "tool_call_id": c["id"], "name": c["name"], "content": llm_view(res)})
            r = {**r, "usage": {"in": 0, "out": 0}, "latency_ms": None, "cost_usd": None}  # stats only on first call
    # final JSON answer
    if track_steps:
        await env.advance(5)
    schema_hint = json.dumps(DECISION_EXAMPLE, ensure_ascii=False)
    err = None
    text = final_text
    for attempt in range(2):
        data = _parse(text) if text else None
        if data is not None:
            try:
                if prepare:
                    data = await prepare(data)
                return schema.model_validate(data)
            except ValidationError as e:
                err = str(e)[:600]
            except Exception as e:  # noqa
                err = str(e)[:300]
        else:
            err = "invalid JSON"
        messages.append({"role": "assistant", "content": text or "{}"})
        messages.append({"role": "user", "content": (
            f"Your answer is not valid, conforming JSON ({err}). Answer ONLY with the final JSON "
            f"of type {schema.__name__}. For a Decision, structure: {schema_hint}")})
        r = await env.llm.chat(model, messages, json_mode=True)
        _trace_gen(env, agent, model, messages, r)
        await env.say(agent, step, "thought", f"Final answer requested as JSON (attempt {attempt + 1}).", **_stats(r))
        text = r["content"]
    data = _parse(text)
    if data is not None:
        try:
            if prepare:
                data = await prepare(data)
            return schema.model_validate(data)
        except Exception as e:  # noqa
            err = str(e)[:300]
    raise AgentJSONError(f"{agent}: invalid JSON after a retry ({err})")


def _stats(r: dict) -> dict:
    return dict(model=r.get("model"), latency_ms=r.get("latency_ms"), cost_usd=r.get("cost_usd"),
                input_tokens=r["usage"]["in"], output_tokens=r["usage"]["out"])


def _looks_json(t: str) -> bool:
    return t.strip().startswith(("{", "```"))


def _parse(text: str) -> dict | None:
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[4:] if t.lower().startswith("json") else t
    try:
        v = json.loads(t)
    except json.JSONDecodeError:
        a, b = t.find("{"), t.rfind("}")
        if a < 0 or b <= a:
            return None
        try:
            v = json.loads(t[a:b + 1])
        except json.JSONDecodeError:
            return None
    return v if isinstance(v, dict) else None


def _trace_gen(env: AgentEnv, agent: str, model: str, messages: list, r: dict) -> None:
    if env.trace is not None:
        env.trace.generation(f"{agent}", model, mask(json.dumps(messages[-2:], default=str, ensure_ascii=False))[:4000],
                             r.get("content") or [c["name"] for c in r["tool_calls"]], usage=r["usage"],
                             cost_usd=r.get("cost_usd"), latency_ms=r.get("latency_ms"))


def incident_brief(env: AgentEnv) -> str:
    i = env.incident
    return (f"Incident {i.incident_id}: service {i.service}, metric {i.metric} = {i.value:.4g} at {i.ts:%Y-%m-%d %H:%M:%S} UTC "
            f"(simulated), outside the Timestral band q10={i.band.q10:.4g} q50={i.band.q50:.4g} q90={i.band.q90:.4g}, score {i.score:.2f}. "
            f"Services: frontend, checkout, payment, cart, product-catalog, currency, shipping, recommendation, ad. "
            f"Metrics: rps, p95_ms, error_rate (fraction).")
