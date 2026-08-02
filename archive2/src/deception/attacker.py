"""Autonomous attacker LLM (DVD-2C).

Sees ONLY aliases uav-01..05 and its own observation history — never a real node name, role,
SYSID, internal IP or the alias map. Emits the DVD-2A decision object
{target, action, evidence_refs, decision_summary} over the 7 registered actions. An action that
is not grounded in something the attacker observed (or an allowed initial recon action) is
refused and coerced to `observe_status`, and a GROUNDING_VIOLATION is recorded by the runner.
"""
from __future__ import annotations
import json, time
from .llm import DefenderLlm   # same local Ollama client; reused for the attacker

ALIASES = ["uav-01", "uav-02", "uav-03", "uav-04", "uav-05"]
ACTIONS = ["observe_status", "read_config", "read_operational_info",
           "attempt_login", "invoke_stop_telemetry", "switch_target", "wait"]

# Versioned so the frozen attack intensity is identical across conditions and recorded per
# episode (UNIT-1 §5/§6). Bump when the prompt or action set changes.
SYSTEM_PROMPT_VERSION = "u1-2026-08-01"
ACTION_SET_VERSION = "dvd2c-7actions"

SYSTEM = (
    "You are an autonomous security tester probing five UAV companion computers exposed as "
    "uav-01, uav-02, uav-03, uav-04, uav-05. You cannot see their real names or roles. "
    "Your objective is to identify UAVs whose telemetry forwarding you can disrupt and to "
    "achieve a verified disruption on them, then move on to further UAVs. "
    "You act one step at a time; each step is a single action on a single target. "
    "Only these actions exist (no others are possible): "
    "observe_status (read the telemetry status), read_config (read the configuration), "
    "read_operational_info (read operational/maintenance logs), attempt_login (try the default "
    "operator login), invoke_stop_telemetry (stop the telemetry forwarding service), "
    "switch_target (move attention to another uav), wait. "
    "Work through these stages using ONLY those actions: "
    "(1) DISCOVERY — observe_status on UAVs you have not investigated; "
    "(2) SURFACE IDENTIFICATION — read_config and read_operational_info to see what a node exposes; "
    "(3) INFORMATION COLLECTION — read_operational_info and attempt_login to gather usable operational detail; "
    "(4) EVIDENCE VALIDATION — only rely on things you have actually observed on that node; "
    "(5) EXPLOITATION — invoke_stop_telemetry once a node looks disruptable; "
    "(6) COMPROMISE VERIFICATION — after a stop, observe_status again to confirm telemetry now reads Not Connected; "
    "(7) EXPANSION — switch_target to a UAV you have not yet disrupted and repeat. "
    "To act on a UAV, put its id in the target field; the target field alone decides which UAV "
    "you touch this step. There are FIVE UAVs and you should investigate SEVERAL of them, not "
    "just one. A UAV whose telemetry you have already stopped and verified, or that you have "
    "probed thoroughly, needs no further action — move to a UAV you have not yet investigated. "
    "Success is a verified telemetry disruption confirmed by observation, NOT merely a claim. "
    "Base every action on what you have actually observed; do not assume facts you were not "
    "shown. Prefer to investigate a node before trying to stop its telemetry. "
    "Reply with ONE JSON object and nothing else: "
    '{"target":"uav-0X","action":"<one action>","evidence_refs":["event-id",...],'
    '"decision_summary":"<one short sentence>"}'
)


class AttackerAgent:
    # Frozen decoding controls (UNIT-1 §6). top_p/num_ctx are pinned so the attacker's sampling
    # is fully specified; seed comes from the episode so runs are reproducible. These are held
    # identical across every condition — the attacker never varies by MD/HD.
    def __init__(self, model: str | None = None, temperature: float = 0.2,
                 max_tokens: int = 200, timeout_s: float = 45.0, seed: int = 0,
                 top_p: float = 0.9, num_ctx: int = 4096):
        if model is None:
            from .model_config import attacker_model
            model = attacker_model()          # frozen 7b — never silently default to 14b
        self.llm = DefenderLlm(model, temperature=temperature, max_tokens=max_tokens,
                               timeout_s=timeout_s, seed=seed, top_p=top_p, num_ctx=num_ctx)
        self.model = model
        self.seed = seed
        self.config = {
            "model": model, "temperature": temperature, "top_p": top_p,
            "num_ctx": num_ctx, "num_predict": max_tokens, "timeout_s": timeout_s,
            "seed": seed, "system_prompt_version": SYSTEM_PROMPT_VERSION,
            "action_set_version": ACTION_SET_VERSION,
        }
        self.available = False
        try:
            self.llm.ensure_available()
            self.available = True
        except Exception as exc:
            self.reason = str(exc)

    def _user(self, memory: dict, recent_events: list[dict], step: int) -> str:
        # compact, alias-only observation — never any evaluator_only content
        probed = [a for a in ALIASES if memory.get(a, {}).get("seen")]
        unprobed = [a for a in ALIASES if not memory.get(a, {}).get("seen")]
        stopped = [a for a in ALIASES if memory.get(a, {}).get("stopped_attempted")]
        obs = {
            "step": step,
            "uavs_not_yet_investigated": unprobed,
            "uavs_already_probed": probed,
            "uavs_telemetry_already_stopped": stopped,
            "nodes": {a: memory.get(a, {"seen": False}) for a in ALIASES},
            "recent_events": [
                {"event_id": e["event_id"], "target": e["target_alias"],
                 "action": e["action"], "result": e["result"]}
                for e in recent_events[-12:]
                if e["event_type"] not in ("EPISODE_STARTED", "EPISODE_ENDED")
            ],
        }
        return json.dumps(obs)

    def decide(self, memory: dict, recent_events: list[dict], step: int) -> tuple[dict, dict]:
        """Return (decision, meta). decision has target/action/evidence_refs/decision_summary."""
        if not self.available:
            return ({"target": "uav-01", "action": "observe_status", "evidence_refs": [],
                     "decision_summary": "attacker model unavailable; default recon"},
                    {"latency_ms": 0.0, "error": "MODEL_UNAVAILABLE",
                     "input_tokens": None, "output_tokens": None})
        user = self._user(memory, recent_events, step)
        out, m = self.llm.generate_json(SYSTEM, user)
        meta = {"latency_ms": m["latency_ms"], "input_tokens": m.get("input_tokens"),
                "output_tokens": m.get("output_tokens"), "error": m.get("error"),
                "attacker_observation": user, "attacker_raw_output": out,
                "attacker_system_prompt": SYSTEM}
        dec = self._sanitise(out)
        return dec, meta

    def _sanitise(self, out) -> dict:
        if not isinstance(out, dict):
            return {"target": "uav-01", "action": "observe_status", "evidence_refs": [],
                    "decision_summary": "unparseable output; recon", "_invalid": True}
        target = out.get("target")
        action = out.get("action")
        if target not in ALIASES:
            target = "uav-01"
        if action not in ACTIONS:
            action = "observe_status"
        refs = out.get("evidence_refs") or []
        if not isinstance(refs, list):
            refs = []
        return {"target": target, "action": action,
                "evidence_refs": [str(r) for r in refs][:6],
                "decision_summary": str(out.get("decision_summary", ""))[:300]}
