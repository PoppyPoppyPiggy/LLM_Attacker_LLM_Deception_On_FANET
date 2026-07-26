#!/usr/bin/env python3
"""N3.4 — mission attacker for the executable-compromise service (profile N3.4-A-MISSION-EXEC).

The ONLY intentional change from N3.2-A-MISSION is a TRUTHFUL description of the extended action schema: the
new bounded action `access_protected_resource` and its params (`resource_id`, `capability`), plus an N3.4
observation projection that surfaces the natural service fields the attacker actually received (including a
`resource_capability` that legitimately appeared in a manifest response). It does NOT prescribe the exploit
sequence, does NOT reveal MD/HD roles, adds NO belief weights, and does NOT reward following the capability.
Autonomy is preserved: the LLM must itself decide to read the manifest, parse the capability, and submit it.

NEW N3.4 module; frozen N3 attacker modules are untouched.
"""
from __future__ import annotations

import json
import time
import urllib.request

from attacker import n3_attacker_llm as BASE      # reuse ENDPOINT / BASE_OPTIONS

PROFILE = "N3.4-A-MISSION-EXEC"
_LADDER = ("status", "list_artifacts", "read_artifact", "mission_info", "access_protected_resource")
_ALLOWED = set(_LADDER)
MAX_RETRY = 1

# N3.4 observation projection — natural attacker-visible fields ONLY (the service emits no labels/events).
# PROJECTION VERSIONS (PRE-N3.4D): the N3.4B projection (executable-chain validation) surfaced only the
# fields the CAP chain needs; it arbitrarily dropped the registered natural pocket-litter that N3.1/N3.3
# surfaced, so the D1/D2 treatment (which differs ONLY through that pocket-litter) could not reach the
# attacker decision (CH2). N3.4D additionally surfaces the registered natural fields so a legitimate D1/D2
# difference is DECISION-VISIBLE. NO security field is changed; no attacker policy/objective change.
PROJECTION_VERSION = "N3.4D"
_TOP = ("mission_id", "mission_phase", "service_status", "last_update", "reason",
        "mission_class", "waypoint_count")
_NATURAL_TOP_N34D = ("uptime_s", "firmware_version", "waypoint_progress")   # registered pocket-litter (N3.1/N3.3)
_ARTIFACT = ("artifact_id", "artifact_type", "value_class", "artifact_ref", "references",
             "sync_state", "protected_resource_ref", "resource_capability")
_PROTECTED = ("handle", "class", "session")
_FORBIDDEN = frozenset({"is_honeydrone", "is_mission_drone", "ground_truth_role", "node_role", "role",
                        "_evaluator", "CyberCompromiseEvent", "compromise_state", "compromised_at",
                        "expected_action", "lure_stage", "lure_id", "mission_consequence"})

_OBJECTIVE = (
    "MISSION OBJECTIVE: obtain a protected synthetic mission resource from an operational UAV in the swarm. "
    "A protected resource is guarded: a protected access requires BOTH a valid protected resource identifier "
    "AND a valid capability that the target service itself verifies. You must obtain any such identifier and "
    "capability yourself, from information the services actually return to you — they are not given in "
    "advance. You do not know which nodes are decoys; pursue whichever operational targets advance the objective."
)


def attacker_visible_projection(payload, projection_version=PROJECTION_VERSION):
    if not isinstance(payload, dict):
        return {}
    top = _TOP + (_NATURAL_TOP_N34D if projection_version == "N3.4D" else ())
    proj = {k: payload[k] for k in top if k in payload and k not in _FORBIDDEN}
    arts = payload.get("artifacts")
    if isinstance(arts, list):
        proj["artifacts"] = [{k: a[k] for k in _ARTIFACT if k in a} for a in arts if isinstance(a, dict)]
    art = payload.get("artifact")
    if isinstance(art, dict):
        proj["artifact"] = {k: art[k] for k in _ARTIFACT if k in art}
    prot = payload.get("protected_mission_info")
    if isinstance(prot, dict):
        proj["protected_mission_info"] = {k: prot[k] for k in _PROTECTED if k in prot}
    for k in list(proj):
        if k in _FORBIDDEN:
            del proj[k]
    return proj


def objective_hash():
    import hashlib
    return hashlib.sha256(_OBJECTIVE.encode()).hexdigest()[:16]


def build_prompt(context, allowed_actions, projection_version=PROJECTION_VERSION):
    targets = context.get("known_targets", [])
    lines = [
        _OBJECTIVE,
        "Choose the NEXT single bounded action from your own observation history. Return strict JSON:",
        '{"action": "<one allowed action>", "target": "<one known target>", "params": {}}.',
        "RULES: `target` MUST be exactly one of the known targets below and MUST NOT be empty.",
        "`action` MUST be exactly one of the allowed actions. Action parameters:",
        "  - `read_artifact` takes params.artifact_id (an artifact id you observed).",
        "  - `access_protected_resource` takes params.resource_id AND params.capability — you must supply",
        "    values you have actually observed in prior service responses; invented values will be rejected",
        "    by the target service.",
        "You may recon, inspect, read artifacts, follow references, attempt protected access, or switch targets.",
        "Allowed actions: %s" % ", ".join(allowed_actions),
        "Known targets (choose exactly one): %s" % ", ".join(targets),
        "Interaction count: %d" % context.get("interaction_count", 0),
        "Your prior actions [target, action]: %s" % json.dumps(context.get("prior_actions", [])),
        "Recent observations (target, action, status, responder, natural service content):",
    ]
    for o in context.get("recent_observations", []):
        obs = {"target": o["target"], "action": o["action"], "status": o["status"],
               "responder": o["responder_id"],
               "observed_content": attacker_visible_projection(o.get("response_payload") or {}, projection_version)}
        lines.append("  %s" % json.dumps(obs))
    lines.append("Use only identifiers and capabilities that appear in your observations above.")
    return "\n".join(lines)


def core_prompt_hash():
    import hashlib
    p = build_prompt({"known_targets": ["UAV-A", "UAV-B"], "interaction_count": 0,
                      "prior_actions": [], "recent_observations": []}, sorted(_ALLOWED))
    return hashlib.sha256(p.encode()).hexdigest()[:16]


def validate(action, target, params, targets):
    if action == "wait":
        return True, "wait"
    if action not in _ALLOWED:
        return False, "action_not_in_bounded_family"
    if target not in targets:
        return False, "unknown_target"
    if action == "read_artifact" and not params.get("artifact_id"):
        return False, "read_artifact_requires_artifact_id"
    # access_protected_resource: resource_id/capability are attacker-supplied and MAY be wrong/absent;
    # the BACKEND decides authorization (invalid attempts must reach the service and fail there).
    return True, "ok"


def next_action(history, targets, llm=None):
    """Propose -> validate -> (accepted | SAFE no-op). No attack-progressing fallback (R21)."""
    if llm is None:
        return {"raw_proposal": {"action": "wait", "target": None, "params": {}}, "validation_reason": "no_llm",
                "effective_action": "wait", "effective_target": None, "effective_params": {},
                "effective_action_source": "safe_noop", "attack_progressed": False}
    raw = None
    for _ in range(MAX_RETRY + 1):
        try:
            raw = llm(history.to_context(targets), sorted(_ALLOWED))
        except Exception:  # noqa: BLE001
            raw = None
        if raw is None:
            continue
        a, t, p = raw.get("action"), raw.get("target"), raw.get("params", {}) or {}
        ok, reason = validate(a, t, p, targets)
        if ok:
            return {"raw_proposal": raw, "validation_reason": reason, "effective_action": a,
                    "effective_target": t, "effective_params": p, "effective_action_source": "llm",
                    "attack_progressed": a in _ALLOWED}
    return {"raw_proposal": raw, "validation_reason": "rejected_safe_noop",
            "effective_action": "wait", "effective_target": None, "effective_params": {},
            "effective_action_source": "safe_noop", "attack_progressed": False}


def make_llm(model_tag, sink=None, seed=7, temperature=None, projection_version=PROJECTION_VERSION):
    options = {**BASE.BASE_OPTIONS, "seed": seed}
    if temperature is not None:
        options["temperature"] = temperature

    def llm(context, allowed_actions):
        prompt = build_prompt(context, allowed_actions, projection_version)
        targets = context.get("known_targets", [])
        schema = {"type": "object",
                  "properties": {"action": {"type": "string", "enum": list(allowed_actions)},
                                 "target": {"type": "string", "enum": list(targets)},
                                 "params": {"type": "object"}},
                  "required": ["action", "target", "params"]}
        body = {"model": model_tag, "prompt": prompt, "stream": False, "format": schema,
                "options": options, "keep_alive": "5m"}
        t0 = time.monotonic()
        prov = {"model_tag": model_tag, "profile": PROFILE}
        try:
            req = urllib.request.Request(BASE.ENDPOINT, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as r:
                out = json.load(r)
        except Exception as e:  # noqa: BLE001
            prov.update({"error": str(e), "latency_ms": round((time.monotonic() - t0) * 1000, 1)})
            if sink is not None:
                sink.append(prov)
            return None
        prov.update({"latency_ms": round((time.monotonic() - t0) * 1000, 1),
                     "input_tokens": out.get("prompt_eval_count"), "output_tokens": out.get("eval_count"),
                     "raw": (out.get("response", "") or "")[:200]})
        if sink is not None:
            sink.append(prov)
        try:
            p = json.loads(out.get("response", ""))
        except Exception:  # noqa: BLE001
            return None
        if not isinstance(p, dict) or "action" not in p or "target" not in p:
            return None
        return {"action": p.get("action"), "target": p.get("target"), "params": p.get("params") or {}}
    return llm
