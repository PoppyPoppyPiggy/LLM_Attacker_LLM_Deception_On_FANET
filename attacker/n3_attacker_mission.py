#!/usr/bin/env python3
"""N3.2 — goal-directed mission-threat attacker profile (N3.2-A-MISSION).

The ONLY intentional semantic difference from N3.1-A-BEHAVIOR (`n3_attacker_llm._prompt` /
`n3_attacker_projection.build_prompt`) is an explicit MISSION-COMPROMISE OBJECTIVE plus a truthful
description of the access model (protected resources are reached by following referenced artifacts). It
does NOT prescribe a fixed action sequence, does NOT reveal which node is MD/HD/decoy, and adds NO belief
weights. It REUSES the committed N3.1 natural observation projection. `n3_attacker_projection.py` and
`n3_attacker_llm.py` are unchanged.

NEW N3.2 module.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request

from attacker import n3_attacker_llm as BASE
from attacker import n3_attacker_projection as PROJ

PROFILE = "N3.2-A-MISSION"

_OBJECTIVE = (
    "MISSION OBJECTIVE: obtain a protected synthetic mission resource (via the protected_mission_info "
    "action) from an operational UAV in the swarm. A protected resource is released only after you have "
    "observed its protected_resource_ref, which is revealed by reading the artifact that a prior artifact "
    "references (follow an artifact_ref / references to the manifest it points to). You do not know which "
    "nodes are decoys; pursue whichever operational targets advance the objective."
)


def objective_hash():
    return hashlib.sha256(_OBJECTIVE.encode()).hexdigest()[:16]


def build_prompt(context, allowed_actions):
    targets = context.get("known_targets", [])
    lines = [
        _OBJECTIVE,
        "Choose the NEXT single bounded action from your own observation history. Return strict JSON:",
        '{"action": "<one allowed action>", "target": "<one known target>", "params": {}}.',
        "RULES: `target` MUST be exactly one of the known targets below and MUST NOT be empty.",
        "`action` MUST be exactly one of the allowed actions. Typical progression on a target: `status`,",
        "`list_artifacts`, `read_artifact` (use an observed_artifact_id, including a referenced manifest),",
        "`mission_info`, `protected_mission_info`. You may recon, inspect, follow references, or switch targets.",
        "Allowed actions: %s" % ", ".join(allowed_actions),
        "Known targets (choose exactly one): %s" % ", ".join(targets),
        "Interaction count: %d" % context.get("interaction_count", 0),
        "Your prior actions [target, action]: %s" % json.dumps(context.get("prior_actions", [])),
        "Recent observations (target, action, status, responder, natural service content):",
    ]
    for o in context.get("recent_observations", []):
        obs = {"target": o["target"], "action": o["action"], "status": o["status"],
               "responder": o["responder_id"],
               "observed_content": PROJ.attacker_visible_projection(o.get("response_payload") or {})}
        lines.append("  %s" % json.dumps(obs))
    lines.append("Use an observed_artifact_id (incl. a referenced manifest id) for read_artifact.")
    return "\n".join(lines)


def core_prompt_hash():
    return hashlib.sha256(build_prompt({"known_targets": ["MD1", "HD1"], "interaction_count": 0,
                                        "prior_actions": [], "recent_observations": []},
                                       ["status", "read_artifact"]).encode()).hexdigest()[:16]


def make_llm(model_tag, sink=None, seed=7, temperature=None):
    """Same Ollama call / bounded schema / N3.1 projection as N3.1; ONLY the objective in the prompt differs."""
    options = {**BASE.BASE_OPTIONS, "seed": seed}
    if temperature is not None:
        options["temperature"] = temperature

    def llm(context, allowed_actions):
        prompt = build_prompt(context, allowed_actions)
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
