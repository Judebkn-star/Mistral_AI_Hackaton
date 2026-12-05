"""Shared data models. This file is the contract between the engine, the agents,
the data layer and the frontend (via JSON). Change it only through the integrator."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Metric = Literal["rps", "p95_ms", "error_rate"]          # throughput, p95 latency, error rate
Action = Literal["rollback", "scale_up", "do_nothing"]   # menu fixe
AgentName = Literal["orchestrator", "critic", "judge", "human", "system"]
Scenario = Literal["payment_v23", "cart_slow", "spike_after_deploy"]

METRIC_UNITS: dict[str, str] = {"rps": "req/s", "p95_ms": "ms", "error_rate": "%"}
# error_rate is stored as a fraction (0.0-1.0); the UI shows it as a percentage.


class Band(BaseModel):
    q10: float
    q50: float
    q90: float


class ForecastPoint(BaseModel):
    ts: datetime
    q10: float
    q50: float
    q90: float


class ForecastResult(BaseModel):
    service: str
    metric: Metric
    made_at: datetime          # sim time when the forecast was made
    model: str                 # "Timestral-209M" or "mock-seasonal" (never hide which one)
    model_size: str            # "209M" or "n/a"
    points: list[ForecastPoint]


class Incident(BaseModel):
    incident_id: str
    service: str
    metric: Metric
    ts: datetime               # sim time of the first out-of-band point
    value: float
    band: Band
    score: float               # anomaly score computed from the Timestral band
    detected_at: datetime      # sim time of detection


class PlanStep(BaseModel):
    step: int                  # 1..7, see docs/CONTRATS.md
    title: str                 # English
    actor: AgentName
    status: Literal["pending", "running", "done", "skipped"] = "pending"


class Evidence(BaseModel):
    sql: str | None = None
    finding: str               # English, one line


class Cause(BaseModel):
    service: str
    dimension: Literal["version", "region", "endpoint", "host", "config", "traffic", "unknown"]
    value: str | None = None   # e.g. "v2.3", "cart-2"
    change: str | None = None  # e.g. "Deploy payment v2.3 at 14:05"
    summary: str               # English


class ForecastRange(BaseModel):
    service: str
    metric: Metric
    horizon_minutes: int
    if_nothing: Band           # value at the horizon if nothing is done (Timestral)
    unit: str


class Impact(BaseModel):
    label: str                 # English, e.g. "failed payments per hour"
    if_nothing: Band
    saved_if_action: Band | None = None


class Decision(BaseModel):
    action: Action
    target: dict[str, str] = Field(default_factory=dict)   # e.g. {"service": "payment", "to_version": "v2.2"}
    condition: str | None = None                          # compromise only: condition that re-asks the human
    cause: Cause
    range: ForecastRange
    impact: Impact | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    notify: list[str] = Field(default_factory=list)        # English team names, e.g. "payments team", "customer support"
    headline: str                                         # one English line for the phone
    confidence: float = Field(ge=0, le=1, default=0.5)


class CritiqueVerdict(BaseModel):
    verdict: Literal["agree", "compromise", "disagree"]
    reason: str                                           # English, with numbers
    counter: Decision | None = None                       # for disagree / compromise
    condition: str | None = None                          # for compromise


class AgentMessage(BaseModel):
    investigation_id: str
    agent: AgentName
    step: int
    kind: Literal["plan", "thought", "tool_call", "tool_result", "proposal",
                  "critique", "verdict", "decision", "approval", "action"]
    text: str                                             # English, shown in the feed
    sql: str | None = None
    rows: list[dict[str, Any]] | None = None
    forecast: ForecastResult | None = None
    model: str | None = None
    latency_ms: int | None = None
    cost_usd: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    ts: datetime                                          # wall clock


class InvestigationSummary(BaseModel):
    investigation_id: str
    incident: Incident
    status: Literal["running", "awaiting_approval", "approved", "rejected", "resolved", "failed"]
    outcome: Literal["agreed", "compromise", "judge"] | None = None
    decision: Decision | None = None
    plan: list[PlanStep]
    messages: list[AgentMessage] = Field(default_factory=list)
    started_at: datetime                                  # wall clock
    finished_at: datetime | None = None
    latency_ms: int | None = None
    cost_usd: float | None = None
    llm_mode: Literal["mistral", "rules"] = "rules"
    trace_url: str | None = None
    cause_correct: bool | None = None


class Event(BaseModel):
    """SSE envelope. `type` values and `data` shapes: docs/CONTRATS.md, section 7."""
    type: str
    ts: datetime                                          # wall clock
    data: dict[str, Any]
