"""Shared runtime for agents: message emission, tool calls with tracing, plan status."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from sentinelle.agents.tools import Toolbox, clean_rows
from sentinelle.config import Settings
from sentinelle.models import AgentMessage, Event, Incident, PlanStep

PLAN_TITLES = [
    (1, "Trouver la mesure hors fourchette", "orchestrator"),
    (2, "Trouver le service touché", "orchestrator"),
    (3, "Découper par version, région, endpoint et machine", "orchestrator"),
    (4, "Chercher un changement juste avant", "orchestrator"),
    (5, "Proposer une action du menu, avec la fourchette de Timestral", "orchestrator"),
    (6, "Contre-vérifier avec les chiffres (2 tours au plus)", "critic"),
    (7, "Trancher le désaccord (seulement s'il reste)", "judge"),
    (8, "Valider sur le téléphone", "human"),
]


def now_wall() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class AgentEnv:
    investigation_id: str
    incident: Incident
    tools: Toolbox
    settings: Settings
    emit: Callable[[Event], Awaitable[None]]
    plan: list[PlanStep]
    trace: Any
    llm: Any = None                      # LLMClient or None
    pace: float = 0.0                    # seconds between messages (rules mode)
    messages: list[AgentMessage] = field(default_factory=list)
    state: dict[str, Any] = field(default_factory=dict)

    # ---------------------------------------------------------------- plan
    async def set_step(self, step: int, status: str) -> None:
        p = self.plan[step - 1]
        if p.status == status:
            return
        p.status = status  # type: ignore[assignment]
        if self.trace is not None:
            if status == "running":
                self.trace.begin_step(step, p.title)
            elif status in ("done", "skipped"):
                self.trace.end_step()
        await self.emit(Event(type="plan_step", ts=now_wall(),
                              data={"investigation_id": self.investigation_id, "step": step, "status": status}))

    async def advance(self, step: int) -> None:
        """Mark every earlier orchestrator step done and `step` running."""
        for s in range(1, step):
            if self.plan[s - 1].status in ("pending", "running"):
                await self.set_step(s, "done")
        if self.plan[step - 1].status == "pending":
            await self.set_step(step, "running")

    # ---------------------------------------------------------------- messages
    async def say(self, agent: str, step: int, kind: str, text: str, **extra: Any) -> AgentMessage:
        msg = AgentMessage(investigation_id=self.investigation_id, agent=agent, step=step, kind=kind,  # type: ignore[arg-type]
                           text=text, ts=now_wall(), **extra)
        self.messages.append(msg)
        await self.emit(Event(type="agent_message", ts=msg.ts, data=msg.model_dump(mode="json")))
        if self.pace:
            await asyncio.sleep(self.pace)
        return msg

    async def call(self, agent: str, step: int, name: str, args: dict, llm_stats: dict | None = None) -> dict:
        res = await self.tools.call(name, args)
        stats = {}
        if llm_stats:
            stats = dict(model=llm_stats.get("model"), latency_ms=llm_stats.get("latency_ms"),
                         cost_usd=llm_stats.get("cost_usd"), input_tokens=llm_stats["usage"]["in"],
                         output_tokens=llm_stats["usage"]["out"])
        await self.say(agent, step, "tool_result", res.get("summary", ""), sql=res.get("sql"),
                       rows=clean_rows(res.get("rows")) or None, forecast=res.get("forecast"), **stats)
        return res
