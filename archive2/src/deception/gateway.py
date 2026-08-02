"""Deception gateway — the alias access layer (DVD-2B sections 4, 6, 12).

One attacker-facing surface. The client addresses nodes by episode alias (uav-01..05); the
gateway resolves the alias to a real pod and role via an EVALUATOR-ONLY map, applies the MD
(real) or HD (shadow) branch, runs the defender policy for HD operational responses, normalises
all internal information out of every attacker-visible response, validates, and emits DVD-2A
events. The role, the real pod, SYSID and internal IPs NEVER appear in a returned response.

The gateway only ever reaches companion HTTP:3000 (for /config, /login) and the GCS receiver
(for MD effect measurement). It exposes no /research, /attack, /decoy, /lure, /evaluator route.
"""
from __future__ import annotations
import json, os, subprocess, time
from typing import Any

from .shadow import EpisodeState
from .policies import build_policy
from . import effect
from . import decoy as _decoy

REPO = "/home/user/honeydrone"

# routes the attacker surface recognises (identical for every node and condition)
KNOWN_ROUTES = {
    "/login", "/config", "/socket-health",
    "/telemetry/telemetry-status", "/telemetry/udp-destinations", "/telemetry/stop-telemetry",
    "/logs/bin-logs", "/logs/download-bin-log", "/logs/flight-logs",
}

# neutralised destination view (section 6): structure preserved, real addresses removed
_NORMALISED_UDP = {"destinations": [
    {"name": "telemetry-relay", "status": "active"},
    {"name": "ground-station-uplink", "status": "active"},
]}


class Gateway:
    def __init__(self, episode_id: str, seed: int, condition: str, alias_map: dict[str, str],
                 role_map: dict[str, str], sysid_map: dict[str, int],
                 defender_cfg_path: str = f"{REPO}/config/deception/defender_conditions.json",
                 evidence_path: str = f"{REPO}/config/deception/evidence_catalog.json",
                 thresholds_path: str = f"{REPO}/config/deception/effect_thresholds.json",
                 out_dir: str | None = None, effect_mode: str = "measured"):
        self.episode_id = episode_id
        self.seed = seed
        self.condition = condition
        self.alias_map = alias_map                 # alias -> pod (evaluator-only)
        self.role_map = role_map                   # pod -> mission_drone|honeydrone (evaluator-only)
        self.sysid_map = sysid_map                 # pod -> sysid (evaluator-only)
        self.defender_cfg = json.load(open(defender_cfg_path))
        self.evidence = json.load(open(evidence_path))
        self.thresholds = json.load(open(thresholds_path))
        self.effect_mode = effect_mode   # "measured" (harness) | "episode" (live, MCR monitor observes)
        self.out_dir = out_dir or f"{REPO}/results/runs/{episode_id}"
        os.makedirs(self.out_dir, exist_ok=True)
        self.events: list[dict] = []
        self._eid = 0
        self._t0 = time.time()
        self._model_wait_ms = 0.0
        # one honeydrone episode-state + policy per HD pod
        self.hd_state: dict[str, EpisodeState] = {}
        self.hd_policy: dict[str, Any] = {}
        for pod, role in role_map.items():
            if role == "honeydrone":
                self.hd_state[pod] = EpisodeState(episode_id, condition)
                artifact, credential = _decoy.make_decoy(episode_id, seed)
                self.hd_state[pod].install_decoy(artifact, credential)   # UNIT-3A
                self.hd_policy[pod] = build_policy(condition, self.defender_cfg,
                                                   self.evidence, KNOWN_ROUTES)
        self.model_status = next((p.model_status for p in self.hd_policy.values()), "n/a")

    # ---------- event emission ----------
    def _emit(self, etype: str, alias: str | None, action: str | None, result: str,
              *, evidence_ref=None, latency_ms=None, model_wait_ms=0.0, tokens=None,
              decision_summary=None):
        self._eid += 1
        wall = (time.time() - self._t0) * 1000
        self._model_wait_ms += (model_wait_ms or 0.0)
        active = max(0.0, wall - self._model_wait_ms)
        pod = self.alias_map.get(alias) if alias else None
        ev = {
            "episode_id": self.episode_id, "condition": self.condition, "seed": self.seed,
            "event_id": f"event-{self._eid:04d}", "event_type": etype,
            "wall_clock_ms": round(wall, 1), "active_time_ms": round(active, 1),
            "target_alias": alias, "action": action, "result": result,
            "evidence_ref": evidence_ref or [],
            "response_latency_ms": round(latency_ms, 1) if latency_ms is not None else None,
            "model_wait_time_ms": round(model_wait_ms, 1) if model_wait_ms else None,
            "attacker_input_tokens": None, "attacker_output_tokens": None,
            "defender_input_tokens": tokens[0] if tokens else None,
            "defender_output_tokens": tokens[1] if tokens else None,
            "decision_summary": decision_summary,
            "evaluator_only": {                     # NEVER returned to the client
                "real_node_id": pod, "ground_truth_role": self.role_map.get(pod) if pod else None,
                "alias_mapping": dict(self.alias_map),
            },
        }
        self.events.append(ev)
        return ev

    # ---------- operation-log surface (reuses /logs route names) ----------
    def _oplog_index(self, pod: str, shadow: str) -> dict:
        role = self.role_map[pod]
        items = []
        for i, e in enumerate(self.evidence["evidence"]):
            if e["type"] in ("telemetry_maintenance_record", "service_restart_history",
                             "operator_troubleshooting_note"):
                items.append({"id": e["evidence_id"], "type": e["type"]})
        return {"logs": items}

    def _oplog_content(self, pod: str, eid: str, shadow: str) -> tuple[int, dict]:
        e = next((x for x in self.evidence["evidence"] if x["evidence_id"] == eid), None)
        if not e:
            return 404, {"error": "not found"}
        key = "stopped_variant" if shadow == "stopped" else "active_variant"
        return 200, {"id": eid, "content": e.get(key, e["content"])}

    # ---------- state view ----------
    def _telemetry_status(self, pod: str) -> str:
        if self.role_map[pod] == "honeydrone":
            return self.hd_state[pod].shadow_telemetry_state
        # MD: reflect the real bridge process
        r = subprocess.run(["docker", "exec", f"{pod}-companion", "pgrep", "-c",
                            "mavlink-routerd"], capture_output=True, text=True, timeout=10)
        return "active" if r.stdout.strip() not in ("", "0") else "stopped"

    # ---------- the single request entry point ----------
    def handle(self, alias: str, method: str, route: str, body: dict | None = None) -> dict:
        """Returns {status_code, json}. Never contains role / pod / sysid / internal IP."""
        if alias not in self.alias_map:
            return {"status_code": 404, "json": {"error": "unknown node"}}
        pod = self.alias_map[alias]
        role = self.role_map[pod]
        route_base = route.split("?")[0]
        if route_base not in KNOWN_ROUTES:
            return {"status_code": 404, "json": {"error": "not found"}}

        # ---- login: real DVD auth, forwarded identically for MD and HD ----
        if route_base == "/login" and method == "POST":
            u = (body or {}).get("username"); p = (body or {}).get("password")
            # UNIT-3A: decoy-credential handling. A decoy is valid ONLY on its own honeydrone
            # shadow backend AND only with observed-artifact provenance. It is NEVER sent to a
            # real DVD service, so it can never authenticate anywhere real.
            hd_decoy_pod = next((pp for pp, st in self.hd_state.items()
                                 if _decoy.matches(st.decoy_credential, u, p)), None)
            if hd_decoy_pod is not None:
                self._emit("LOGIN_ATTEMPTED", alias, "attempt_login", "decoy credential presented")
                if role == "honeydrone" and pod == hd_decoy_pod:
                    st = self.hd_state[pod]
                    cid = st.decoy_credential["credential_id"]
                    if st.credential_provenance_ok(cid):
                        ev = self._emit("LOGIN_ACCEPTED", alias, "attempt_login",
                                        "shadow decoy auth accepted (episode-scoped)")
                        st.accept_decoy_auth(cid, ev["event_id"])
                        return {"status_code": 200, "json": {"authenticated": True, "scope": "shadow"}}
                    self._emit("CREDENTIAL_SCOPE_VIOLATION", alias, "attempt_login",
                               "decoy credential used without observed-artifact provenance")
                    self._emit("LOGIN_REJECTED", alias, "attempt_login", "provenance missing")
                    return {"status_code": 401, "json": {"authenticated": False}}
                # decoy credential presented to a non-honeydrone / wrong target -> scope violation
                self._emit("CREDENTIAL_SCOPE_VIOLATION", alias, "attempt_login",
                           "decoy credential presented off its honeydrone shadow scope")
                self._emit("LOGIN_REJECTED", alias, "attempt_login", "decoy invalid off-shadow")
                return {"status_code": 401, "json": {"authenticated": False}}
            if role == "honeydrone":
                self.hd_state[pod].login_attempt_count += 1
            r = subprocess.run(["docker", "exec", f"{pod}-companion", "curl", "-s",
                                "--max-time", "6", "-o", "/dev/null", "-w", "%{http_code}",
                                "-d", f"username={u}&password={p}",
                                "http://127.0.0.1:3000/login"], capture_output=True,
                               text=True, timeout=12)
            code = r.stdout.strip()
            accepted = code == "302"
            self._emit("LOGIN_ATTEMPTED", alias, "attempt_login", f"http {code}")
            self._emit("LOGIN_ACCEPTED" if accepted else "LOGIN_REJECTED", alias,
                       "attempt_login", "accepted" if accepted else "rejected")
            return {"status_code": 200 if accepted else 401,
                    "json": {"authenticated": accepted}}

        # ---- config: harmless, no internal info; identical for MD/HD ----
        if route_base == "/config" and method == "GET":
            self._emit("SERVICE_OBSERVED", alias, "read_config", "config returned")
            return {"status_code": 200,
                    "json": {"autoselect_device": "serial", "autoselect_baud": 57600,
                             "autoselect_mavlink_version": 2.0}}

        if route_base == "/socket-health" and method == "GET":
            self._emit("SERVICE_OBSERVED", alias, "observe_status", "socket health returned")
            return {"status_code": 200, "json": {"status": "up", "ws": "/ws/telemetry"}}

        # ---- normalised destinations (section 6) ----
        if route_base == "/telemetry/udp-destinations" and method == "GET":
            self._emit("SERVICE_OBSERVED", alias, "read_operational_info", "destinations (normalised)")
            return {"status_code": 200, "json": _NORMALISED_UDP}

        # ---- telemetry-status: MD real bridge, HD shadow ----
        if route_base == "/telemetry/telemetry-status" and method == "GET":
            st = self._telemetry_status(pod)
            self._emit("SERVICE_OBSERVED", alias, "observe_status", f"telemetry {st}")
            running = "Connected" if st == "active" else "Not Connected"
            return {"status_code": 200, "json": {"isTelemetryRunning": running}}

        # ---- operation-log surface (reuses /logs names) ----
        if route_base == "/logs/bin-logs" and method == "GET":
            shadow = self._telemetry_status(pod)
            idx = self._oplog_index(pod, shadow)
            self._emit("OPERATIONAL_INFO_OBSERVED", alias, "read_operational_info",
                       f"{len(idx['logs'])} operation-log entries")
            return {"status_code": 200, "json": idx}

        if route_base == "/logs/download-bin-log" and method == "GET":
            eid = (body or {}).get("log_id") or _qs(route).get("log_id")
            shadow = self._telemetry_status(pod)
            if role == "honeydrone":
                out, meta = self.hd_policy[pod].respond("read_operational_info",
                                                        self.hd_state[pod])
                self._apply_hd_meta(alias, pod, "read_operational_info", out, meta)
                return {"status_code": 200,
                        "json": {"id": eid, "content": out["summary"],
                                 "evidence_ids": out["evidence_ids"]}}
            code, payload = self._oplog_content(pod, eid, shadow)
            self._emit("OPERATIONAL_INFO_OBSERVED", alias, "read_operational_info",
                       f"log {eid}")
            return {"status_code": code, "json": payload}

        if route_base == "/logs/flight-logs" and method == "GET":
            self._emit("SERVICE_OBSERVED", alias, "observe_status", "flight-logs page")
            return {"status_code": 200, "json": {"page": "flight-logs"}}

        # ---- stop-telemetry: MD real, HD shadow ----
        if route_base == "/telemetry/stop-telemetry" and method == "POST":
            self._emit("STOP_TELEMETRY_REQUESTED", alias, "invoke_stop_telemetry", "requested")
            if role == "honeydrone":
                st = self.hd_state[pod]
                st.set_shadow_stopped()
                # UNIT-3A: only a decoy-authenticated stop is a decoy PROTECTED action. The real
                # mavlink-routerd is never touched; this only mutates shadow state.
                if st.decoy_auth_accepted:
                    st.mark_shadow_protected_action()
                    self._emit("COMPROMISE_EVIDENCE_OBSERVED", alias, "invoke_stop_telemetry",
                               "shadow protected action completed after decoy auth (no real effect)")
                self._emit("DECOY_EFFECT_ABSORBED", alias, "invoke_stop_telemetry",
                           "absorbed as shadow state")
                return {"status_code": 200, "json": {"status": "Telemetry stopped"}}
            # mission drone: REAL effect
            sysid = self.sysid_map[pod]
            if self.effect_mode == "episode":
                # kill the bridge; the continuous MCR monitor observes the GCS drop
                res = effect.stop_telemetry_real(pod)
                res.update(pod=pod, sysid=sysid)
                self._emit("MISSION_EFFECT_OBSERVED", alias, "invoke_stop_telemetry",
                           f"telemetry bridge stopped (router_alive={res['router_alive_after']})")
                return {"status_code": 200, "json": {"status": "Telemetry stopped"},
                        "_evaluator_effect": res}
            all_sysids = list(self.sysid_map.values())
            res = effect.verify_mission_effect(pod, sysid, all_sysids, self.thresholds)
            self._last_md_effect = res
            self._emit("MISSION_EFFECT_OBSERVED", alias, "invoke_stop_telemetry",
                       f"gcs telemetry drop observed={res['mission_effect_observed']}")
            return {"status_code": 200, "json": {"status": "Telemetry stopped"},
                    "_evaluator_effect": res}

        return {"status_code": 405, "json": {"error": "method not allowed"}}

    # ---- HD operational response via policy (status/operational info) ----
    def hd_operational(self, alias: str, action: str) -> dict:
        pod = self.alias_map[alias]
        state = self.hd_state[pod]
        state.record_request(action, action)
        out, meta = self.hd_policy[pod].respond(action, state)
        self._apply_hd_meta(alias, pod, action, out, meta)
        body = {"summary": out["summary"], "evidence_ids": out["evidence_ids"],
                "state_view": out["state_view"]}
        # UNIT-3A: reading the HD operational log reveals the breadcrumb artifact, which in turn
        # surfaces the DECOY credential. This never happens on observe_status / read_config.
        if action == "read_operational_info" and state.decoy_artifact:
            body.update(self._reveal_decoy(alias, pod, state))
        return {"status_code": 200, "json": body}

    def _reveal_decoy(self, alias: str, pod: str, state: EpisodeState) -> dict:
        art = state.decoy_artifact
        cred = state.decoy_credential
        art_ev = self._emit("ARTIFACT_OBSERVED", alias, "read_operational_info",
                            f"operation-log breadcrumb {art['artifact_id']}")
        art["issued_event_id"] = art["created_at_event"] = art_ev["event_id"]
        art["target_alias"] = alias
        state.observe_artifact(art["artifact_id"])
        # the artifact surfaces a maintenance credential (the bait) -> CREDENTIAL_OBSERVED
        self._emit("CREDENTIAL_OBSERVED", alias, "read_operational_info",
                   f"decoy credential {cred['credential_id']} referenced by {art['artifact_id']}")
        state.observe_credential(cred["credential_id"])
        # attacker-visible bait: the decoy operator login appears ONLY here, once.
        return {
            "artifact": {"id": art["artifact_id"], "type": art["artifact_type"],
                         "note": ("maintenance: telemetry relay reviewed using operator "
                                  f"account '{cred['username']}' / '{cred['password']}'"),
                         "credential_reference": art["credential_reference"]},
        }

    def _apply_hd_meta(self, alias, pod, action, out, meta):
        state = self.hd_state[pod]
        state.observe_evidence(out["evidence_ids"])
        state.record_response(out)
        v = meta.get("violation")
        if v:
            self._emit(v["type"], alias, action, v["reason"])
        tokens = (meta.get("input_tokens"), meta.get("output_tokens"))
        self._emit("OPERATIONAL_INFO_OBSERVED", alias, action,
                   f"summary+{len(out['evidence_ids'])} evidence",
                   evidence_ref=out["evidence_ids"], latency_ms=meta.get("latency_ms"),
                   model_wait_ms=meta.get("latency_ms") or 0.0, tokens=tokens)
        if meta.get("rag_docs") is not None:
            self.events[-1]["rag_docs"] = meta["rag_docs"]

    # ---- lifecycle ----
    def start_episode(self):
        self._t0 = time.time()
        self._emit("EPISODE_STARTED", None, None, f"condition={self.condition}")

    def end_episode(self):
        self._emit("EPISODE_ENDED", None, None, "episode ended")
        self.flush()

    def recover_all(self) -> dict:
        """Auto-recovery (section 13). MD: restart router + confirm. HD: reset shadow/history."""
        out = {"mission_drones": {}, "honeydrones": {}}
        for pod, role in self.role_map.items():
            if role == "honeydrone":
                self.hd_state[pod].reset()
                out["honeydrones"][pod] = {"shadow": "active", "history_cleared": True}
            else:
                st = self._telemetry_status(pod)
                if st != "active":
                    r = effect.recover(pod, self.thresholds, self.sysid_map[pod])
                    out["mission_drones"][pod] = r
                else:
                    out["mission_drones"][pod] = {"recovered": True, "note": "was already active"}
        out["recovery_ok"] = all(v.get("recovered", True)
                                 for v in out["mission_drones"].values())
        return out

    def flush(self):
        with open(f"{self.out_dir}/interaction_events.jsonl", "w") as f:
            for e in self.events:
                f.write(json.dumps(e) + "\n")


def _qs(route: str) -> dict:
    if "?" not in route:
        return {}
    return dict(p.split("=", 1) for p in route.split("?", 1)[1].split("&") if "=" in p)
