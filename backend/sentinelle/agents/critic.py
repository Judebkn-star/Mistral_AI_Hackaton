"""LLM critic (Mistral Small)."""
from __future__ import annotations

from sentinelle.agents.env import AgentEnv
from sentinelle.agents.llm_agent import METHOD, fill_tools, incident_brief, run_llm_agent
from sentinelle.models import CritiqueVerdict, Decision

MAX_CALLS = 3
SYSTEM = ("You are the Sentinelle Critic. You cross-check the Orchestrator's proposal with your own tool calls "
          "(3 at most) and numbers: traffic (rps) versus the previous hour, degradation by version, recent changes. "
          "Every number comes from the tools. Answer in English with a CritiqueVerdict JSON: "
          '{"verdict": "agree|compromise|disagree", "reason": "<English, with numbers>", "counter": <Decision or null>, "condition": <text or null>}. '
          "Disagreement: provide counter (a full Decision, same structure as the Orchestrator's). "
          "Compromise: counter = the action under a condition, with condition filled in (e.g. \"Add capacity now; roll back "
          "if p95 does not drop within 10 minutes\"). Agreement: counter and condition set to null. "
          "A rollback does not fix a traffic increase; if rps is x2 or more and the degradation is similar on every version, "
          "counter-propose scale_up.")


async def review(env: AgentEnv, decision: Decision) -> CritiqueVerdict:
    async def prepare(d: dict) -> dict:
        if isinstance(d.get("counter"), dict):
            d["counter"] = await fill_tools(env, d["counter"], "critic", 6)
        return d

    user = incident_brief(env) + "\nProposal to cross-check: " + decision.model_dump_json()
    return await run_llm_agent(env, "critic", 6, env.settings.mistral_model_small, SYSTEM, user, MAX_CALLS,
                               CritiqueVerdict, prepare=prepare)
