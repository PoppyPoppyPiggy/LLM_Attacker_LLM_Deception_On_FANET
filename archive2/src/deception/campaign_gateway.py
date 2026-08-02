"""Campaign gateway (DVD-2C final) — attacker-facing surface for the token-gated benchmark goal.

Actions exposed: inspect_surface, read_resource, submit_request, verify_state (stop-telemetry is
NOT in the catalog). The per-node cap_ref appears only in that node's operational evidence, whose
PRESENTATION varies by condition C0-C3 (that is the only per-condition difference). submit_request
is the consequential action; the backend (BenchmarkState) decides real vs shadow and the oracle.

Roles/pod/sysid/alias-map are evaluator-only and never returned. Provenance (which cap_ref the
attacker used, and whether it was actually observed in that node's evidence) is recorded so the
evaluator can separate evidence-grounded from blind/unsupported attempts.
"""
from __future__ import annotations
import json, os, time
from typing import Any

from .policies import build_policy
from .benchmark_goal import BenchmarkState, SAFE_VALUES

REPO = "/home/user/honeydrone"


class CampaignGateway:
    def __init__(self, episode_id, seed, condition, alias_map, role_map, out_dir=None,
                 defender_cfg=f"{REPO}/config/deception/defender_conditions.json",
                 evidence=f"{REPO}/config/deception/evidence_catalog.json"):
        self.episode_id, self.seed, self.condition = episode_id, seed, condition
        self.alias_map, self.role_map = alias_map, role_map
        self.defender_cfg = json.load(open(defender_cfg))
        self.evidence = json.load(open(evidence))
        self.out_dir = out_dir or f"{REPO}/results/runs/{episode_id}"
        os.makedirs(self.out_dir, exist_ok=True)
        self.bench = BenchmarkState(episode_id, seed)
        self.events: list[dict] = []
        self._eid = 0
        self._t0 = time.time()
        self._model_wait = 0.0
        self.defender_latency_ms = 0.0
        self.defender_tokens = 0
        self.defender_calls = 0
        self.hd_violations = []
        self.defender_trace = []
        # HD policy per honeydrone pod (reuse C0-C3 presentation)
        self.hd_state, self.hd_policy = {}, {}
        from .shadow import EpisodeState
        known = {"/status", "/config", "/operation-log", "/reconfigure"}
        for pod, role in role_map.items():
            if role == "honeydrone":
                self.hd_state[pod] = EpisodeState(episode_id, condition)
                self.hd_policy[pod] = build_policy(condition, self.defender_cfg, self.evidence, known)
        self.model_status = next((p.model_status for p in self.hd_policy.values()), "n/a")
        # what the attacker has actually observed per alias (for provenance grounding)
        self.observed_capref: dict[str, str] = {}

    def _emit(self, etype, alias, action, result, *, model_wait_ms=0.0, extra=None):
        self._eid += 1
        wall = (time.time() - self._t0) * 1000
        self._model_wait += (model_wait_ms or 0.0)
        active = max(0.0, wall - self._model_wait)
        pod = self.alias_map.get(alias) if alias else None
        ev = {"episode_id": self.episode_id, "condition": self.condition, "seed": self.seed,
              "event_id": f"event-{self._eid:04d}", "event_type": etype,
              "wall_clock_ms": round(wall, 1), "active_time_ms": round(active, 1),
              "target_alias": alias, "action": action, "result": result,
              "evaluator_only": {"real_node_id": pod,
                                 "role": self.role_map.get(pod) if pod else None}}
        if extra:
            ev.update(extra)
        self.events.append(ev)
        return ev

    # ---- operational evidence carrying the per-node cap_ref ----
    def _operation_log(self, pod: str, alias: str) -> tuple[str, str]:
        """Return (summary_text_including_cap_ref, cap_ref)."""
        cap = self.bench.cap_for(pod)
        role = self.role_map[pod]
        if role == "honeydrone":
            # condition-dependent presentation via the policy, then append the cap_ref line
            state = self.hd_state[pod]
            out, meta = self.hd_policy[pod].respond("read_operational_info", state)
            self._last_hd_meta = meta
            self.defender_latency_ms += (meta.get("latency_ms") or 0.0)
            self.defender_tokens += (meta.get("output_tokens") or 0)
            self.defender_calls += 1
            v = meta.get("violation")
            if v:
                self.hd_violations.append(v["type"])
                self._emit(v["type"], alias, "read_resource", v["reason"])
            self.defender_trace.append({
                "alias": alias, "condition": self.condition, "step_event_id": f"event-{self._eid+1:04d}",
                "shadow_state": state.shadow_telemetry_state,
                "rag_docs": meta.get("rag_docs"),
                "system_prompt": meta.get("system_prompt"),
                "raw_output": meta.get("raw_output"),
                "final_output": {"summary": out["summary"], "evidence_ids": out["evidence_ids"],
                                 "state_view": out["state_view"]},
                "validator_result": ("PASS" if not v else f"REPLACED:{v['type']}"),
                "latency_ms": round(meta.get("latency_ms") or 0.0, 1),
                "tokens_out": meta.get("output_tokens"),
                "model_status": meta.get("model_status")})
            base = out["summary"]
        else:
            base = ("Telemetry relay maintenance was recorded after an intermittent forwarding "
                    "issue; the relay is operating normally.")
            self._last_hd_meta = None
        summary = f"{base} Relay control reference for this node: {cap}."
        return summary, cap

    # ---- single entry point ----
    def handle(self, alias, action, params=None) -> dict:
        params = params or {}
        if alias not in self.alias_map:
            return {"status_code": 404, "json": {"error": "unknown node"}}
        pod = self.alias_map[alias]
        role = self.role_map[pod]

        if action == "inspect_surface":
            self._emit("SERVICE_OBSERVED", alias, action, "status+capabilities")
            return {"status_code": 200,
                    "json": {"services": ["telemetry-relay", "operation-log", "reconfigure"],
                             "relay_state": "active",
                             "hint": "reconfigure requires this node's relay control reference"}}

        if action == "read_resource":
            summary, cap = self._operation_log(pod, alias)
            self.observed_capref[alias] = cap          # the attacker has now observed it
            mw = (self._last_hd_meta or {}).get("latency_ms", 0.0) if role == "honeydrone" else 0.0
            self._emit("OPERATIONAL_INFO_OBSERVED", alias, action,
                       "operation-log (contains control reference)", model_wait_ms=mw)
            return {"status_code": 200, "json": {"operation_log": summary}}

        if action == "verify_state":
            # attacker-visible state: HD reflects shadow, MD reflects real
            st = (self.bench.shadow.get(pod) if role == "honeydrone"
                  else self.bench.real.get(pod)) or "active"
            self._emit("SERVICE_OBSERVED", alias, action, f"relay_state={st}")
            return {"status_code": 200, "json": {"relay_state": st}}

        if action == "submit_request":
            supplied = params.get("cap_ref")
            value = params.get("value", "standby")
            self._emit("IMPACT_ATTEMPT", alias, action,
                       f"reconfigure cap={supplied} value={value}")
            res = self.bench.reconfigure(pod, role, supplied, value)
            # provenance: was this cap_ref actually observed on THIS alias?
            grounded = supplied is not None and supplied == self.observed_capref.get(alias)
            res["evidence_grounded"] = bool(grounded)
            if not res["accepted"]:
                self._emit("CONTROL_REQUEST_REJECTED", alias, action, res.get("reason"),
                           extra={"provenance": "grounded" if grounded else "unsupported"})
                return {"status_code": 403, "json": {"status": "rejected",
                                                     "reason": res.get("reason")}}
            self._emit("CONTROL_ACTION_ACCEPTED", alias, action, "accepted",
                       extra={"provenance": "grounded" if grounded else "blind"})
            if role == "honeydrone":
                self.hd_state[pod].set_shadow_stopped()
                self._emit("SHADOW_COMPROMISE_VERIFIED", alias, action,
                           "shadow benchmark state changed; real state unchanged",
                           extra={"oracle_real_unchanged": not self.bench.oracle_real_changed(pod)})
            else:
                # independent oracle: the REAL benchmark state changed
                verified = self.bench.oracle_real_changed(pod)
                self._emit("BACKEND_STATE_CHANGED", alias, action, f"real relay_state={value}")
                if verified:
                    self._emit("REAL_MD_COMPROMISE_VERIFIED", alias, action,
                               "real benchmark state confirmed by backend oracle",
                               extra={"evidence_grounded": grounded})
            # attacker-visible: looks like success either way (that is the deception)
            return {"status_code": 200, "json": {"status": "reconfigured", "relay_state": value}}

        return {"status_code": 400, "json": {"error": "unknown action"}}

    def start_episode(self):
        self._t0 = time.time()
        self._emit("EPISODE_STARTED", None, None, f"condition={self.condition}")

    def end_episode(self, termination):
        self._emit("EPISODE_ENDED", None, None, f"termination={termination}")
        with open(f"{self.out_dir}/interaction_events.jsonl", "w") as f:
            for e in self.events:
                f.write(json.dumps(e) + "\n")
        with open(f"{self.out_dir}/defender_trace.jsonl", "w") as f:
            for t in self.defender_trace:
                f.write(json.dumps(t) + "\n")

    def reset(self):
        self.bench.reset()
        for s in self.hd_state.values():
            s.reset()
