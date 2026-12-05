"""Faux modèles et fausses données, pour développer et tester SANS clés ni ClickHouse.

À ne jamais utiliser en démo : en vrai, aucune réponse n'est écrite dans le code (SPECS.md, comportement 6).
Ces scénarios servent seulement à brancher le back et le front avant que Natalia livre les vraies données.
"""
from __future__ import annotations

import json
from collections import deque
from typing import Any

from .agents import CRITIC_SYSTEM, JUDGE_SYSTEM, ORCHESTRATOR_SYSTEM
from .llm import LLMResult
from .schemas import Incident


class ScriptedLLM:
    """Rend des réponses scriptées, par rôle (Orchestrateur, Critique, Juge)."""

    def __init__(self, script: dict[str, list[dict[str, Any]]]):
        self._queues = {k: deque(v) for k, v in script.items()}

    def complete(self, *, model: str, system: str, user: str) -> LLMResult:
        role = (
            "critic" if system == CRITIC_SYSTEM else "judge" if system == JUDGE_SYSTEM else "orchestrator"
        )
        assert system in (ORCHESTRATOR_SYSTEM, CRITIC_SYSTEM, JUDGE_SYSTEM)
        queue = self._queues.get(role)
        if not queue:
            raise RuntimeError(f"Plus de réponse scriptée pour {role}")
        text = json.dumps(queue.popleft(), ensure_ascii=False)
        return LLMResult(
            text=text,
            model=model,
            tokens_in=len(user) // 4,
            tokens_out=len(text) // 4,
            latency_ms=400,
            cost_usd=0.0021,
        )


class ScriptedSql:
    def __init__(self, outputs: list[str]):
        self._outputs = deque(outputs)

    def run(self, query: str) -> str:
        from .tools import guard_readonly

        guard_readonly(query)
        return self._outputs.popleft() if self._outputs else "(aucune ligne)"


class ScriptedForecast:
    def __init__(self, outputs: list[str]):
        self._outputs = deque(outputs)

    def run(self, service: str, metric: str) -> str:
        return self._outputs.popleft() if self._outputs else "q10=0 q50=0 q90=0"


def _final(**kw: Any) -> dict[str, Any]:
    return {"final": kw}


SCENARIOS: dict[str, dict[str, Any]] = {
    "payment_v23": {
        "incident": Incident(
            incident_id="inc-payment-v23", service="payment", metric="errors",
            observed=0.42, forecast={"q10": 0.0, "q50": 0.01, "q90": 0.03}, anomaly_score=14.2,
        ),
        "sql": [
            "version | erreurs\nv2.3 | 0.97\nv2.2 | 0.01",
            "déploiement | heure\npayment v2.3 | 12:31",
        ],
        "forecast": ["q10=0.00 q50=0.01 q90=0.03"],
        "llm": {
            "orchestrator": [
                {"tool": "sql", "input": "SELECT version, avg(is_error) FROM telemetry GROUP BY version"},
                {"tool": "sql", "input": "SELECT name, ts FROM deployments ORDER BY ts DESC LIMIT 1"},
                _final(
                    action="rollback", action_target="payment v2.3",
                    forecast_range={"q10": 0.0, "q50": 0.01, "q90": 0.03, "unit": "ratio d'erreurs"},
                    expected_if_no_action={"q10": 0.30, "q50": 0.42, "q90": 0.55},
                    evidence=[
                        {"kind": "sql", "summary": "97 % des erreurs sur la version v2.3", "query": "SELECT version ..."},
                        {"kind": "change", "summary": "Déploiement de v2.3 à 12h31, 9 min avant la panne"},
                    ],
                    notify=[{"team": "paiement", "reason": "Propriétaire du service"},
                            {"team": "support client", "reason": "Prévenir les clients"}],
                    reasoning="Les erreurs viennent de la v2.3, déployée juste avant. Retour arrière.",
                ),
            ],
            "critic": [{"verdict": "agree", "message": "Les chiffres concordent : 0.97 d'erreurs sur v2.3 contre 0.01 sur v2.2."}],
        },
    },
    "cart_slow": {
        "incident": Incident(
            incident_id="inc-cart-slow", service="cart", metric="latency_p95",
            observed=2400, forecast={"q10": 300, "q50": 380, "q90": 520}, anomaly_score=9.1,
        ),
        "sql": ["endpoint | p95_ms\n/cart/add | 2600\n/cart/view | 410"],
        "forecast": ["q10=300 q50=380 q90=520"],
        "llm": {
            "orchestrator": [
                {"tool": "sql", "input": "SELECT endpoint, quantile(0.95)(latency) FROM telemetry GROUP BY endpoint"},
                _final(
                    action="add_capacity", action_target="cart /cart/add",
                    forecast_range={"q10": 300, "q50": 400, "q90": 560, "unit": "ms"},
                    evidence=[{"kind": "sql", "summary": "Seul /cart/add ralentit (2600 ms)", "query": "SELECT endpoint ..."}],
                    notify=[{"team": "panier", "reason": "Propriétaire du service"}],
                    reasoning="Un seul endpoint est lent, sans déploiement récent : j'ajoute de la capacité.",
                ),
            ],
            "critic": [{
                "verdict": "compromise",
                "message": "Pas de déploiement, d'accord pour la capacité. Mais /cart/add peut dépendre d'une base saturée.",
                "condition": "Ajouter la capacité seulement si la latence de la base reste sous 100 ms.",
            }],
        },
    },
    "traffic_spike": {
        "incident": Incident(
            incident_id="inc-traffic-spike", service="web", metric="throughput",
            observed=5200, forecast={"q10": 1800, "q50": 2100, "q90": 2600}, anomaly_score=11.7,
        ),
        "sql": ["événement | heure\ndéploiement web v5.1 | 14:02\npic de requêtes | 14:04"],
        "forecast": ["q10=1800 q50=2100 q90=2600"],
        "llm": {
            "orchestrator": [
                {"tool": "sql", "input": "SELECT kind, ts FROM events ORDER BY ts DESC LIMIT 5"},
                _final(
                    action="rollback", action_target="web v5.1",
                    forecast_range={"q10": 1800, "q50": 2200, "q90": 2700, "unit": "req/min"},
                    evidence=[{"kind": "change", "summary": "Déploiement de web v5.1 à 14h02, pic à 14h04"}],
                    notify=[{"team": "web", "reason": "Propriétaire du service"}],
                    reasoning="Le pic suit de 2 min le déploiement : cause probable, retour arrière.",
                ),
                _final(
                    action="rollback", action_target="web v5.1",
                    forecast_range={"q10": 1800, "q50": 2200, "q90": 2700, "unit": "req/min"},
                    evidence=[{"kind": "change", "summary": "Déploiement de web v5.1 à 14h02, pic à 14h04"}],
                    notify=[{"team": "web", "reason": "Propriétaire du service"}],
                    reasoning="Je maintiens : le délai de 2 min est trop court pour un hasard.",
                ),
            ],
            "critic": [
                {"verdict": "disagree", "message": "Un pic de trafic réel peut aussi être une campagne marketing. Rien ne prouve la v5.1."},
                {"verdict": "disagree", "message": "Toujours deux causes possibles. Un retour arrière coupe aussi les ventes en cours."},
            ],
            "judge": [{
                "ruling": "orchestrator", "action": "rollback",
                "message": "Le déploiement précède le pic de 2 min : je suis l'Orchestrateur. L'humain tranche.",
            }],
        },
    },
}


def build_stubs(name: str) -> tuple[Incident, ScriptedLLM, ScriptedSql, ScriptedForecast]:
    sc = SCENARIOS[name]
    return sc["incident"], ScriptedLLM(sc["llm"]), ScriptedSql(sc["sql"]), ScriptedForecast(sc["forecast"])
