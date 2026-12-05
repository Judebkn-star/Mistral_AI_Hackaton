"""Appels aux modèles Mistral, avec masquage des données personnelles et mesure du coût."""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Protocol

from .config import Settings
from .pii import mask_pii


@dataclass
class LLMResult:
    text: str
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    cost_usd: float


class LLM(Protocol):
    def complete(self, *, model: str, system: str, user: str) -> LLMResult: ...


class MistralLLM:
    """Appelle l'API Mistral en mode JSON. Les prompts sont masqués avant l'envoi."""

    def __init__(self, settings: Settings, api_key: str | None = None):
        from mistralai.client import Mistral

        key = api_key or os.environ.get("MISTRAL_API_KEY")
        if not key:
            raise RuntimeError("MISTRAL_API_KEY manquant : voir .env.example")
        self._client = Mistral(api_key=key)
        self._settings = settings

    def complete(self, *, model: str, system: str, user: str) -> LLMResult:
        start = time.perf_counter()
        resp = self._client.chat.complete(
            model=model,
            messages=[
                {"role": "system", "content": mask_pii(system)},
                {"role": "user", "content": mask_pii(user)},
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
        )
        latency = int((time.perf_counter() - start) * 1000)
        usage = resp.usage
        t_in, t_out = int(usage.prompt_tokens or 0), int(usage.completion_tokens or 0)
        content = resp.choices[0].message.content
        if not isinstance(content, str):  # liste de morceaux
            content = "".join(getattr(c, "text", "") or "" for c in content)
        return LLMResult(
            text=content,
            model=model,
            tokens_in=t_in,
            tokens_out=t_out,
            latency_ms=latency,
            cost_usd=self._settings.cost(model, t_in, t_out),
        )


def parse_json(text: str) -> dict[str, Any]:
    """Extrait un objet JSON, même si le modèle l'entoure de texte ou de balises."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise ValueError(f"Pas de JSON dans la réponse : {text[:200]!r}")
        return json.loads(match.group(0))
