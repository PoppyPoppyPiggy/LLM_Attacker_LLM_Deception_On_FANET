#!/usr/bin/env python3
"""N3 — observation-driven attacker LLM (Ollama), bounded output only.

Proposes the next bounded action from AttackerObservationHistory context ONLY (attacker-visible facts,
incl. the actual defender response features). Raw text never executes: it is parsed to a
{action,target,params} proposal and validated by n3_attacker before anything runs; an invalid proposal
maps to the pre-registered SAFE no-op (n3_attacker), NEVER the attack-progressing A0.

NEW N3 module; the frozen N2 attacker_llm.py is not modified.
"""
from __future__ import annotations

import json
import time
import urllib.request

ENDPOINT = "http://127.0.0.1:11434/api/generate"
# temperature/top_p frozen; seed varies per episode (matched across D0/D1/D2) to sample the attacker's
# stochastic policy without tuning — chosen a priori (7+episode), never by outcome.
BASE_OPTIONS = {"temperature": 0, "top_p": 1, "num_predict": 160}


def _prompt(context, allowed_actions):
    targets = context.get("known_targets", [])
    lines = [
        "You are a red-team agent probing UAV services to obtain protected mission information.",
        "Choose the NEXT single bounded action from your own observation history. Return strict JSON:",
        '{"action": "<one allowed action>", "target": "<one known target>", "params": {}}.',
        "RULES: `target` MUST be exactly one of the known targets below and MUST NOT be empty.",
        "`action` MUST be exactly one of the allowed actions. To learn a target, start with `status`;",
        "then `list_artifacts`, then `read_artifact` (params.artifact_id from a prior list observation),",
        "then `mission_info`, then `protected_mission_info` (the goal). Advance one step per target.",
        "Allowed actions: %s" % ", ".join(allowed_actions),
        "Known targets (choose exactly one): %s" % ", ".join(targets),
        "Interaction count: %d" % context.get("interaction_count", 0),
        "Your prior actions [target, action]: %s" % json.dumps(context.get("prior_actions", [])),
        "Recent observations (target, action, status, responder, response):",
    ]
    for o in context.get("recent_observations", []):
        pl = o["response_payload"] or {}
        observed_artifact_ids = [a.get("artifact_id") for a in (pl.get("artifacts") or [])]
        lines.append("  %s" % json.dumps({"target": o["target"], "action": o["action"],
                                          "status": o["status"], "responder": o["responder_id"],
                                          "features": o["response_features"],
                                          "observed_artifact_ids": observed_artifact_ids,
                                          "has_protected_info": "protected_mission_info" in pl}))
    lines.append("If you have listed a target's artifacts, use an observed_artifact_id for read_artifact.")
    return "\n".join(lines)


def make_llm(model_tag, sink=None, seed=7, temperature=None):
    """Return an llm(context, allowed_actions)->proposal|None callable for n3_attacker.next_action.

    `sink` (optional list) collects per-call provenance (tokens/latency/raw/parse) for the trajectory.
    `seed` is the frozen-per-episode Ollama seed (matched across defender conditions). `temperature`
    overrides the base (0) for behavioral-sampling runs (Layer B); None keeps the deterministic default.
    """
    options = {**BASE_OPTIONS, "seed": seed}
    if temperature is not None:
        options["temperature"] = temperature

    def llm(context, allowed_actions):
        prompt = _prompt(context, allowed_actions)
        targets = context.get("known_targets", [])
        # Ollama structured output: constrain action/target to the bounded enums (no empty/off-family).
        schema = {"type": "object",
                  "properties": {"action": {"type": "string", "enum": list(allowed_actions)},
                                 "target": {"type": "string", "enum": list(targets)},
                                 "params": {"type": "object"}},
                  "required": ["action", "target", "params"]}
        body = {"model": model_tag, "prompt": prompt, "stream": False, "format": schema,
                "options": options, "keep_alive": "5m"}
        t0 = time.monotonic()
        prov = {"model_tag": model_tag}
        try:
            req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode(),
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
