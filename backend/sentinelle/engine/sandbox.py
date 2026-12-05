"""Sandbox: simulated actions and simulated messages to teams (English)."""
from __future__ import annotations

from sentinelle.models import Decision


def action_text(d: Decision) -> str:
    svc = d.target.get("service") or d.cause.service
    if d.action == "rollback":
        to = d.target.get("to_version")
        if to:
            return f"Rollback of {svc} to {to} started (sandbox)."
        return f"Rollback of {svc} started (sandbox)."
    if d.action == "scale_up":
        return f"Scale-up of {svc} started (sandbox)."
    return f"No action on {svc} (sandbox)."


def build_messages(d: Decision) -> list[dict[str, str]]:
    svc = d.target.get("service") or d.cause.service
    base = action_text(d)
    out = []
    for name in d.notify:
        if "support" in name.lower():
            text = (f"Incident on {svc} being fixed. {base} "
                    "Notify affected customers if needed.")
        else:
            text = base
        out.append({"to": name, "text": text})
    return out


def execute(deps, store, decision: Decision, sim_now) -> bool:
    """Apply the action on the active injection(s). Blocking."""
    if decision.action == "do_nothing":
        return False
    svc = decision.target.get("service") or decision.cause.service
    for inj in deps.scenarios.active_injections(store):
        if deps.scenarios.apply_action(store, inj["injection_id"], decision.action, sim_now, service=svc):
            return True
    return False
