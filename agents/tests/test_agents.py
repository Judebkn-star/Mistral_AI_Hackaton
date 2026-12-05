import pytest

from sentinelle_agents.config import Settings
from sentinelle_agents.llm import parse_json
from sentinelle_agents.pii import mask_pii
from sentinelle_agents.runner import run_investigation
from sentinelle_agents.stubs import build_stubs
from sentinelle_agents.tools import UnsafeSql, guard_readonly
from sentinelle_agents.tracing import NoopTracer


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
