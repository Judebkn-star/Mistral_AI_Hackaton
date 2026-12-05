"""Masquage des données personnelles avant tout appel au LLM."""
from __future__ import annotations

import re
from typing import Any

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "<EMAIL>"),
    (
        re.compile(
            r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
        ),
        "<ID>",
    ),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "<IP>"),
    # IPv6 complète (7 deux-points) ou abrégée (avec « :: »). Une heure comme 14:05:00
    # n'a que 2 deux-points et pas de « :: » : elle reste lisible pour l'enquête.
    (re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}\b"), "<IP>"),
    (
        re.compile(
            r"(?<![\w:])(?=[0-9a-fA-F:]*[0-9a-fA-F])"
            r"(?:[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{1,4})*)?::"
            r"(?:[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{1,4})*)?(?![\w:])"
        ),
        "<IP>",
    ),
    (
        re.compile(
            r"\b((?:user|customer|client|session|account|card)_?(?:id)?)\s*[=:]\s*[\w-]+",
            re.IGNORECASE,
        ),
        r"\1=<ID>",
    ),
]


def mask_pii(text: str) -> str:
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


def scrub(value: Any) -> Any:
    """Masque les chaînes d'une valeur quelconque (texte, dict, liste), sans toucher aux clés."""
    if isinstance(value, str):
        return mask_pii(value)
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v) for v in value]
    return value
