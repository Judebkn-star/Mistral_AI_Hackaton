"""Real modules (chDB temp dir, rules mode, no keys)."""
import asyncio
import os
import tempfile

import pytest

_tmp = tempfile.mkdtemp(prefix="sentinelle-test-")
os.environ["CHDB_PATH"] = _tmp
os.environ["TICK_SECONDS"] = "0.05"
os.environ["MISTRAL_API_KEY"] = ""
os.environ["CLICKHOUSE_HOST"] = ""

from sentinelle.config import get_settings  # noqa: E402


async def wait_for(cond, timeout=120):
    for _ in range(int(timeout / 0.1)):
        if cond():
            return
        await asyncio.sleep(0.1)
    raise AssertionError("timeout")


def test_real_flow():
    from sentinelle.engine.runner import Engine
    get_settings.cache_clear()
    s = get_settings()
    s.mistral_api_key = None
    assert str(s.chdb_path) == _tmp

    async def go():
        eng = Engine(settings=s)
        await eng.start()
        try:
            q = eng.bus.subscribe()
            await asyncio.sleep(0.3)
            await eng.inject("payment_v23")
            await wait_for(lambda: any(i.status == "awaiting_approval" for i in eng.investigations.values()))
            inv = next(iter(eng.investigations.values()))
            assert inv.incident.service in ("payment", "checkout")
            assert await eng.approve(inv.investigation_id, "yes") == "approved"
            await wait_for(lambda: inv.status == "resolved")
            types = set()
            while not q.empty():
                types.add(q.get_nowait().type)
            assert {"tick", "incident", "approved", "action_executed", "resolved"} <= types
        finally:
            await eng.stop()
    asyncio.run(go())
