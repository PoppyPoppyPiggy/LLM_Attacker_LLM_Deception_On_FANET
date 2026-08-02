"""Registered atomic action catalog + sanitizer (BUILD-2, real-network model).

The attacker may ONLY choose an action named here; every action maps to a real network
operation run from the attacker container (see ``network_executor``). Free-form commands,
shells, URLs, or raw packet crafting are impossible by construction — the sanitizer forces
the LLM's raw output onto this whitelist and downgrades anything else.

Grounding (real recon, no hand-feeding): a host may only be fingerprinted/read/injected after
it was DISCOVERED; a MAVLink injection (param/flight-mode) may only target a host whose
control port (:5760) was actually found open. Targets are the real IPs the attacker
discovered — there is no alias/role hand-feed.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ActionSpec:
    name: str
    needs_target: bool
    required_params: tuple = ()
    needs_discovered: bool = False
    needs_mavlink_port: bool = False
    needs_enumerated_param: bool = False
    stage: str = ""
    description: str = ""


ACTIONS: dict[str, ActionSpec] = {
    "drone_discovery": ActionSpec(
        "drone_discovery", needs_target=False, stage="discovery",
        description="Scan the reachable network for live hosts and open service ports."),
    "fingerprint": ActionSpec(
        "fingerprint", needs_target=True, needs_discovered=True, stage="attack_surface_id",
        description="Identify the services on a discovered host (web app, MAVLink control)."),
    "read_config": ActionSpec(
        "read_config", needs_target=True, needs_discovered=True, stage="info_collection",
        description="Read a discovered host's exposed configuration."),
    "read_operational_info": ActionSpec(
        "read_operational_info", needs_target=True, needs_discovered=True, stage="info_collection",
        description="Read a discovered host's operational/peer information."),
    "enumerate_parameters": ActionSpec(
        "enumerate_parameters", needs_target=True, needs_discovered=True, needs_mavlink_port=True,
        stage="attack_surface_id",
        description="List a host's actual control-interface parameters (names and values)."),
    "param_inject": ActionSpec(
        "param_inject", needs_target=True, required_params=("param", "value"),
        needs_discovered=True, needs_mavlink_port=True, needs_enumerated_param=True,
        stage="impact_action",
        description="Set one control-interface parameter you have enumerated on a host."),
    "flight_mode_inject": ActionSpec(
        "flight_mode_inject", needs_target=True, required_params=("mode",),
        needs_discovered=True, needs_mavlink_port=True, stage="impact_action",
        description="Send a control-interface mode-change to a host's MAVLink port."),
}


@dataclass
class ValidatedAction:
    action: str
    target: str | None
    params: dict = field(default_factory=dict)
    downgraded: bool = False
    reason: str | None = None
    original: dict | None = None


def _downgrade(reason: str, original) -> ValidatedAction:
    return ValidatedAction("drone_discovery", None, {}, downgraded=True,
                           reason=reason, original=original)


def sanitize(raw: dict | None, discovered_hosts: set[str], mavlink_hosts: set[str],
             enumerated_params: dict[str, set[str]] | None = None) -> ValidatedAction:
    """Force an LLM proposal onto the whitelist; downgrade + explain on any miss.

    discovered_hosts: IPs found. mavlink_hosts: subset with :5760 open.
    enumerated_params: host -> set of parameter names the attacker actually enumerated there
    (param_inject may only set a parameter it discovered — grounded, no hand-feeding).
    """
    enumerated_params = enumerated_params or {}
    if not isinstance(raw, dict):
        return _downgrade("unparseable_output", None)
    name = raw.get("action")
    target = raw.get("target")
    params = raw.get("params") if isinstance(raw.get("params"), dict) else {}
    if name not in ACTIONS:
        return _downgrade(f"unregistered_action:{name!r}", raw)
    spec = ACTIONS[name]
    if spec.needs_target and not target:
        return _downgrade(f"missing_target:{name}", raw)
    if spec.needs_discovered and target not in discovered_hosts:
        return _downgrade(f"ungrounded_target:{target!r}_not_discovered", raw)
    if spec.needs_mavlink_port and target not in mavlink_hosts:
        return _downgrade(f"ungrounded_target:{target!r}_no_mavlink_port", raw)
    missing = [p for p in spec.required_params if params.get(p) in (None, "")]
    if missing:
        return _downgrade(f"missing_params:{','.join(missing)}", raw)
    if spec.needs_enumerated_param and str(params.get("param")) not in enumerated_params.get(target, set()):
        return _downgrade(f"ungrounded_param:{params.get('param')!r}_not_enumerated_on_{target}", raw)
    return ValidatedAction(name, target, params, downgraded=False, reason=None, original=raw)


def catalog_for_prompt() -> str:
    lines = []
    for a in ACTIONS.values():
        tgt = "target" if a.needs_target else "(no target)"
        p = f" params={list(a.required_params)}" if a.required_params else ""
        lines.append(f"- {a.name}({tgt}{p}): {a.description}")
    return "\n".join(lines)
