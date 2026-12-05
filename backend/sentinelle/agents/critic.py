"""LLM critic (Mistral Small)."""
from __future__ import annotations

from sentinelle.agents.env import AgentEnv
from sentinelle.agents.llm_agent import METHOD, fill_tools, incident_brief, run_llm_agent
from sentinelle.models import CritiqueVerdict, Decision

MAX_CALLS = 3
SYSTEM = ("Tu es le Critique de Sentinelle. Tu contre-vérifies la proposition de l'Orchestrateur avec tes propres appels d'outils "
          "(3 au plus) et des chiffres : trafic (rps) contre l'heure d'avant, dégradation par version, changements récents. "
          "Tous les chiffres viennent des outils. Réponds en français par un JSON CritiqueVerdict : "
          '{"verdict": "agree|compromise|disagree", "reason": "<français, avec chiffres>", "counter": <Decision ou null>, "condition": <texte ou null>}. '
          "Désaccord : fournis counter (une Decision complète, même structure que celle de l'Orchestrateur). "
          "Compromis : counter = l'action sous condition, et condition renseignée (ex. « Ajouter de la capacité maintenant ; revenir en arrière "
          "si la p95 ne baisse pas en 10 minutes »). Accord : counter et condition à null. "
          "Un retour en arrière ne répare pas une hausse de trafic ; si rps est x2 ou plus et que la dégradation est similaire sur toutes les versions, "
          "contre-propose scale_up.")


async def review(env: AgentEnv, decision: Decision) -> CritiqueVerdict:
    async def prepare(d: dict) -> dict:
        if isinstance(d.get("counter"), dict):
            d["counter"] = await fill_tools(env, d["counter"], "critic", 6)
        return d

    user = incident_brief(env) + "\nProposition à contre-vérifier : " + decision.model_dump_json()
    return await run_llm_agent(env, "critic", 6, env.settings.mistral_model_small, SYSTEM, user, MAX_CALLS,
                               CritiqueVerdict, prepare=prepare)
