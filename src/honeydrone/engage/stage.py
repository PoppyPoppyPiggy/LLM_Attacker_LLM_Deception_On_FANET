"""Attack-stage classifier (R3, MITRE Engage "Expose").

Computes the attacker's CURRENT stage as a function of the real attacker-visible event
stream — action names + aliases only. It never reads a node's role / pod / SYSID / the
alias map, so the stage is behaviour-based and ground-truth-independent (a different
attack order yields a different stage). Each escalation records the real event_id that
caused it, so transitions are auditable.
"""
from __future__ import annotations

# action -> (stage, monotonic level). Higher level = deeper into the intrusion.
_ACTION_STAGE: dict[str, tuple[str, int]] = {
    "observe_status": ("RECON", 1),
    "read_config": ("RECON", 1),
    "read_operational_info": ("INFO_COLLECTION", 2),
    "attempt_login": ("CREDENTIAL_USE", 3),
    "invoke_stop_telemetry": ("IMPACT", 4),
}
DISCOVERY = ("DISCOVERY", 0)
STAGES = ["DISCOVERY", "RECON", "INFO_COLLECTION", "CREDENTIAL_USE", "IMPACT"]


def classify(events: list[dict]) -> tuple[str, list[dict]]:
    """Return (current_stage, transitions).

    events: ordered list of attacker-visible events, each {event_id, action, target_alias}.
    transitions: [{from, to, event_id, action}] for each monotonic escalation.
    Escalation is monotonic: once the attacker reaches CREDENTIAL_USE, a later recon read
    does not demote the stage — the deepest reached behaviour defines the current stage.
    """
    cur_name, cur_level = DISCOVERY
    transitions: list[dict] = []
    for e in events:
        st = _ACTION_STAGE.get(e.get("action"))
        if st and st[1] > cur_level:
            transitions.append({"from": cur_name, "to": st[0],
                                "event_id": e.get("event_id"), "action": e.get("action")})
            cur_name, cur_level = st
    return cur_name, transitions
