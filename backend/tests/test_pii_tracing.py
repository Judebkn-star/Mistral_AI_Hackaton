"""Masquage avant Langfuse et cas repris de l'ancien paquet agents/ (IPv6, heures, identifiants)."""
from __future__ import annotations

import json

from sentinelle.agents import pii
from sentinelle.agents.tracing import LangfuseTrace

SECRET = "client a@b.fr depuis 10.0.0.12, session_id=s9"


def test_ipv6_full_and_compressed():
    assert pii.mask("ip 2001:0db8:85a3:0000:0000:8a2e:0370:7334 ko") == "ip [IP_MASQUÉE] ko"
    assert "fe80" not in pii.mask("ip fe80::1")
    assert "2001" not in pii.mask("vers 2001:db8::8a2e:370:7334")


def test_times_and_versions_stay_readable():
    for t in ("panne à 14:05:00 puis 23:30", "ts 2026-10-22 23:30:00", "version v2.3 sur payment-1", "ratio 3:1"):
        assert pii.mask(t) == t


def test_more_id_keys():
    m = pii.mask("session_id=s9 account_id: 42 card_id=4111 client_id=c7")
    for raw in ("s9", "42", "4111", "c7"):
        assert raw not in m


class _Obs:
    def __init__(self, log, **kw):
        self.log = log
        log.append(kw)
        self.trace_id = "t1"

    def start_observation(self, **kw):
        return _Obs(self.log, **kw)

    def update(self, **kw):
        self.log.append(kw)

    def end(self):
        pass


class _FakeLangfuse:
    def __init__(self):
        self.log: list[dict] = []

    def get_trace_url(self, trace_id):
        return None

    def create_score(self, **kw):
        self.log.append(kw)

    def flush(self):
        pass


def test_nothing_reaches_langfuse_unmasked():
    lf = _FakeLangfuse()
    root = _Obs(lf.log, input={"incident": SECRET})
    tr = LangfuseTrace(lf, root)
    tr.begin_step(1, "étape", input={"q": SECRET})
    tr.generation("orchestrator", "m", input=SECRET, output=SECRET)
    tr.end_step(output=[SECRET])
    tr.score("cause", 1.0, comment=SECRET)
    tr.end(output={"decision": {"evidence": SECRET}})
    sent = json.dumps(lf.log[1:], ensure_ascii=False, default=str)  # lf.log[0] : la racine fictive, créée hors du wrapper
    for raw in ("a@b.fr", "10.0.0.12", "s9"):
        assert raw not in sent
    assert "[EMAIL_MASQUÉ]" in sent
