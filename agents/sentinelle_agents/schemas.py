"""Formats échangés entre les agents, le back et le front.

Référence : docs/CONTRAT.md. Si ce fichier change, mettez le contrat à jour.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Metric = Literal["throughput", "latency_p95", "errors"]
Action = Literal["rollback", "add_capacity", "do_nothing"]
Outcome = Literal["agreement", "compromise", "disagreement"]
Verdict = Literal["agree", "compromise", "disagree"]
Actor = Literal["orchestrator", "critic", "judge", "human"]


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Band(BaseModel):
    q10: float
    q50: float
    q90: float


class ForecastRange(Band):
    unit: str = ""


class Incident(BaseModel):
    incident_id: str
    service: str
    metric: Metric
    observed: float
    forecast: Band
    anomaly_score: float
    detected_at: str = Field(default_factory=now_iso)


class Evidence(BaseModel):
    kind: Literal["sql", "forecast", "change"]
    summary: str
    query: Optional[str] = None


class Notify(BaseModel):
    team: str
    reason: str


class Proposal(BaseModel):
    """Sortie de l'Orchestrateur, avant le débat."""

    action: Action
    action_target: str = ""
    forecast_range: ForecastRange
    expected_if_no_action: Optional[Band] = None
    evidence: list[Evidence] = Field(default_factory=list)
    notify: list[Notify] = Field(default_factory=list)
    reasoning: str = ""


class CriticReply(BaseModel):
    verdict: Verdict
    message: str
    condition: Optional[str] = None


class JudgeRuling(BaseModel):
    ruling: Literal["orchestrator", "critic", "compromise"]
    action: Action
    message: str
    condition: Optional[str] = None


class Decision(BaseModel):
    incident_id: str
    service: str
    action: Action
    action_target: str = ""
    forecast_range: ForecastRange
    expected_if_no_action: Optional[Band] = None
    evidence: list[Evidence] = Field(default_factory=list)
    notify: list[Notify] = Field(default_factory=list)
    outcome: Outcome
    condition: Optional[str] = None
    dissent: Optional[str] = None
    requires_human_yes: bool = True


class PlanStep(BaseModel):
    n: int
    actor: Actor
    title: str


class Event(BaseModel):
    id: int
    ts: str = Field(default_factory=now_iso)
    run_id: str
    type: str
    agent: str = "system"
    data: dict[str, Any] = Field(default_factory=dict)
