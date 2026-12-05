"""Langfuse (OpenTelemetry-based v5) wrapper with a no-op fallback when keys are missing."""
from __future__ import annotations

import logging
import os
from typing import Any

from sentinelle.config import Settings

log = logging.getLogger("sentinelle.tracing")


class NoopTrace:
    url: str | None = None
    enabled = False

    def begin_step(self, step: int, title: str, input: Any = None) -> None: ...
    def end_step(self, output: Any = None) -> None: ...
    def generation(self, name: str, model: str, input: Any, output: Any, usage: dict | None = None,
                   cost_usd: float | None = None, latency_ms: int | None = None) -> None: ...
    def score(self, name: str, value: float, comment: str | None = None) -> None: ...
    def end(self, output: Any = None) -> None: ...


class LangfuseTrace(NoopTrace):
    enabled = True

    def __init__(self, lf: Any, root: Any):
        self.lf, self.root, self.cur = lf, root, None
        self.trace_id = getattr(root, "trace_id", None)
        try:
            self.url = lf.get_trace_url(trace_id=self.trace_id)
        except Exception:
            self.url = None

    def begin_step(self, step, title, input=None):
        self.end_step()
        try:
            self.cur = self.root.start_observation(name=f"step {step}: {title}", as_type="span", input=input)
        except Exception as e:  # tracing must never break an investigation
            log.warning("langfuse span: %s", e)

    def end_step(self, output=None):
        if self.cur is not None:
            try:
                self.cur.update(output=output)
                self.cur.end()
            except Exception:
                pass
            self.cur = None

    def generation(self, name, model, input, output, usage=None, cost_usd=None, latency_ms=None):
        try:
            parent = self.cur or self.root
            g = parent.start_observation(
                name=name, as_type="generation", model=model, input=input, output=output,
                usage_details={"input": usage["in"], "output": usage["out"]} if usage else None,
                cost_details={"total": cost_usd} if cost_usd is not None else None,
                metadata={"latency_ms": latency_ms})
            g.end()
        except Exception as e:
            log.warning("langfuse generation: %s", e)

    def score(self, name, value, comment=None):
        try:
            self.lf.create_score(name=name, value=float(value), trace_id=self.trace_id, comment=comment)
        except Exception as e:
            log.warning("langfuse score: %s", e)

    def end(self, output=None):
        self.end_step()
        try:
            self.root.update(output=output)
            self.root.end()
            self.lf.flush()
        except Exception:
            pass


class Tracer:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.lf = None
        if settings.tracing_mode == "langfuse":
            try:
                from langfuse import Langfuse
                kw: dict[str, Any] = dict(public_key=settings.langfuse_public_key,
                                          secret_key=settings.langfuse_secret_key)
                if settings.langfuse_host:
                    kw["host"] = settings.langfuse_host
                self.lf = Langfuse(**kw)
            except Exception as e:
                log.warning("langfuse disabled: %s", e)

    @property
    def enabled(self) -> bool:
        return self.lf is not None

    def start_trace(self, name: str, input: Any = None, metadata: Any = None) -> NoopTrace:
        if not self.lf:
            return NoopTrace()
        try:
            root = self.lf.start_observation(name=name, as_type="span", input=input, metadata=metadata)
            return LangfuseTrace(self.lf, root)
        except Exception as e:
            log.warning("langfuse trace: %s", e)
            return NoopTrace()

    def score_trace(self, trace_id: str, name: str, value: float) -> None:
        if self.lf:
            try:
                self.lf.create_score(name=name, value=float(value), trace_id=trace_id)
            except Exception:
                pass

    def dataset_item(self, dataset: str, input: Any, expected: Any, trace_id: str | None = None) -> None:
        if not self.lf:
            return
        try:
            try:
                self.lf.create_dataset(name=dataset)
            except Exception:
                pass
            self.lf.create_dataset_item(dataset_name=dataset, input=input, expected_output=expected,
                                        source_trace_id=trace_id)
        except Exception as e:
            log.warning("langfuse dataset: %s", e)

    def flush(self) -> None:
        if self.lf:
            try:
                self.lf.flush()
            except Exception:
                pass


_tracers: dict[tuple, Tracer] = {}


def get_tracer(settings: Settings) -> Tracer:
    key = (settings.langfuse_public_key, settings.langfuse_secret_key, settings.langfuse_host)
    if key not in _tracers:
        _tracers[key] = Tracer(settings)
    return _tracers[key]
