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
        finally:
            await eng.stop()
    asyncio.run(go())
