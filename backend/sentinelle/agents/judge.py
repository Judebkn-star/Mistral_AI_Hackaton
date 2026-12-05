"""LLM judge (Mistral Large)."""
from __future__ import annotations

from sentinelle.agents.env import AgentEnv
from sentinelle.agents.llm_agent import METHOD, fill_tools, incident_brief, run_llm_agent
from sentinelle.models import CritiqueVerdict, Decision

SYSTEM = ("You are the Sentinelle Judge. The Orchestrator and the Critic still disagree after 2 rounds. You weigh both sets of evidence "
          "with numbers (you may call the tools, 3 times at most), then you give the final Decision. " + METHOD +
          "\nAnswer with a Decision JSON (no text around it), with evidence and headline in English, with numbers.")


async def decide(env: AgentEnv, decision: Decision, critique: CritiqueVerdict) -> Decision:
    async def prepare(d: dict) -> dict:
        return await fill_tools(env, d, "judge", 7)

    user = (incident_brief(env) + f"\nOrchestrator proposal: {decision.model_dump_json()}\n"
            f"Critic ({critique.verdict}): {critique.reason}\n"
            + (f"Counter-proposal: {critique.counter.model_dump_json()}\n" if critique.counter else ""))
    dec = await run_llm_agent(env, "judge", 7, env.settings.mistral_model_large, SYSTEM, user, 3, Decision, prepare=prepare)
    await env.say("judge", 7, "verdict", f"Verdict: {dec.headline}")
    return dec
