"""Les trois agents : Orchestrateur, Critique, Juge.

Chaque agent reçoit du texte et rend un JSON. Les modèles sont réglés dans config.py.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable, Optional

from pydantic import ValidationError

from .config import Settings
from .llm import LLM, LLMResult, parse_json
from .schemas import CriticReply, ForecastRange, Incident, JudgeRuling, Notify, Proposal
from .tools import ForecastTool, SqlTool, UnsafeSql
from .tracing import NoopTracer

ORCHESTRATOR_SYSTEM = """Tu es l'Orchestrateur de Sentinelle, un agent d'astreinte.
Une mesure vient de sortir de la fourchette prévue par Timestral. Tu enquêtes avec la même méthode pour toute panne :
1. Confirme quelle mesure sort de la fourchette : débit, latence p95 ou erreurs.
2. Trouve le service touché.
3. Découpe par version, région, endpoint et machine.
4. Cherche un changement juste avant la panne : déploiement, configuration, pic de trafic.
5. Choisis une action dans ce menu fixe : rollback, add_capacity, do_nothing. Dis qui prévenir.

Outils (un seul par réponse) :
- {"tool": "sql", "input": "SELECT ..."} : SQL ClickHouse en lecture seule.
- {"tool": "forecast", "input": {"service": "...", "metric": "..."}} : prévision Timestral (q10, q50, q90).

Quand tu as assez de preuves, réponds avec un seul objet :
{"final": {"action": "rollback|add_capacity|do_nothing", "action_target": "...",
 "forecast_range": {"q10": 0, "q50": 0, "q90": 0, "unit": "..."},
 "expected_if_no_action": {"q10": 0, "q50": 0, "q90": 0},
 "evidence": [{"kind": "sql|forecast|change", "summary": "...", "query": "..."}],
 "notify": [{"team": "...", "reason": "..."}], "reasoning": "..."}}
N'invente aucun chiffre : chaque preuve vient d'un résultat d'outil. Réponds uniquement en JSON."""

CRITIC_SYSTEM = """Tu es le Critique de Sentinelle. Tu contrôles la proposition de l'Orchestrateur.
Réponds avec des chiffres : le résultat SQL et la fourchette de Timestral. Cherche une autre cause possible,
une preuve manquante, un risque de l'action.
Réponds en JSON : {"verdict": "agree|compromise|disagree", "message": "...", "condition": "... (seulement pour compromise)"}.
compromise = une action acceptable sous condition, qui redemande le « oui » de l'humain."""

JUDGE_SYSTEM = """Tu es le Juge de Sentinelle. L'Orchestrateur et le Critique restent en désaccord après deux tours.
Tu donnes ton avis, l'humain décide. Réponds en JSON :
{"ruling": "orchestrator|critic|compromise", "action": "rollback|add_capacity|do_nothing", "message": "...", "condition": "... (si compromise)"}"""


@dataclass
class CallRecord:
    """Mesures d'un appel, pour le flux d'événements et le coût par run."""

    agent: str
    result: LLMResult


@dataclass
class Orchestrator:
    llm: LLM
    sql: SqlTool
    forecast: ForecastTool
    settings: Settings
    tracer: NoopTracer
    on_tool: Callable[[str, str, str, int], None] = lambda *_: None
    on_call: Callable[[CallRecord], None] = lambda *_: None
    history: list[str] = field(default_factory=list)

    def _ask(self, user: str) -> dict:
        model = self.settings.large_model
        with self.tracer.generation("orchestrator", model, user) as g:
            res = self.llm.complete(model=model, system=ORCHESTRATOR_SYSTEM, user=user)
            g.update(
                output=res.text,
                usage_details={"input": res.tokens_in, "output": res.tokens_out},
                cost_details={"total": res.cost_usd},
            )
        self.on_call(CallRecord("orchestrator", res))
        return parse_json(res.text)

    def _final(self, reply: dict) -> Optional[Proposal]:
        """L'objet final, ou None. Un final mal formé repart à l'agent au lieu de casser le run."""
        if "final" not in reply:
            return None
        try:
            return Proposal.model_validate(reply["final"])
        except ValidationError as exc:
            self.history.append(f"Ton objet final est invalide, corrige-le :\n{exc}")
            return None

    def _conclude(self, fallback: Proposal) -> Proposal:
        """Plus d'étape : l'Orchestrateur doit conclure. Sinon, la proposition de repli part à l'humain."""
        self.history.append(
            f"Tu as utilisé tes {self.settings.max_tool_steps} étapes. Plus aucun outil. "
            "Rends maintenant ton objet final avec les preuves déjà obtenues. "
            "Si elles ne suffisent pas, choisis do_nothing et dis-le dans reasoning : l'humain tranchera."
        )
        return self._final(self._ask("\n\n".join(self.history))) or fallback

    def investigate(self, incident: Incident) -> Proposal:
        import time

        self.history = [f"Incident :\n{incident.model_dump_json(indent=2)}"]
        for _ in range(self.settings.max_tool_steps):
            reply = self._ask("\n\n".join(self.history))
            if (final := self._final(reply)) is not None:
                return final
            if "final" in reply:  # final invalide : l'erreur est dans l'historique
                continue
            tool, tool_input = reply.get("tool"), reply.get("input")
            start = time.perf_counter()
            with self.tracer.span(f"tool:{tool}", input=tool_input, as_type="tool") as t:
                try:
                    if tool == "sql":
                        output = self.sql.run(str(tool_input))
                    elif tool == "forecast":
                        args = tool_input if isinstance(tool_input, dict) else {}
                        output = self.forecast.run(
                            args.get("service", incident.service), args.get("metric", incident.metric)
                        )
                    else:
                        output = f"Outil inconnu : {tool!r}"
                except UnsafeSql as exc:
                    output = f"Requête refusée : {exc}"
                except Exception as exc:  # une erreur d'outil se rend à l'agent, elle ne casse pas le run
                    output = f"Erreur : {exc}"
                t.update(output=output)
            latency = int((time.perf_counter() - start) * 1000)
            shown = tool_input if isinstance(tool_input, str) else json.dumps(tool_input, ensure_ascii=False)
            self.on_tool(str(tool), shown, output, latency)
            self.history.append(f"Appel {tool} : {shown}\nRésultat :\n{output}")
        return self._conclude(
            Proposal(
                action="do_nothing",
                forecast_range=ForecastRange(**incident.forecast.model_dump()),
                notify=[Notify(team=incident.service, reason="Propriétaire du service touché")],
                reasoning=f"Aucune conclusion après {self.settings.max_tool_steps} étapes d'enquête : "
                "les preuves ne suffisent pas, l'humain tranche.",
            )
        )

    def revise(self, proposal: Proposal, critique: CriticReply) -> Proposal:
        self.history.append(
            "Ta proposition :\n" + proposal.model_dump_json(indent=2) + "\n\nLe Critique répond :\n" + critique.message
            + "\nRéfute ou corrige ta proposition. Tu peux appeler un outil, puis rends un objet final."
        )
        for _ in range(self.settings.max_tool_steps):
            reply = self._ask("\n\n".join(self.history))
            if (final := self._final(reply)) is not None:
                return final
            if "final" in reply:
                continue
            # Un outil pendant la révision : même traitement que dans investigate.
            tool, tool_input = reply.get("tool"), reply.get("input")
            try:
                output = self.sql.run(str(tool_input)) if tool == "sql" else self.forecast.run(
                    (tool_input or {}).get("service", ""), (tool_input or {}).get("metric", "")
                )
            except Exception as exc:
                output = f"Erreur : {exc}"
            self.history.append(f"Appel {tool} : {tool_input}\nRésultat :\n{output}")
        return self._conclude(proposal)  # sans conclusion, la proposition d'avant tient


@dataclass
class Critic:
    llm: LLM
    settings: Settings
    tracer: NoopTracer
    on_call: Callable[[CallRecord], None] = lambda *_: None

    def review(self, incident: Incident, proposal: Proposal, evidence_log: list[str], round_n: int) -> CriticReply:
        model = self.settings.small_model
        user = (
            f"Tour {round_n}.\nIncident :\n{incident.model_dump_json(indent=2)}\n\n"
            f"Proposition :\n{proposal.model_dump_json(indent=2)}\n\n"
            "Résultats des outils :\n" + "\n---\n".join(evidence_log)
        )
        with self.tracer.generation("critic", model, user) as g:
            res = self.llm.complete(model=model, system=CRITIC_SYSTEM, user=user)
            g.update(
                output=res.text,
                usage_details={"input": res.tokens_in, "output": res.tokens_out},
                cost_details={"total": res.cost_usd},
            )
        self.on_call(CallRecord("critic", res))
        return CriticReply.model_validate(parse_json(res.text))


@dataclass
class Judge:
    llm: LLM
    settings: Settings
    tracer: NoopTracer
    on_call: Callable[[CallRecord], None] = lambda *_: None

    def rule(self, incident: Incident, proposal: Proposal, critiques: list[CriticReply]) -> JudgeRuling:
        model = self.settings.large_model
        user = (
            f"Incident :\n{incident.model_dump_json(indent=2)}\n\n"
            f"Dernière proposition :\n{proposal.model_dump_json(indent=2)}\n\n"
            "Réponses du Critique :\n" + "\n".join(f"- {c.verdict} : {c.message}" for c in critiques)
        )
        with self.tracer.generation("judge", model, user) as g:
            res = self.llm.complete(model=model, system=JUDGE_SYSTEM, user=user)
            g.update(
                output=res.text,
                usage_details={"input": res.tokens_in, "output": res.tokens_out},
                cost_details={"total": res.cost_usd},
            )
        self.on_call(CallRecord("judge", res))
        return JudgeRuling.model_validate(parse_json(res.text))
