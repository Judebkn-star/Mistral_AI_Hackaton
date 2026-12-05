"""Une enquête de bout en bout : détection reçue, enquête, débat, Juge, décision.

Le « oui » humain n'est pas ici : le back FastAPI le demande après l'événement `decision`.
"""
from __future__ import annotations

import itertools
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, Optional

from .agents import CallRecord, Critic, Judge, Orchestrator
from .config import Settings
from .llm import LLM
from .schemas import CriticReply, Decision, Event, Incident, PlanStep, Proposal
from .tools import ForecastTool, SqlTool
from .tracing import NoopTracer

DEFAULT_PLAN = [
    PlanStep(n=1, actor="orchestrator", title="Trouver la mesure qui sort de la fourchette"),
    PlanStep(n=2, actor="orchestrator", title="Trouver le service touché"),
    PlanStep(n=3, actor="orchestrator", title="Découper par version, région, endpoint et machine"),
    PlanStep(n=4, actor="orchestrator", title="Chercher un changement avant la panne"),
    PlanStep(n=5, actor="orchestrator", title="Choisir l'action et rédiger le correctif chiffré"),
    PlanStep(n=6, actor="critic", title="Contrôler la proposition avec les chiffres (2 tours au plus)"),
    PlanStep(n=7, actor="judge", title="Trancher si le désaccord reste"),
    PlanStep(n=8, actor="human", title="Valider d'un « oui » sur le téléphone"),
]


@dataclass
class RunResult:
    run_id: str
    decision: Decision
    events: list[Event]
    total_latency_ms: int
    total_cost_usd: float
    trace_url: Optional[str]


def run_investigation(
    incident: Incident,
    *,
    llm: LLM,
    sql: SqlTool,
    forecast: ForecastTool,
    settings: Settings,
    tracer: NoopTracer,
    emit: Callable[[Event], None] = lambda e: None,
) -> RunResult:
    run_id = f"run-{uuid.uuid4().hex[:8]}"
    counter = itertools.count(1)
    events: list[Event] = []
    totals = {"cost": 0.0}
    started = time.perf_counter()

    def send(type_: str, agent: str = "system", **data) -> None:
        ev = Event(id=next(counter), run_id=run_id, type=type_, agent=agent, data=data)
        events.append(ev)
        emit(ev)

    last: dict[str, CallRecord] = {}

    def on_call(rec: CallRecord) -> None:
        totals["cost"] += rec.result.cost_usd
        last[rec.agent] = rec

    def on_tool(tool: str, tool_input: str, output: str, latency_ms: int) -> None:
        send("tool_call", "orchestrator", tool=tool, input=tool_input, output=output, latency_ms=latency_ms)

    orch = Orchestrator(llm, sql, forecast, settings, tracer, on_tool=on_tool, on_call=on_call)
    critic = Critic(llm, settings, tracer, on_call=on_call)
    judge = Judge(llm, settings, tracer, on_call=on_call)

    def say(agent: str, rec_text: str, **extra) -> None:
        rec = last.get(agent)
        if rec:
            extra.update(
                model=rec.result.model,
                latency_ms=rec.result.latency_ms,
                cost_usd=round(rec.result.cost_usd, 6),
                tokens_in=rec.result.tokens_in,
                tokens_out=rec.result.tokens_out,
            )
        send("agent_message", agent, text=rec_text, **extra)

    with tracer.run("investigation", input=incident.model_dump(), metadata={"run_id": run_id}) as root:
        send("run_started", incident=incident.model_dump())
        send("plan", "orchestrator", steps=[s.model_dump() for s in DEFAULT_PLAN])
        send("step_started", "orchestrator", n=1)

        proposal = orch.investigate(incident)
        evidence_log = list(orch.history)
        say("orchestrator", proposal.reasoning or f"Je propose : {proposal.action}.", proposal=proposal.model_dump())

        critiques: list[CriticReply] = []
        outcome, condition, dissent = "disagreement", None, None
        agreed = False
        for round_n in range(1, settings.max_rounds + 1):
            send("step_started", "critic", n=6)
            send("debate_round", round=round_n, max_rounds=settings.max_rounds)
            reply = critic.review(incident, proposal, evidence_log, round_n)
            critiques.append(reply)
            say("critic", reply.message, verdict=reply.verdict, condition=reply.condition)
            if reply.verdict == "agree":
                outcome, agreed = "agreement", True
                break
            if reply.verdict == "compromise":
                outcome, condition, agreed = "compromise", reply.condition, True
                break
            if round_n < settings.max_rounds:
                proposal = orch.revise(proposal, reply)
                evidence_log = list(orch.history)
                say("orchestrator", proposal.reasoning or "Proposition révisée.", proposal=proposal.model_dump())

        if not agreed:
            send("step_started", "judge", n=7)
            ruling = judge.rule(incident, proposal, critiques)
            say("judge", ruling.message, ruling=ruling.ruling, action=ruling.action)
            proposal = proposal.model_copy(update={"action": ruling.action})
            if ruling.ruling == "compromise":
                outcome, condition = "compromise", ruling.condition
            else:
                outcome, dissent = "disagreement", critiques[-1].message

        decision = Decision(
            incident_id=incident.incident_id,
            service=incident.service,
            action=proposal.action,
            action_target=proposal.action_target,
            forecast_range=proposal.forecast_range,
            expected_if_no_action=proposal.expected_if_no_action,
            evidence=proposal.evidence,
            notify=proposal.notify,
            outcome=outcome,  # type: ignore[arg-type]
            condition=condition,
            dissent=dissent,
        )
        send("decision", decision=decision.model_dump())
        send("step_started", "human", n=8)
        root.update(output=decision.model_dump())

        total_ms = int((time.perf_counter() - started) * 1000)
        url = tracer.trace_url()
        send(
            "run_finished",
            trace_url=url,
            total_latency_ms=total_ms,
            total_cost_usd=round(totals["cost"], 6),
        )

    tracer.flush()
    return RunResult(run_id, decision, events, total_ms, totals["cost"], url)
