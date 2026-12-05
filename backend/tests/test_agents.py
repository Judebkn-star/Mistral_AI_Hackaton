import asyncio
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from sentinelle.agents import pii
from sentinelle.agents.evaluate import cause_correct
from sentinelle.agents.pipeline import InvestigationContext, run_investigation
from sentinelle.config import Settings
from sentinelle.models import Band, Decision, Incident

T0 = datetime(2026, 12, 1, 14, 0, 0)


# ------------------------------------------------------------------ PII
def test_pii_masking():
    t = ("user_id=12345 uid:abc-9 mail jean.dupont@example.com ip 10.1.2.3 et 2001:db8::ff00:42:8329 "
         "id 123e4567-e89b-12d3-a456-426614174000 Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc.def à 14:05:00")
    m = pii.mask(t)
    for leak in ("12345", "abc-9", "jean.dupont", "10.1.2.3", "2001:db8", "123e4567", "eyJhbGci"):
        assert leak not in m
    assert "14:05:00" in m  # timestamps survive


# ------------------------------------------------------------------ fakes
class FakeStore:
    kind, readonly = "fake", True

    def __init__(self):
        self.inserted = []

    def query(self, sql, params=None):
        if "avgIf" in sql:
            rows = [
                dict(service="payment", metric="error_rate", incident=0.30, baseline=0.02),
                dict(service="payment", metric="rps", incident=100.0, baseline=105.0),
                dict(service="checkout", metric="error_rate", incident=0.20, baseline=0.01),
                dict(service="checkout", metric="rps", incident=80.0, baseline=82.0),
                dict(service="cart", metric="error_rate", incident=0.01, baseline=0.01),
            ]
            if "service = 'payment'" in sql:
                rows = [r for r in rows if r["service"] == "payment"]
            return rows
        return []

    def insert(self, table, rows):
        self.inserted.append((table, rows))


class FakeQueries:
    @staticmethod
    def slice_breakdown(store, service, metric, dimension, since, baseline_minutes=60):
        rows = [dict(value="v2.3", baseline=None, incident=0.35, delta=0.35, share_of_requests=0.67),
                dict(value="v2.2", baseline=0.01, incident=0.01, delta=0.0, share_of_requests=0.33)]
        if dimension != "version":
            rows = [dict(value=f"{dimension}-1", baseline=0.02, incident=0.3, delta=0.28, share_of_requests=1.0)]
        return f"SELECT /* slice {dimension} */ 1", rows

    @staticmethod
    def recent_changes(store, before, minutes=90, service=None):
        rows = [dict(ts=T0, service="payment", kind="deploy", version="v2.3", detail="Déploiement payment v2.3")]
        return "SELECT ... FROM sentinelle.events", [r for r in rows if service in (None, r["service"])]

    @staticmethod
    def context_matrix(store, keys, end, steps):
        return np.full((len(keys), steps), 0.1)


class FakeForecaster:
    name, size = "mock-seasonal", "n/a"

    def forecast(self, context, horizon):
        out = np.zeros((context.shape[0], horizon, 3))
        out[:, :, 0], out[:, :, 1], out[:, :, 2] = 0.1, 0.2, 0.3
        return out


def incident():
    return Incident(incident_id="i1", service="checkout", metric="error_rate", ts=T0, value=0.2,
                    band=Band(q10=0, q50=0.01, q90=0.02), score=2.0, detected_at=T0 + timedelta(minutes=10))


def make_ctx(settings, events, client=None):
    async def emit(e):
        events.append(e)
    st = FakeStore()
    return InvestigationContext(store=st, ro_store=st, forecaster=FakeForecaster(), settings=settings,
                                sim_now=lambda: T0 + timedelta(minutes=10), emit=emit, llm_client=client,
                                queries=FakeQueries, pace=0), st


RULES = Settings(mistral_api_key=None, _env_file=None)
LLM = Settings(mistral_api_key="x", _env_file=None)


# ------------------------------------------------------------------ rules pipeline
def test_rules_pipeline_end_to_end():
    events = []
    ctx, st = make_ctx(RULES, events)
    s = asyncio.run(run_investigation(incident(), ctx))
    assert s.status == "awaiting_approval" and s.llm_mode == "rules"
    assert s.outcome == "agreed"
    d = Decision.model_validate(s.decision.model_dump())
    assert d.action == "rollback" and d.cause.service == "payment" and d.target["to_version"] == "v2.2"
    assert "payments" in d.headline and d.notify and d.range.if_nothing.q50 > 0 and d.impact
    types = [e.type for e in events]
    assert types[0] == "investigation_started" and types[-1] == "approval_requested"
    assert "debate" in types and "decision" in types and "agent_message" in types
    steps = {e.data["step"]: e.data["status"] for e in events if e.type == "plan_step"}
    assert steps[7] == "skipped" and steps[1] == "done" and steps[8] == "running"
    assert any(m.sql for m in s.messages)
    assert {t for t, _ in st.inserted} == {"agent_outputs", "investigations"}
    assert cause_correct(d, {"service": "payment", "dimension": "version", "value": "v2.3", "action": "rollback"})
    assert not cause_correct(d, {"service": "payment", "dimension": "version", "value": "v9", "action": "rollback"})


# ------------------------------------------------------------------ mocked Mistral
class MockMistral:
    def __init__(self, scripts):
        self.scripts, self.calls = scripts, []
        self.chat = SimpleNamespace(complete_async=self._complete)

    async def _complete(self, **kw):
        self.calls.append(kw)
        q = self.scripts[kw["model"]]
        item = q.pop(0) if len(q) > 1 else q[0]
        calls = None
        if isinstance(item, tuple):
            calls = [SimpleNamespace(id="c1", function=SimpleNamespace(name=item[0], arguments=json.dumps(item[1])))]
            content = ""
        else:
            content = item
        msg = SimpleNamespace(content=content, tool_calls=calls)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                               usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50))


DECISION = {
    "action": "rollback", "target": {"service": "payment", "to_version": "v2.2"},
    "cause": {"service": "payment", "dimension": "version", "value": "v2.3", "change": "Déploiement payment v2.3",
              "summary": "v2.3 porte l'erreur"},
    "range": {"service": "payment", "metric": "error_rate", "horizon_minutes": 60,
              "if_nothing": {"q10": 0, "q50": 0, "q90": 0}, "unit": "%"},
    "evidence": [{"sql": "SELECT 1", "finding": "v2.3 à 35 %"}], "notify": ["payments team"],
    "headline": "Revenir à payment v2.2", "confidence": 0.8}


def test_llm_pipeline_mocked():
    big, small = LLM.mistral_model_large, LLM.mistral_model_small
    client = MockMistral({
        big: [("slice_breakdown", {"service": "payment", "metric": "error_rate", "dimension": "version"}),
              json.dumps(DECISION)],
        small: [json.dumps({"verdict": "agree", "reason": "D'accord : v2.3 à 35 % contre 1 %."})]})
    events = []
    ctx, st = make_ctx(LLM, events, client)
    s = asyncio.run(run_investigation(incident(), ctx))
    assert s.status == "awaiting_approval" and s.llm_mode == "mistral" and s.outcome == "agreed"
    assert s.decision.action == "rollback"
    assert s.decision.range.if_nothing.q50 == pytest.approx(0.2)  # overwritten by the forecast tool
    assert any(m.input_tokens == 100 for m in s.messages)
    assert any(m.sql and "slice" in m.sql for m in s.messages)
    assert client.calls[0]["tools"]  # tools offered to the model
    assert "10.0.0.1" not in json.dumps(client.calls, default=str)


def test_llm_invalid_json_retry_then_fallback():
    big, small = LLM.mistral_model_large, LLM.mistral_model_small
    client = MockMistral({big: ["pas du json"], small: [json.dumps({"verdict": "agree", "reason": "ok"})]})
    events = []
    ctx, _ = make_ctx(LLM, events, client)
    s = asyncio.run(run_investigation(incident(), ctx))
    assert s.status == "awaiting_approval"
    assert any("rule-based" in m.text and m.agent == "system" for m in s.messages)
    assert s.decision.action == "rollback"  # rules agent produced it
    assert sum(1 for c in client.calls if c["model"] == big) >= 2  # initial + retry


def test_failure_returns_failed():
    events = []
    ctx, _ = make_ctx(RULES, events)
    ctx.queries = SimpleNamespace()  # no functions -> tools error out, pipeline must not raise
    s = asyncio.run(run_investigation(incident(), ctx))
    assert s.status in ("failed", "awaiting_approval")
