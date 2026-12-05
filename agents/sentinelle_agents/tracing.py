"""Traces Langfuse : une trace par enquête, avec latence et coût de chaque appel."""
from __future__ import annotations

import contextlib
import os
from typing import Any, Iterator, Optional


class Handle:
    """Poignée commune. La version sans Langfuse ne fait rien."""

    def update(self, **kwargs: Any) -> None:
        pass


class NoopTracer:
    @contextlib.contextmanager
    def run(self, name: str, input: Any = None, metadata: Optional[dict] = None) -> Iterator[Handle]:
        yield Handle()

    @contextlib.contextmanager
    def span(self, name: str, input: Any = None, as_type: str = "span") -> Iterator[Handle]:
        yield Handle()

    @contextlib.contextmanager
    def generation(self, name: str, model: str, input: Any = None) -> Iterator[Handle]:
        yield Handle()

    def trace_url(self) -> Optional[str]:
        return None

    def flush(self) -> None:
        pass


class LangfuseTracer(NoopTracer):
    """Envoie les traces au projet Langfuse (LANGFUSE_* dans .env)."""

    def __init__(self) -> None:
        from langfuse import Langfuse

        self._lf = Langfuse(
            public_key=os.environ["LANGFUSE_PUBLIC_KEY"],
            secret_key=os.environ["LANGFUSE_SECRET_KEY"],
            host=os.environ.get("LANGFUSE_HOST") or None,
        )
        self._trace_id: Optional[str] = None

    @contextlib.contextmanager
    def run(self, name: str, input: Any = None, metadata: Optional[dict] = None) -> Iterator[Handle]:
        with self._lf.start_as_current_observation(
            name=name, as_type="span", input=input, metadata=metadata
        ) as obs:
            self._trace_id = self._lf.get_current_trace_id()
            yield obs  # type: ignore[misc]

    @contextlib.contextmanager
    def span(self, name: str, input: Any = None, as_type: str = "span") -> Iterator[Handle]:
        with self._lf.start_as_current_observation(name=name, as_type=as_type, input=input) as obs:
            yield obs  # type: ignore[misc]

    @contextlib.contextmanager
    def generation(self, name: str, model: str, input: Any = None) -> Iterator[Handle]:
        with self._lf.start_as_current_observation(
            name=name, as_type="generation", model=model, input=input
        ) as obs:
            yield obs  # type: ignore[misc]

    def trace_url(self) -> Optional[str]:
        if not self._trace_id:
            return None
        try:
            return self._lf.get_trace_url(trace_id=self._trace_id)
        except Exception:
            return None

    def flush(self) -> None:
        self._lf.flush()


def make_tracer() -> NoopTracer:
    if os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"):
        return LangfuseTracer()
    return NoopTracer()
