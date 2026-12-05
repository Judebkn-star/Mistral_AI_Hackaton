import pytest

from sentinelle_agents.config import Settings
from sentinelle_agents.llm import parse_json
from sentinelle_agents.pii import mask_pii, scrub
from sentinelle_agents.runner import run_investigation
from sentinelle_agents.stubs import build_stubs
from sentinelle_agents.tools import UnsafeSql, guard_readonly
from sentinelle_agents.tracing import LangfuseTracer, NoopTracer


def run(name):
    incident, llm, sql, forecast = build_stubs(name)
    return run_investigation(
        incident, llm=llm, sql=sql, forecast=forecast, settings=Settings(), tracer=NoopTracer()
    )


def types(result):
    return [e.type for e in result.events]


def test_accord_sans_juge():
    r = run("payment_v23")
    assert r.decision.action == "rollback"
    assert r.decision.outcome == "agreement"
    assert not any(e.agent == "judge" for e in r.events)
    assert r.decision.requires_human_yes


def test_compromis_garde_la_condition():
    r = run("cart_slow")
    assert r.decision.outcome == "compromise"
    assert "base" in r.decision.condition


def test_desaccord_va_au_juge_apres_deux_tours():
    r = run("traffic_spike")
    rounds = [e for e in r.events if e.type == "debate_round"]
    assert len(rounds) == 2
    assert any(e.agent == "judge" for e in r.events)
    assert r.decision.outcome == "disagreement"
    assert r.decision.dissent


def test_evenements_ordonnes_et_complets():
    r = run("payment_v23")
    t = types(r)
    assert t[0] == "run_started" and t[1] == "plan" and t[-1] == "run_finished"
    assert "decision" in t and "tool_call" in t
    assert [e.id for e in r.events] == list(range(1, len(r.events) + 1))


def test_pii_masquee():
    out = mask_pii("client jean@exemple.fr depuis 10.2.3.4, user_id=abc123")
    assert "jean@" not in out and "10.2.3.4" not in out and "abc123" not in out


@pytest.mark.parametrize(
    "q", ["DROP TABLE t", "SELECT 1; DROP TABLE t", "INSERT INTO t VALUES (1)", "SELECT * FROM t INTO OUTFILE 'x'"]
)
def test_sql_ecriture_refusee(q):
    with pytest.raises(UnsafeSql):
        guard_readonly(q)


def test_sql_select_accepte():
    assert guard_readonly("SELECT 1;") == "SELECT 1"
    assert guard_readonly("WITH a AS (SELECT 1) SELECT * FROM a")


def test_parse_json_tolere_le_texte_autour():
    assert parse_json('Voici :\n```json\n{"a": 1}\n```') == {"a": 1}


def test_ipv6_masquee_mais_heures_lisibles():
    out = mask_pii("à 2026-12-05 14:05:00 depuis 2001:db8::7334 et ::1, puis fe80:0:0:0:202:b3ff:fe1e:8329")
    assert "14:05:00" in out
    assert "2001:db8" not in out and "::1" not in out and "fe80" not in out
    assert out.count("<IP>") == 3


def test_scrub_parcourt_dicts_et_listes():
    out = scrub({"rows": ["10.0.0.1", {"mail": "a@b.fr"}], "n": 3})
    assert out == {"rows": ["<IP>", {"mail": "<EMAIL>"}], "n": 3}


class _FakeObs:
    def __init__(self, **kw):
        self.calls = [kw]

    def update(self, **kw):
        self.calls.append(kw)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeLangfuse:
    def __init__(self):
        self.obs = []

    def start_as_current_observation(self, **kw):
        self.obs.append(_FakeObs(**kw))
        return self.obs[-1]

    def get_current_trace_id(self):
        return "t1"


def test_langfuse_recoit_des_traces_masquees():
    tracer = LangfuseTracer.__new__(LangfuseTracer)
    tracer._lf = _FakeLangfuse()
    tracer._trace_id = None
    with tracer.run("enquete", input={"ip": "10.2.3.4"}) as root:
        with tracer.span("tool:sql", input="SELECT ...", as_type="tool") as t:
            t.update(output="client jean@exemple.fr depuis 10.2.3.4")
        with tracer.generation("orchestrator", "m", "user_id=abc123") as g:
            g.update(output="ok", usage_details={"input": 5}, cost_details={"total": 0.1})
        root.update(output={"who": ["jean@exemple.fr"]})
    sent = repr([o.calls for o in tracer._lf.obs])
    assert "10.2.3.4" not in sent and "jean@exemple.fr" not in sent and "abc123" not in sent
    gen = tracer._lf.obs[2].calls[1]
    assert gen["usage_details"] == {"input": 5} and gen["cost_details"] == {"total": 0.1}


def _orchestrator(script, steps=2):
    from sentinelle_agents.agents import Orchestrator
    from sentinelle_agents.stubs import SCENARIOS, ScriptedForecast, ScriptedLLM, ScriptedSql

    settings = Settings()
    settings.max_tool_steps = steps
    orch = Orchestrator(
        llm=ScriptedLLM({"orchestrator": script}), sql=ScriptedSql([]), forecast=ScriptedForecast([]),
        settings=settings, tracer=NoopTracer(),
    )
    return orch, SCENARIOS["payment_v23"]["incident"]


_SQL = {"tool": "sql", "input": "SELECT 1"}
_FINAL = {"final": {"action": "rollback", "action_target": "payment v2.3",
                    "forecast_range": {"q10": 0, "q50": 0.01, "q90": 0.03}}}


def test_orchestrateur_conclut_quand_les_etapes_sont_epuisees():
    orch, incident = _orchestrator([_SQL, _SQL, _FINAL])
    p = orch.investigate(incident)
    assert p.action == "rollback"
    assert "Plus aucun outil" in orch.history[-1]


def test_orchestrateur_sans_conclusion_rend_do_nothing_a_l_humain():
    orch, incident = _orchestrator([_SQL, _SQL, _SQL])
    p = orch.investigate(incident)
    assert p.action == "do_nothing"
    assert p.forecast_range.q90 == incident.forecast.q90
    assert p.notify[0].team == incident.service


def test_final_invalide_repart_a_l_agent():
    orch, incident = _orchestrator([{"final": {"action": "reboot"}}, _FINAL], steps=3)
    assert orch.investigate(incident).action == "rollback"
    assert any("invalide" in h for h in orch.history)
