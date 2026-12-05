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


def test_real_flow(tmp_path):
    from sentinelle.db import store as st
    from sentinelle.engine.runner import Engine
    os.environ["CHDB_PATH"] = str(tmp_path / "chdb")
    os.environ["TICK_SECONDS"] = "0.05"
    os.environ["MISTRAL_API_KEY"] = ""
    os.environ["CLICKHOUSE_HOST"] = ""
    os.environ["LANGFUSE_PUBLIC_KEY"] = ""
    os.environ["LANGFUSE_SECRET_KEY"] = ""
    get_settings.cache_clear()
    st._stores.clear()
    st._chdb_session = None
    s = get_settings()
    s.mistral_api_key = None
    s.langfuse_public_key = None
    s.langfuse_secret_key = None

    async def go():
        eng = Engine(settings=s)
        await eng.start()
        types: set[str] = set()
        q = eng.bus.subscribe()

        async def drain():
            while True:
                ev = await q.get()
                types.add(ev.type)

        drainer = asyncio.create_task(drain())
        try:
            await asyncio.sleep(0.3)
            await eng.inject("payment_v23")
            await wait_for(lambda: any(i.incident.service == "payment" and i.status == "awaiting_approval"
                                       for i in eng.investigations.values()))
            inv = next(i for i in eng.investigations.values() if i.incident.service == "payment")
            assert await eng.approve(inv.investigation_id, "yes") == "approved"
            await wait_for(lambda: inv.status == "resolved")
            await asyncio.sleep(0.05)
            assert {"tick", "incident", "approved", "action_executed", "resolved"} <= types
        finally:
            drainer.cancel()
            await eng.stop()
    asyncio.run(go())
