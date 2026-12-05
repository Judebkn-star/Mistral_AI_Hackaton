import asyncio
from datetime import datetime

from sentinelle.config import Settings
from sentinelle.engine.bus import EventBus
from sentinelle.engine.runner import Engine
from sentinelle.models import Event
from test_engine_fakes import make_fakes


async def wait_for(cond, timeout=5):
    for _ in range(int(timeout / 0.02)):
        if cond():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timeout")


def test_bus_drops_full_and_replays():
    async def go():
        bus = EventBus(maxsize=2)
        now = datetime.now()
        bus.publish(Event(type="forecast", ts=now, data={"a": 1}))
        q = bus.subscribe()
        assert q.qsize() == 1
        for i in range(5):
            bus.publish(Event(type="tick", ts=now, data={"i": i}))
        assert bus.subscribers == 0
    asyncio.run(go())


def test_full_flow_fake():
    async def go():
        eng = Engine(settings=Settings(tick_seconds=0.02), deps=make_fakes())
        await eng.start()
        try:
            q = eng.bus.subscribe()
            await eng.inject("payment_v23")
            await wait_for(lambda: any(i.status == "awaiting_approval" for i in eng.investigations.values()))
            assert eng.active_incidents == {"payment": "inc1"}
            assert await eng.approve("inv1", "yes") == "approved"
            await wait_for(lambda: eng.investigations["inv1"].status == "resolved")
            types = []
            while not q.empty():
                types.append(q.get_nowait().type)
            for t in ("injection", "incident", "approved", "action_executed", "resolved", "tick"):
                assert t in types
            await eng.reset()
            assert not eng.investigations and not eng.active_incidents
        finally:
            await eng.stop()
    asyncio.run(go())


def test_reject():
    async def go():
        eng = Engine(settings=Settings(tick_seconds=0.02), deps=make_fakes())
        await eng.start()
        try:
            await eng.inject("payment_v23")
            await wait_for(lambda: any(i.status == "awaiting_approval" for i in eng.investigations.values()))
            assert await eng.approve("inv1", "no") == "rejected"
            # still out of band: blocked, so no new investigation loop after a "no"
            assert "payment" in eng.active_incidents
            # a new injection frees it
            await eng.inject("payment_v23")
            assert "payment" not in eng.active_incidents
        finally:
            await eng.stop()
    asyncio.run(go())


def test_reset_publishes_event():
    async def go():
        eng = Engine(settings=Settings(tick_seconds=0.02), deps=make_fakes())
        await eng.start()
        try:
            q = eng.bus.subscribe(replay=False)
            await eng.reset()
            types = []
            while not q.empty():
                types.append(q.get_nowait().type)
            assert "reset" in types
        finally:
            await eng.stop()
    asyncio.run(go())


def test_ro_store_failure_gives_guarded_view():
    from sentinelle.db.store import GuardedStore, StoreError
    async def go():
        deps = make_fakes()
        rw = deps.get_store(False)

        def get_store(ro=False):
            if ro:
                raise RuntimeError("mauvais mot de passe agent")
            return rw
        deps.get_store = get_store
        eng = Engine(settings=Settings(tick_seconds=0.02), deps=deps)
        await eng.start()
        try:
            assert isinstance(eng.ro_store, GuardedStore) and eng.ro_degraded
            for bad in ("DROP TABLE sentinelle.requests_5m", "SELECT * FROM sentinelle_admin.injections"):
                try:
                    eng.ro_store.query(bad)
                    raise AssertionError(bad)
                except StoreError:
                    pass
        finally:
            await eng.stop()
    asyncio.run(go())


def test_unfixed_action_never_resolves():
    """The sandbox fixed nothing (wrong service): say so, no "resolved", the service is not stuck."""
    async def go():
        deps = make_fakes()
        deps.scenarios.apply_action = lambda s, i, a, t, service=None: False
        eng = Engine(settings=Settings(tick_seconds=0.02), deps=deps)
        await eng.start()
        try:
            q = eng.bus.subscribe(replay=False)
            await eng.inject("payment_v23")
            await wait_for(lambda: any(i.status == "awaiting_approval" for i in eng.investigations.values()))
            assert await eng.approve("inv1", "yes") == "approved"
            await asyncio.sleep(0.2)
            evs = []
            while not q.empty():
                evs.append(q.get_nowait())
            done = [e for e in evs if e.type == "action_executed"]
            assert done and done[0].data["fixed"] is False
            assert not any(e.type == "resolved" for e in evs)
            assert eng.investigations["inv1"].status != "resolved"
            assert "fixed no active outage" in eng.investigations["inv1"].messages[-1].text
            await eng.inject("payment_v23")
            assert "payment" not in eng.active_incidents
        finally:
            await eng.stop()
    asyncio.run(go())
