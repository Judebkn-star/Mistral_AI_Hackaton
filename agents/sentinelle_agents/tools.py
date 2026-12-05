"""Outils de l'Orchestrateur : SQL en lecture seule et Timestral."""
from __future__ import annotations

import os
import re
from typing import Protocol

_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|rename|grant|revoke|attach|detach|"
    r"optimize|system|kill|set|into\s+outfile)\b",
    re.IGNORECASE,
)


class UnsafeSql(ValueError):
    pass


def guard_readonly(query: str) -> str:
    """Refuse tout ce qui n'est pas un SELECT. L'utilisateur ClickHouse est aussi en lecture seule."""
    q = query.strip().rstrip(";").strip()
    if ";" in q:
        raise UnsafeSql("Une seule requête à la fois.")
    if not re.match(r"^(select|with)\b", q, re.IGNORECASE):
        raise UnsafeSql("Seules les requêtes SELECT sont permises.")
    if _FORBIDDEN.search(q):
        raise UnsafeSql("Mot-clé interdit dans la requête.")
    return q


class SqlTool(Protocol):
    def run(self, query: str) -> str: ...


class ForecastTool(Protocol):
    def run(self, service: str, metric: str) -> str: ...


class ClickHouseForecast:
    """Prévision Timestral stockée dans ClickHouse. À brancher sur la table de Natalia (docs/DONNEES.md)."""

    def run(self, service: str, metric: str) -> str:
        raise NotImplementedError(
            "Brancher sur la table des prévisions (série, heure, horizon, q10, q50, q90) dès que le schéma est connu."
        )


class ClickHouseSql:
    """SQL réel. Utilise l'utilisateur en lecture seule des agents (CLICKHOUSE_AGENT_*)."""

    def __init__(self, max_rows: int = 50):
        import clickhouse_connect

        self._client = clickhouse_connect.get_client(
            host=os.environ["CLICKHOUSE_HOST"],
            port=int(os.environ.get("CLICKHOUSE_PORT", "8443")),
            username=os.environ["CLICKHOUSE_AGENT_USER"],
            password=os.environ["CLICKHOUSE_AGENT_PASSWORD"],
            secure=True,
        )
        self._max_rows = max_rows

    def run(self, query: str) -> str:
        q = guard_readonly(query)
        result = self._client.query(q, settings={"max_execution_time": 10, "readonly": 1})
        rows = result.result_rows[: self._max_rows]
        header = " | ".join(result.column_names)
        body = "\n".join(" | ".join(str(v) for v in row) for row in rows)
        return f"{header}\n{body}" if rows else f"{header}\n(aucune ligne)"
