"""Traces Langfuse : une trace par enquête, avec latence et coût de chaque appel.

Tout ce qui part chez Langfuse est masqué (IP, e-mails, identifiants), comme les prompts
envoyés à Mistral : les sorties SQL brutes y passent, et le jury a accès au projet.
"""
from __future__ import annotations

import contextlib
import os
from typing import Any, Iterator, Optional

from .pii import scrub

# Champs libres d'une observation. Les compteurs (usage_details, cost_details) restent intacts.
_MASKED_FIELDS = ("input", "output", "metadata", "status_message")


def _masked(kwargs: dict[str, Any]) -> dict[str, Any]:
    return {k: scrub(v) if k in _MASKED_FIELDS else v for k, v in kwargs.items()}


class Handle:
    """Poignée commune. La version sans Langfuse ne fait rien."""

    def update(self, **kwargs: Any) -> None:
        pass


class _MaskedHandle(Handle):
    """Enveloppe une observation Langfuse et masque chaque update avant l'envoi."""

    def __init__(self, obs: Any) -> None:
        self._obs = obs

    def update(self, **kwargs: Any) -> None:
        self._obs.update(**_masked(kwargs))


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
            name=name, as_type="span", input=scrub(input), metadata=scrub(metadata)
        ) as obs:
            self._trace_id = self._lf.get_current_trace_id()
            yield _MaskedHandle(obs)

    @contextlib.contextmanager
    def span(self, name: str, input: Any = None, as_type: str = "span") -> Iterator[Handle]:
        with self._lf.start_as_current_observation(
            name=name, as_type=as_type, input=scrub(input)
        ) as obs:
            yield _MaskedHandle(obs)

    @contextlib.contextmanager
    def generation(self, name: str, model: str, input: Any = None) -> Iterator[Handle]:
        with self._lf.start_as_current_observation(
            name=name, as_type="generation", model=model, input=scrub(input)
        ) as obs:
            yield _MaskedHandle(obs)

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
