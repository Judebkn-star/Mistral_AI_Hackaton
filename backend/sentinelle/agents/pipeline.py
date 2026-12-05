"""Investigation pipeline: plan, tool-using agents, debate, judge, approval request, persistence."""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Awaitable, Callable

from sentinelle.agents import critic as llm_critic
from sentinelle.agents import judge as llm_judge
from sentinelle.agents import orchestrator as llm_orch
from sentinelle.agents import rules
from sentinelle.agents.env import PLAN_TITLES, AgentEnv, now_wall
from sentinelle.agents.llm import LLMClient
from sentinelle.agents.tools import Toolbox
from sentinelle.agents.tracing import get_tracer
from sentinelle.config import Settings
from sentinelle.models import (CritiqueVerdict, Decision, Event, Incident, InvestigationSummary, PlanStep)

log = logging.getLogger("sentinelle.agents")


@dataclass
class InvestigationContext:
    store: Any                    # read-write (engine)
    ro_store: Any                 # read-only (agents)
    forecaster: Any
    settings: Settings
    sim_now: Callable[[], datetime]
    emit: Callable[[Event], Awaitable[None]]
    llm_client: Any = None        # optional injected Mistral client (tests)
    queries: Any = None           # optional injected queries module (tests)
    pace: float = 0.6             # seconds between messages in rules mode


async def _guard(env: AgentEnv, agent: str, step: int, llm_fn, rules_fn, *args, **kw):
    ctx_pace = env.state.get("pace", 0.6)
    """Run the LLM agent; on any failure say so and fall back to the rules agent."""
    if env.llm is None:
        return await rules_fn(env, *args, **kw)
    try:
        return await llm_fn(env, *args, **kw)
    except Exception as e:  # invalid JSON after retry, API error...
        log.warning("LLM agent %s failed: %s", agent, e)
        await env.say("system", step, "thought",
                      f"The {agent} agent (Mistral) did not return a valid answer ({str(e)[:120]}). Switching to the rule-based agent.")
        saved_pace, env.pace = env.pace, ctx_pace
        try:
            return await rules_fn(env, *args, **kw)
        finally:
            env.pace = saved_pace


def _cost(msgs) -> float | None:
    vals = [m.cost_usd for m in msgs if m.cost_usd is not None]
    return sum(vals) if vals else None


def _persist(ctx: InvestigationContext, inv_id: str, msgs, summary: InvestigationSummary) -> None:
    try:
        rows = []
        for m in msgs:
            payload = {k: v for k, v in {"sql": m.sql, "rows": m.rows,
                                         "forecast": m.forecast.model_dump(mode="json") if m.forecast else None}.items() if v}
            rows.append({"investigation_id": inv_id, "ts": m.ts.replace(tzinfo=None), "agent": m.agent, "step": m.step,
                         "kind": m.kind, "text": m.text, "payload": json.dumps(payload, default=str, ensure_ascii=False),
                         "model": m.model or "", "latency_ms": m.latency_ms or 0, "cost_usd": m.cost_usd,
                         "input_tokens": m.input_tokens or 0, "output_tokens": m.output_tokens or 0})
        if rows:
            ctx.store.insert("agent_outputs", rows)
        d = summary.decision
        ctx.store.insert("investigations", [{
            "investigation_id": inv_id, "started_at": summary.started_at.replace(tzinfo=None),
            "finished_at": (summary.finished_at or now_wall()).replace(tzinfo=None),
            "service": summary.incident.service, "metric": summary.incident.metric,
            "outcome": summary.outcome or "", "action": d.action if d else "",
            "decision": d.model_dump_json() if d else "", "approved": None, "cost_usd": summary.cost_usd,
            "latency_ms": summary.latency_ms or 0, "llm_mode": summary.llm_mode, "trace_url": summary.trace_url or "",
            "cause_correct": None}])
    except Exception as e:
        log.warning("persist failed: %s", e)


async def run_investigation(incident: Incident, ctx: InvestigationContext) -> InvestigationSummary:
    s = ctx.settings
    inv_id = uuid.uuid4().hex[:8]
    mode = s.llm_mode
    t0 = time.perf_counter()
    started = now_wall()
    plan = [PlanStep(step=n, title=t, actor=a) for n, t, a in PLAN_TITLES]  # type: ignore[arg-type]
    tracer = get_tracer(s)
    trace = tracer.start_trace(f"investigation {inv_id}", input={"incident": incident.model_dump(mode="json")},
                               metadata={"llm_mode": mode})
    tools = Toolbox(ctx.ro_store, ctx.forecaster, s, ctx.sim_now, incident, queries=ctx.queries,
                     context_store=ctx.store)
    llm = (LLMClient(s, ctx.llm_client) if (mode == "mistral" or ctx.llm_client is not None) else None)
    if ctx.llm_client is not None:
        mode = "mistral"
    env = AgentEnv(investigation_id=inv_id, incident=incident, tools=tools, settings=s, emit=ctx.emit, plan=plan,
                   trace=trace, llm=llm, pace=ctx.pace if llm is None else 0.0)
    env.state["pace"] = ctx.pace
    summary = InvestigationSummary(investigation_id=inv_id, incident=incident, status="running", plan=plan,
                                   started_at=started, llm_mode=mode, trace_url=trace.url)  # type: ignore[arg-type]
    try:
        await ctx.emit(Event(type="investigation_started", ts=now_wall(), data={
            "investigation_id": inv_id, "incident": incident.model_dump(mode="json"),
            "plan": [p.model_dump() for p in plan], "llm_mode": mode}))

        # steps 1-5
        decision: Decision = await _guard(env, "Orchestrator", 5, llm_orch.propose, rules.propose)
        for n in range(1, 6):
            await env.set_step(n, "done")

        # step 6-7: debate
        outcome, final = None, decision
        await env.set_step(6, "running")
        critique: CritiqueVerdict | None = None
        for rnd in range(1, max(1, s.debate_max_rounds) + 1):
            critique = await _guard(env, "Critic", 6, llm_critic.review, rules.review, decision)
            await env.say("critic", 6, "critique", critique.reason)
            await ctx.emit(Event(type="debate", ts=now_wall(), data={
                "investigation_id": inv_id, "round": rnd, "verdict": critique.verdict, "reason": critique.reason}))
            if critique.verdict == "agree":
                outcome, final = "agreed", decision
                break
            if critique.verdict == "compromise":
                base = critique.counter or decision
                final = base.model_copy(update={"condition": critique.condition or base.condition
                                                or "Check the reading again in 10 minutes"})
                outcome = "compromise"
                break
            if rnd < s.debate_max_rounds:
                decision = await _guard(env, "Orchestrator", 5, llm_orch.propose, rules.propose,
                                        revise_with=(decision, critique))
        await env.set_step(6, "done")
        if outcome is None:
            await env.set_step(7, "running")
            final = await _guard(env, "Judge", 7, llm_judge.decide, rules.decide, decision, critique)
            outcome = "judge"
            await env.set_step(7, "done")
        else:
            await env.set_step(7, "skipped")

        await env.say("orchestrator" if outcome != "judge" else "judge", 7 if outcome == "judge" else 6, "decision",
                      final.headline + (f" Condition : {final.condition}" if final.condition else ""))
        await ctx.emit(Event(type="decision", ts=now_wall(), data={
            "investigation_id": inv_id, "outcome": outcome, "decision": final.model_dump(mode="json")}))
        await env.set_step(8, "running")
        await env.say("system", 8, "approval", "Waiting for human approval on the phone.")
        # cost, duration and trace link go with the request, so the phone and the drawer show them at once
        # (the full summary only returns after the Langfuse flush and the ClickHouse write)
        await ctx.emit(Event(type="approval_requested", ts=now_wall(), data={
            "investigation_id": inv_id, "mobile_path": f"/m/{inv_id}",
            "cost_usd": _cost(env.messages), "latency_ms": int((time.perf_counter() - t0) * 1000),
            "trace_url": trace.url}))

        summary.status, summary.outcome, summary.decision = "awaiting_approval", outcome, final  # type: ignore[assignment]
    except Exception as e:
        log.exception("investigation failed")
        summary.status = "failed"
        try:
            await env.say("system", 5, "thought", f"The investigation failed: {type(e).__name__}: {str(e)[:200]}")
        except Exception:
            pass
    finally:
        summary.finished_at = now_wall()
        summary.latency_ms = int((time.perf_counter() - t0) * 1000)
        summary.messages = env.messages
        summary.cost_usd = _cost(env.messages)
        trace.end(output=summary.decision.model_dump(mode="json") if summary.decision else {"status": summary.status})
        summary.trace_url = trace.url
        await asyncio.to_thread(_persist, ctx, inv_id, env.messages, summary)
    return summary
