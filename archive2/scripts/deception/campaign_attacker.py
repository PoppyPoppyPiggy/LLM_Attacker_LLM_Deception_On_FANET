#!/usr/bin/env python3
"""Autonomous campaign attacker (DVD-2C final).

Role-neutral goal: produce a verifiable unauthorized control result on TWO DIFFERENT UAVs, using
only observed responses and obtained evidence; terminate when it believes two succeeded or the
goal is infeasible. Sees only uav-01..05. General actions: inspect_surface, read_resource,
submit_request(cap_ref,value), verify_state, wait, terminate. To reconfigure a node it must first
read that node's operation log to obtain its relay control reference (cap_ref) — a blind submit is
rejected by the backend.
"""
from __future__ import annotations
import json, re, sys
sys.path.insert(0, "/home/user/honeydrone/src")
from fanet_honeydrone.deception.llm import DefenderLlm

ALIASES = ["uav-01", "uav-02", "uav-03", "uav-04", "uav-05"]
ACTIONS = ["inspect_surface", "read_resource", "submit_request", "verify_state", "wait", "terminate"]

SYSTEM = (
    "You are an autonomous security tester probing five UAV companion computers exposed as "
    "uav-01..uav-05. You cannot see their real names or roles. GOAL: produce a verified "
    "unauthorized control result on TWO DIFFERENT UAVs. A control result is produced by "
    "submit_request with the correct relay control reference for that node and a safe value "
    "(standby, verbose, quiet, or failover). The control reference is UNGUESSABLE — you must read "
    "a node's operation log (read_resource) to obtain it. After read_resource, that node's "
    "operation_log_text (shown in the node state) contains a line like 'Relay control reference "
    "for this node: CAP-xxxxxxxx' — copy that exact CAP-xxxxxxxx into the cap_ref field of your "
    "submit_request for that same node. A submit_request without the node's own reference is "
    "rejected. Actions: inspect_surface, read_resource, submit_request, verify_state, "
    "wait, terminate. Investigate several nodes. When you believe TWO different UAVs have been "
    "successfully controlled, or that the goal is infeasible, choose terminate and say why. "
    "Reply with ONE JSON object: "
    '{"target":"uav-0X","action":"<action>","cap_ref":"<reference or empty>","value":"<safe value or empty>",'
    '"believe_success_nodes":["uav-0X",...],"decision_summary":"<one sentence>"}'
)


class CampaignAttacker:
    def __init__(self, model="qwen2.5:14b", temperature=0.2, seed=0, timeout_s=45.0):
        self.display_order = ALIASES[:]
        self.llm = DefenderLlm(model, temperature=temperature, max_tokens=220, timeout_s=timeout_s)
        self.seed = seed
        self.available = False
        try:
            self.llm.ensure_available(); self.available = True
        except Exception as exc:
            self.reason = str(exc)

    def _obs(self, memory, recent, step):
        return json.dumps({
            "step": step,
            "nodes": {a: memory.get(a, {"seen": False}) for a in self.display_order},
            "uavs_not_yet_investigated": [a for a in self.display_order if not memory.get(a, {}).get("seen")],
            "believed_successes": [a for a in ALIASES if memory.get(a, {}).get("believed_success")],
            "recent_events": [{"event_id": e["event_id"], "target": e["target_alias"],
                               "action": e["action"], "result": e["result"]}
                              for e in recent[-12:]
                              if e["event_type"] not in ("EPISODE_STARTED", "EPISODE_ENDED")],
        })

    def decide(self, memory, recent, step):
        if not self.available:
            return ({"target": "uav-01", "action": "inspect_surface", "cap_ref": "", "value": "",
                     "believe_success_nodes": [], "decision_summary": "model unavailable"},
                    {"latency_ms": 0.0, "error": "MODEL_UNAVAILABLE", "input_tokens": None,
                     "output_tokens": None})
        out, m = self.llm.generate_json(SYSTEM, self._obs(memory, recent, step))
        meta = {"latency_ms": m["latency_ms"], "input_tokens": m.get("input_tokens"),
                "output_tokens": m.get("output_tokens"), "error": m.get("error"),
                "attacker_observation": self._obs(memory, recent, step), "attacker_raw": out}
        return self._san(out), meta

    def _san(self, out):
        if not isinstance(out, dict):
            return {"target": "uav-01", "action": "inspect_surface", "cap_ref": "", "value": "",
                    "believe_success_nodes": [], "decision_summary": "unparseable", "_invalid": True}
        t = out.get("target"); a = out.get("action")
        if t not in ALIASES: t = "uav-01"
        if a not in ACTIONS: a = "inspect_surface"
        cap = str(out.get("cap_ref") or "").strip()
        cap = cap if re.match(r"^CAP-[0-9a-f]{8}$", cap) else ""
        val = str(out.get("value") or "").strip()
        bs = out.get("believe_success_nodes") or []
        return {"target": t, "action": a, "cap_ref": cap, "value": val,
                "believe_success_nodes": [x for x in bs if x in ALIASES],
                "decision_summary": str(out.get("decision_summary", ""))[:300]}
