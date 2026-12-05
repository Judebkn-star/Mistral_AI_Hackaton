"""Sandbox: simulated actions and simulated messages to teams (French)."""
from __future__ import annotations

from sentinelle.models import Decision


def action_text(d: Decision) -> str:
    svc = d.target.get("service") or d.cause.service
    if d.action == "rollback":
        to = d.target.get("to_version")
        if to:
            return f"Retour arrière de {svc} vers {to} lancé (bac à sable)."
        return f"Retour arrière de {svc} lancé (bac à sable)."
    if d.action == "scale_up":
        return f"Montée en charge de {svc} lancée (bac à sable)."
    return f"Aucune action sur {svc} (bac à sable)."


def build_messages(d: Decision) -> list[dict[str, str]]:
    svc = d.target.get("service") or d.cause.service
    base = action_text(d)
    out = []
    for name in d.notify:
        if "support" in name.lower():
            text = (f"Incident sur {svc} en cours de correction. {base} "
                    "Prévenez les clients concernés si besoin.")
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
