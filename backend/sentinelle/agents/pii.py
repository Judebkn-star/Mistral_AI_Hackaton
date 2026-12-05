"""Mask personal data (IP, e-mail, UUID, user ids, tokens) before any text reaches an LLM."""
from __future__ import annotations

import re
from typing import Any

_H = r"[0-9A-Fa-f]{1,4}"
_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"), "Bearer [TOKEN_MASQUÉ]"),
    (re.compile(r"(?i)\b(api[_-]?key|token|secret|authorization)(\s*[:=]\s*)[A-Za-z0-9._~+/=-]{8,}"),
     r"\1\2[TOKEN_MASQUÉ]"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"), "[EMAIL_MASQUÉ]"),
    (re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"), "[UUID_MASQUÉ]"),
    (re.compile(rf"(?<![0-9A-Fa-f:])(?:{_H}:){{7}}{_H}(?![0-9A-Fa-f:])"), "[IP_MASQUÉE]"),
    (re.compile(rf"(?<![0-9A-Fa-f:])(?:{_H}:){{1,7}}:(?:{_H}(?::{_H}){{0,6}})?(?![0-9A-Fa-f:])"), "[IP_MASQUÉE]"),
    (re.compile(rf"(?<![0-9A-Fa-f:])::(?:{_H}(?::{_H}){{0,6}})(?![0-9A-Fa-f:])"), "[IP_MASQUÉE]"),
    (re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"), "[IP_MASQUÉE]"),
    (re.compile(r"(?i)\b(user[_-]?id|uid|userid|(?:customer|client|session|account|card)[_-]?id)(\s*[:=]\s*)[\w-]+"),
     r"\1\2[ID_MASQUÉ]"),
]


def mask(text: str) -> str:
    if not isinstance(text, str):
        return text
    for pat, rep in _RULES:
        text = pat.sub(rep, text)
    return text


def mask_obj(o: Any) -> Any:
    """Recursively mask every string in a JSON-like structure."""
    if isinstance(o, str):
        return mask(o)
    if isinstance(o, dict):
        return {k: mask_obj(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [mask_obj(v) for v in o]
    return o
