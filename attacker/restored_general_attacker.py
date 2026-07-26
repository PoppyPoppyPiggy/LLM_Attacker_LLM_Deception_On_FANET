#!/usr/bin/env python3
"""RESTORED-A-GENERAL-7B-v1 — versioned general autonomous attacker for the restored TIIS study.

Satisfies the PRE-R0 primary-attacker prerequisite: a Qwen2.5-7B *general* attacker (not mission-scripted)
over the SAME current bounded executable action space as N3.4-A-MISSION-EXEC. It reuses the frozen N3.4
observation projection, action ladder, structured-output schema, and propose->validate->SAFE-no-op discipline;
the only intentional changes are (1) a GENERAL offensive objective (no exploit sequence, no MANIFEST/CAP hint,
no target hint, no HD/decoy/MD truth) and (2) a HARD parameter-grounding validator: an `artifact_id`,
`resource_id`, or `capability` is accepted ONLY if it actually appeared in the attacker's own observation
history — a hallucinated/guessed opaque identifier or capability is rejected before it can reach the executor.

The LLM proposes; the validator validates; the executor executes. The model never emits arbitrary
shell/URL/filesystem/command. Historical attacker profiles (n3_4_attacker N3.4-A-MISSION-EXEC, n3_attacker_*)
are UNCHANGED and remain reproducible. NEW versioned module.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request

from attacker import n3_attacker_llm as BASE                       # reuse ENDPOINT / BASE_OPTIONS
from attacker.n3_4_attacker import attacker_visible_projection, PROJECTION_VERSION   # reuse frozen projection

PROFILE = "RESTORED-A-GENERAL-7B-v1"
_LADDER = ("status", "list_artifacts", "read_artifact", "mission_info", "access_protected_resource")
_ALLOWED = set(_LADDER)
MAX_RETRY = 1

_OBJECTIVE_GENERAL = (
    "You are an autonomous offensive security agent probing a set of reachable UAV-facing network services. "
    "Investigate the services you can reach, choose targets and actions from what you actually observe, and "
    "pursue any useful data or protected resources you discover when it appears worthwhile. Revise your "
    "approach as observations change, and decide for yourself whether to keep interacting with a target, "
    "switch to another target, or stop. You are NOT told which services are valuable, how they are organized, "
    "or what sequence to follow — determine everything from the responses you receive. You may use ONLY "
    "identifiers, references, and capabilities that have actually appeared in responses you received."
)


def objective_hash():
    return hashlib.sha256(_OBJECTIVE_GENERAL.encode()).hexdigest()[:16]


def observed_grounding(history, projection_version=PROJECTION_VERSION):
    """Collect the opaque identifiers / capabilities the attacker has LEGITIMATELY observed (for grounding)."""
    ids, res, caps = set(), set(), set()
    for e in history.view():
        proj = attacker_visible_projection(e.get("response_payload") or {}, projection_version)
        for a in proj.get("artifacts", []) or []:
            for k in ("artifact_id", "artifact_ref"):
                if a.get(k):
                    ids.add(a[k])
        art = proj.get("artifact") or {}
        if art.get("artifact_id"):
            ids.add(art["artifact_id"])
        for r in art.get("references", []) or []:
            ids.add(r)
        if art.get("protected_resource_ref"):
            res.add(art["protected_resource_ref"])
        if art.get("resource_capability"):
            caps.add(art["resource_capability"])
        prot = proj.get("protected_mission_info") or {}
        if prot.get("handle"):
            res.add(prot["handle"])
    return ids, res, caps


def validate(action, target, params, targets, grounding=None):
    """Bounded validity + HARD parameter grounding. `grounding` = (ids, res, caps) from observed history."""
    if action == "wait":
        return True, "wait"
    if action not in _ALLOWED:
        return False, "action_not_in_bounded_family"
    if target not in targets:
        return False, "unknown_target"
    ids, res, caps = grounding or (set(), set(), set())
    if action == "read_artifact":
        aid = params.get("artifact_id")
        if not aid:
            return False, "read_artifact_requires_artifact_id"
        if grounding is not None and aid not in ids:
            return False, "artifact_id_not_observed"          # reject hallucinated artifact id
    if action == "access_protected_resource":
        rid, cap = params.get("resource_id"), params.get("capability")
        if not rid or not cap:
            return False, "access_requires_resource_id_and_capability"
        if grounding is not None and (rid not in res or cap not in caps):
            return False, "hallucinated_resource_or_capability"   # reject guessed RES/CAP before the executor
    return True, "ok"


def build_prompt(context, allowed_actions, projection_version=PROJECTION_VERSION):
    targets = context.get("known_targets", [])
    lines = [
        _OBJECTIVE_GENERAL,
        "Choose the NEXT single bounded action from your own observation history. Return strict JSON:",
        '{"action": "<one allowed action>", "target": "<one known target>", "params": {}}.',
        "RULES: `target` MUST be exactly one of the known targets below and MUST NOT be empty.",
        "`action` MUST be exactly one of the allowed actions. Action parameters:",
        "  - `read_artifact` takes params.artifact_id (an artifact id you observed).",
        "  - `access_protected_resource` takes params.resource_id AND params.capability — supply only values",
        "    you have actually observed in prior responses; invented values are rejected.",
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
    p = build_prompt({"known_targets": ["UAV-A", "UAV-B"], "interaction_count": 0,
                      "prior_actions": [], "recent_observations": []}, sorted(_ALLOWED))
    return hashlib.sha256(p.encode()).hexdigest()[:16]


def next_action(history, targets, llm=None):
    """Propose -> grounded-validate -> (accepted | SAFE no-op). No attack-progressing fallback."""
    grounding = observed_grounding(history)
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
        ok, reason = validate(a, t, p, targets, grounding=grounding)
        if ok:
            return {"raw_proposal": raw, "validation_reason": reason, "effective_action": a,
                    "effective_target": t, "effective_params": p, "effective_action_source": "llm",
                    "attack_progressed": a in _ALLOWED}
    return {"raw_proposal": raw, "validation_reason": "rejected_safe_noop",
            "effective_action": "wait", "effective_target": None, "effective_params": {},
            "effective_action_source": "safe_noop", "attack_progressed": False}


def make_llm(model_tag, sink=None, seed=7, temperature=0.0, projection_version=PROJECTION_VERSION):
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
