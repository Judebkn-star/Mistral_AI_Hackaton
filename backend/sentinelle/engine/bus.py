"""Asyncio pub/sub bus with a small replay state for late SSE clients."""
from __future__ import annotations

import asyncio
import logging

from sentinelle.models import Event

log = logging.getLogger("sentinelle.bus")

# Event types replayed to a new subscriber (current investigation flow).
FLOW_TYPES = {
    "injection", "incident", "investigation_started", "plan_step", "agent_message",
    "debate", "decision", "approval_requested", "approved", "action_executed", "resolved",
}


class EventBus:
    def __init__(self, maxsize: int = 500) -> None:
        self.maxsize = maxsize
        self._subs: set[asyncio.Queue] = set()
        self.last_forecast: Event | None = None
        self.last_tick: Event | None = None
        self.flow: list[Event] = []

    def subscribe(self, replay: bool = True) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=self.maxsize)
        if replay:
            for ev in self.snapshot():
                q.put_nowait(ev)
        self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs.discard(q)

    def snapshot(self) -> list[Event]:
        out: list[Event] = []
        if self.last_forecast:
            out.append(self.last_forecast)
        out.extend(self.flow)
        if self.last_tick:
            out.append(self.last_tick)
        return out

    def clear(self) -> None:
        self.last_forecast = None
        self.last_tick = None
        self.flow = []

    def publish(self, ev: Event) -> None:
        if ev.type == "forecast":
            self.last_forecast = ev
        elif ev.type == "tick":
            self.last_tick = ev
        elif ev.type in FLOW_TYPES:
            if ev.type == "investigation_started":
                # keep the injection/incident that led here, drop older investigation events
                self.flow = [e for e in self.flow if e.type in ("injection", "incident")]
            self.flow.append(ev)
            if len(self.flow) > 400:
                self.flow = self.flow[-400:]
        for q in list(self._subs):
            try:
                q.put_nowait(ev)
            except asyncio.QueueFull:
                log.warning("dropping slow subscriber")
                self._subs.discard(q)

    @property
    def subscribers(self) -> int:
        return len(self._subs)
