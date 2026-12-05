"""LLM orchestrator (Mistral Large)."""
from __future__ import annotations

from sentinelle.agents.env import AgentEnv
from sentinelle.agents.llm_agent import METHOD, incident_brief, run_llm_agent, fill_tools
from sentinelle.models import CritiqueVerdict, Decision

MAX_CALLS = 8
SYSTEM = ("You are the Sentinelle Orchestrator, an on-call agent (SRE). You investigate an incident by calling the tools, "
          "then you propose a decision. " + METHOD +
          "\nWhen you are done, answer with a Decision JSON (no text around it), with evidence filled with the SQL "
          "you actually ran and their findings with numbers. The range and impact fields will be recomputed by the tools.")


async def propose(env: AgentEnv, revise_with: tuple[Decision, CritiqueVerdict] | None = None) -> Decision:
    model = env.settings.mistral_model_large
    await env.advance(1)

    async def prepare(d: dict) -> dict:
        return await fill_tools(env, d, "orchestrator", 5)

    if revise_with is None:
        user = incident_brief(env) + "\nRun the investigation (5 steps) then give your Decision JSON."
        dec = await run_llm_agent(env, "orchestrator", 1, model, SYSTEM, user, MAX_CALLS, Decision, track_steps=True, prepare=prepare)
        env.state["proposal"] = dec
    else:
        prev, v = revise_with
        user = (incident_brief(env) + f"\nYour previous proposal: {prev.model_dump_json()}\nThe Critic answers ({v.verdict}): {v.reason}\n"
                + (f"Its counter-proposal: {v.counter.model_dump_json()}\n" if v.counter else "")
                + "Revise your Decision (you may keep it if the numbers support it, with the evidence). You may call tools again. Answer with a Decision JSON.")
        dec = await run_llm_agent(env, "orchestrator", 5, model, SYSTEM, user, 4, Decision, prepare=prepare)
    await env.say("orchestrator", 5, "proposal", f"I propose: {dec.headline}")
    return dec
