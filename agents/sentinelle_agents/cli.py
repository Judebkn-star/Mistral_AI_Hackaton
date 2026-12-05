"""Lance une enquête en ligne de commande.

  python -m sentinelle_agents.cli --stub payment_v23      # sans clés, avec les faux scénarios
  python -m sentinelle_agents.cli --incident incident.json  # vrai Mistral + ClickHouse (clés dans .env)
"""
from __future__ import annotations

import argparse
import json
import sys

from .config import Settings
from .runner import run_investigation
from .schemas import Incident
from .stubs import SCENARIOS, build_stubs
from .tracing import NoopTracer, make_tracer


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="sentinelle-agents")
    p.add_argument("--stub", choices=sorted(SCENARIOS), help="scénario factice, sans clés")
    p.add_argument("--incident", help="fichier JSON d'un incident (voir docs/CONTRAT.md)")
    p.add_argument("--json", action="store_true", help="affiche les événements en JSON, un par ligne")
    args = p.parse_args(argv)

    settings = Settings.from_env()
    if args.stub:
        incident, llm, sql, forecast = build_stubs(args.stub)
        tracer = NoopTracer()
    elif args.incident:
        from .llm import MistralLLM
        from .tools import ClickHouseForecast, ClickHouseSql

        with open(args.incident) as f:
            incident = Incident.model_validate_json(f.read())
        llm, sql, forecast, tracer = MistralLLM(settings), ClickHouseSql(), ClickHouseForecast(), make_tracer()
    else:
        p.error("donnez --stub ou --incident")

    def show(ev) -> None:
        if args.json:
            print(ev.model_dump_json())
        else:
            text = ev.data.get("text") or ev.data.get("input") or ""
            print(f"[{ev.id:>2}] {ev.type:<15} {ev.agent:<12} {str(text)[:110]}")

    result = run_investigation(
        incident, llm=llm, sql=sql, forecast=forecast, settings=settings, tracer=tracer, emit=show
    )
    if not args.json:
        d = result.decision
        print(f"\nDécision : {d.action} ({d.outcome}), latence {result.total_latency_ms} ms, coût {result.total_cost_usd:.4f} $")
    return 0


if __name__ == "__main__":
    sys.exit(main())
