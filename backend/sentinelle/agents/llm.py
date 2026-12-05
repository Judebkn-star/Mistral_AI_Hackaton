"""Async Mistral wrapper. The client is injectable so tests can mock it."""
from __future__ import annotations

import json
import time
from typing import Any

from sentinelle.agents.pii import mask_obj
from sentinelle.config import Settings


def _price(settings: Settings, model: str) -> tuple[float | None, float | None]:
    if model == settings.mistral_model_small:
        return settings.price_small_in, settings.price_small_out
    return settings.price_large_in, settings.price_large_out


def compute_cost(settings: Settings, model: str, tin: int, tout: int) -> float | None:
    pin, pout = _price(settings, model)
    if pin is None or pout is None:
        return None
    return (tin * pin + tout * pout) / 1_000_000


def _text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    parts = []
    for c in content:
        t = getattr(c, "text", None)
        if t is None and isinstance(c, dict):
            t = c.get("text")
        if t:
            parts.append(t)
    return "".join(parts)


class LLMClient:
    def __init__(self, settings: Settings, client: Any = None):
        self.settings = settings
        self._client = client

    @property
    def client(self):
        if self._client is None:
            from mistralai.client import Mistral
            self._client = Mistral(api_key=self.settings.mistral_api_key)
        return self._client

    async def chat(self, model: str, messages: list[dict], tools: list[dict] | None = None,
                   json_mode: bool = False) -> dict:
        """Returns {content, tool_calls[{id,name,arguments}], usage{in,out}, latency_ms, cost_usd, model}."""
        safe = mask_obj(messages)  # PII never leaves the process
        kwargs: dict[str, Any] = dict(model=model, messages=safe, temperature=0.1)
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        t0 = time.perf_counter()
        resp = await self.client.chat.complete_async(**kwargs)
        latency = int((time.perf_counter() - t0) * 1000)
        msg = resp.choices[0].message
        calls = []
        for tc in (getattr(msg, "tool_calls", None) or []):
            args = tc.function.arguments
            if isinstance(args, str):
                try:
                    args = json.loads(args) if args.strip() else {}
                except json.JSONDecodeError:
                    args = {}
            calls.append({"id": getattr(tc, "id", None) or f"call_{len(calls)}",
                          "name": tc.function.name, "arguments": args or {}})
        u = getattr(resp, "usage", None)
        tin = int(getattr(u, "prompt_tokens", 0) or 0)
        tout = int(getattr(u, "completion_tokens", 0) or 0)
        return {"content": _text(msg.content), "tool_calls": calls,
                "usage": {"in": tin, "out": tout}, "latency_ms": latency,
                "cost_usd": compute_cost(self.settings, model, tin, tout), "model": model}
