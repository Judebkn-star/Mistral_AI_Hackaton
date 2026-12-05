import os

os.environ["SENTINELLE_NO_ENGINE"] = "1"

import pytest
from fastapi.testclient import TestClient

from sentinelle.api.main import app, build_numbers
from sentinelle.config import Settings
from sentinelle.engine.runner import Engine
from test_engine_fakes import make_fakes


@pytest.fixture
def client():
    eng = Engine(settings=Settings(tick_seconds=0.05), deps=make_fakes())
    app.state.engine = eng
    with TestClient(app) as c:
        c.portal.call(eng.start)
        yield c
        c.portal.call(eng.stop)
    app.state.engine = None


def test_basic_routes(client):
    h = client.get("/api/health").json()
    assert h["forecaster"] == "fake" and h["llm"] in ("rules", "mistral")
    assert client.get("/api/services").json()[0]["service"] == "payment"
    s = client.get("/api/series", params={"service": "payment", "metric": "error_rate"}).json()
    assert s["unit"] == "%" and s["points"] and s["forecast"]
    assert client.post("/api/demo/inject", json={"scenario": "nope"}).status_code == 422
    assert client.get("/api/investigations/zzz").status_code == 404
    r = client.get("/api/results").json()
    assert [n["key"] for n in r["numbers"]] == ["lead_time", "cause_found", "cost_duration", "payments_saved"]


def test_inject_approve_flow(client):
    import time
    assert client.post("/api/demo/inject", json={"scenario": "payment_v23"}).json()["injection_id"] == "inj1"
    for _ in range(100):
        lst = client.get("/api/investigations").json()
        if lst and lst[0]["status"] == "awaiting_approval":
            break
        time.sleep(0.05)
    assert lst[0]["messages"] == []
    iid = lst[0]["investigation_id"]
    assert client.get(f"/api/investigations/{iid}").json()["decision"]["action"] == "rollback"
    assert client.post(f"/api/investigations/{iid}/approve", json={"answer": "yes"}).json() == {"status": "approved"}
    for _ in range(100):
        if client.get(f"/api/investigations/{iid}").json()["status"] == "resolved":
            break
        time.sleep(0.05)
    assert client.get(f"/api/investigations/{iid}").json()["status"] == "resolved"
    assert client.post("/api/demo/reset").json() == {}


def test_sse(client):
    with client.stream("GET", "/api/stream") as r:
        for line in r.iter_lines():
            if line.startswith("data:"):
                assert '"type"' in line
                break


def test_numbers_unknown():
    assert all(n["value"] == "—" for n in build_numbers(None, None))
