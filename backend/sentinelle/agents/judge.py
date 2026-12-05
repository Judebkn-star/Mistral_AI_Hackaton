"""LLM judge (Mistral Large)."""
from __future__ import annotations

from sentinelle.agents.env import AgentEnv
from sentinelle.agents.llm_agent import METHOD, fill_tools, incident_brief, run_llm_agent
from sentinelle.models import CritiqueVerdict, Decision

SYSTEM = ("Tu es le Juge de Sentinelle. L'Orchestrateur et le Critique ne sont pas d'accord après 2 tours. Tu pèses les deux jeux de preuves "
          "avec des chiffres (tu peux appeler les outils, 3 fois au plus), puis tu rends la Decision finale. " + METHOD +
          "\nRéponds par un JSON de type Decision (sans texte autour), avec evidence et headline en français chiffrés.")


async def decide(env: AgentEnv, decision: Decision, critique: CritiqueVerdict) -> Decision:
    async def prepare(d: dict) -> dict:
        return await fill_tools(env, d, "judge", 7)

    user = (incident_brief(env) + f"\nProposition de l'Orchestrateur : {decision.model_dump_json()}\n"
            f"Critique ({critique.verdict}) : {critique.reason}\n"
            + (f"Contre-proposition : {critique.counter.model_dump_json()}\n" if critique.counter else ""))
    dec = await run_llm_agent(env, "judge", 7, env.settings.mistral_model_large, SYSTEM, user, 3, Decision, prepare=prepare)
    await env.say("judge", 7, "verdict", f"Verdict : {dec.headline}")
    return dec
