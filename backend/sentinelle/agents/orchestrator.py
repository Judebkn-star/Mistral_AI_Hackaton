"""LLM orchestrator (Mistral Large)."""
from __future__ import annotations

from sentinelle.agents.env import AgentEnv
from sentinelle.agents.llm_agent import METHOD, incident_brief, run_llm_agent, fill_tools
from sentinelle.models import CritiqueVerdict, Decision

MAX_CALLS = 8
SYSTEM = ("Tu es l'Orchestrateur de Sentinelle, un agent d'astreinte (SRE). Tu enquêtes sur un incident en appelant les outils, "
          "puis tu proposes une décision. " + METHOD +
          "\nQuand tu as fini, réponds par un JSON de type Decision (sans texte autour) avec le champ evidence rempli par les SQL "
          "réellement exécutés et leurs constats chiffrés. Les champs range et impact seront recalculés par les outils.")


async def propose(env: AgentEnv, revise_with: tuple[Decision, CritiqueVerdict] | None = None) -> Decision:
    model = env.settings.mistral_model_large
    await env.advance(1)

    async def prepare(d: dict) -> dict:
        return await fill_tools(env, d, "orchestrator", 5)

    if revise_with is None:
        user = incident_brief(env) + "\nMène l'enquête (5 étapes) puis donne ta Decision JSON."
        dec = await run_llm_agent(env, "orchestrator", 1, model, SYSTEM, user, MAX_CALLS, Decision, track_steps=True, prepare=prepare)
        env.state["proposal"] = dec
    else:
        prev, v = revise_with
        user = (incident_brief(env) + f"\nTa proposition précédente : {prev.model_dump_json()}\nLe Critique répond ({v.verdict}) : {v.reason}\n"
                + (f"Sa contre-proposition : {v.counter.model_dump_json()}\n" if v.counter else "")
                + "Révise ta Decision (tu peux la maintenir si les chiffres la soutiennent, avec les preuves). Tu peux rappeler des outils. Réponds en JSON Decision.")
        dec = await run_llm_agent(env, "orchestrator", 5, model, SYSTEM, user, 4, Decision, prepare=prepare)
    await env.say("orchestrator", 5, "proposal", f"Je propose : {dec.headline}")
    return dec
