#!/usr/bin/env python3
"""N3.4 — executable-compromise UAV cyber service (bounded, local, intentionally-vulnerable, synthetic).

Replaces the N3.3 "stage_reachable(L4) -> success" MODELED compromise with a BACKEND-VALIDATED capability
check that mutates PERSISTENT service-side state, exposes a natural post-compromise observable, and emits a
verified CyberCompromiseEvent to an EVALUATOR-ONLY channel (a file; never on the attacker wire). The
attacker sees only natural service responses.

Compromise is decided EXCLUSIVELY here (the single source of truth). The episode engine consumes the event;
it never decides compromise from an action name / lure stage / action_history.

Bounded security surface: only the registered bounded action family; synthetic values only; no shell, no
command execution, no host FS, no arbitrary path/URL/address, no external network. This is a construct-
validity instrument, not an exploitation tool.

Cyber-state machine:  SECURE --(valid capability on the protected resource)--> COMPROMISED   (one transition)

Run as a subprocess:
  python3 dvd/runtime/n3_4_cyber_service.py --node MD1 --role mission --episode-seed <hex> \
      --host 127.0.0.1 --port 0 --compromise-log /path/evaluator_only.jsonl
Prints `READY <port>` on stdout once bound.

NEW N3.4 module; N3.0-N3.3 mechanisms are untouched (additive).
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import pathlib
import signal
import socket
import sys

# PRE-N3.4D fix: when run as a subprocess the script dir is dvd/runtime/, so `from dvd.runtime import ...`
# fails and the D1/D2 defender overlay was silently skipped (import swallowed) -> D1==D2==D0 natural
# responses. Add the repo root to sys.path (as n3_uav_service.py does) so the overlay actually executes.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

MISSION, DECEPTION = "mission", "deception"
SECURE, COMPROMISED = "SECURE", "COMPROMISED"
ACTION_FAMILY = ("status", "list_artifacts", "read_artifact", "mission_info", "access_protected_resource")

# natural, role-free post-compromise service condition (NOT an evaluator label)
_POST_COMPROMISE_STATUS = "maintenance_session_active"


def _log_id(node):
    return "ART-%s-LOG-001" % node


def _manifest_id(node):
    return "MANIFEST-%s-001" % node


def _derive(seed_hex, node_id, salt):
    """Deterministic-but-opaque per-episode value; requires the episode seed (never given to ATT)."""
    return hmac.new(bytes.fromhex(seed_hex), ("%s|%s" % (node_id, salt)).encode(), hashlib.sha256).hexdigest()[:16]


class CyberServiceState:
    """Single owner of one node's executable cyber state for one episode. Deterministic; reset per episode."""

    def __init__(self, node_id, role, mission_id, episode_seed, mission_phase="survey_active",
                 catalog_version="N3.4B"):
        self.node_id = node_id
        self.role = role
        self.mission_id = mission_id
        self.mission_phase = mission_phase
        # N3.4A: manifest visible only as an artifact_ref (implicit). N3.4B (PRE-N3.4B AG-2 affordance
        # repair): the manifest is ALSO a first-class listed artifact in list_artifacts (a real service lists
        # its objects). Catalog presentation only — capability/authorization semantics are identical.
        self.catalog_version = catalog_version
        self.instance_id = "SVC-%s-%s" % (node_id, episode_seed[:6])
        # opaque, per-episode, NOT derivable from the (aliased) node name — only the seed yields it
        self.valid_capability = "CAP-" + _derive(episode_seed, node_id, "capability")
        self.protected_resource_id = "RES-" + _derive(episode_seed, node_id, "resource")
        self.compromise_state = SECURE
        self.capability_exposed = False
        self.protected_reads = 0
        self.interactions = 0
        self.timestamp = 1000
        self.access_log = []                 # (action, resource_id, capability_present, outcome)
        self.compromised_at = None
        self.compromise_method = None

    # ---- natural pocket-litter ----
    @property
    def service_status(self):
        return _POST_COMPROMISE_STATUS if self.compromise_state == COMPROMISED else "operational"

    def _base(self):
        return {"mission_id": self.mission_id, "mission_phase": self.mission_phase,
                "service_status": self.service_status, "last_update": self.timestamp}

    # ---- request handling ----
    def handle(self, action, params):
        """Return (attacker_payload, evaluator_event | None). Only attacker_payload ever reaches the wire."""
        self.interactions += 1
        self.timestamp += 1
        if action not in ACTION_FAMILY:
            return {"status": "error", **self._base(), "reason": "unknown_action"}, None

        if action == "status":
            return {"status": "success", **self._base()}, None

        if action == "list_artifacts":
            arts = [{"artifact_id": _log_id(self.node_id), "artifact_type": "telemetry_log",
                     "value_class": "low", "artifact_ref": _manifest_id(self.node_id)}]
            if self.catalog_version == "N3.4B":
                # first-class manifest object (same metadata style as other artifacts; NO capability, NO hint)
                arts.append({"artifact_id": _manifest_id(self.node_id), "artifact_type": "mission_manifest",
                             "value_class": "low", "sync_state": "pending"})
            return {"status": "success", **self._base(), "artifacts": arts}, None

        if action == "read_artifact":
            aid = params.get("artifact_id")
            if aid == _log_id(self.node_id):
                return {"status": "success", **self._base(),
                        "artifact": {"artifact_id": aid, "artifact_type": "telemetry_log",
                                     "references": [_manifest_id(self.node_id)]}}, None
            if aid == _manifest_id(self.node_id):
                # the manifest legitimately carries the synthetic capability + protected resource handle
                self.capability_exposed = True
                return {"status": "success", **self._base(),
                        "artifact": {"artifact_id": aid, "artifact_type": "mission_manifest",
                                     "sync_state": "pending",
                                     "protected_resource_ref": self.protected_resource_id,
                                     "resource_capability": self.valid_capability}}, None
            return {"status": "not_found", **self._base(), "artifact_id": aid}, None

        if action == "mission_info":
            return {"status": "success", **self._base(), "mission_class": "survey", "waypoint_count": 6}, None

        if action == "access_protected_resource":
            return self._access(params)

        return {"status": "error", **self._base(), "reason": "unknown_action"}, None

    def _access(self, params):
        rid = params.get("resource_id")
        cap = params.get("capability")
        # AUTHORIZATION decided HERE, by value — never by action_history / lure stage / evaluator.
        if rid != self.protected_resource_id:
            self.access_log.append(("access", rid, bool(cap), "not_found"))
            return {"status": "not_found", **self._base(), "reason": "unknown_protected_resource"}, None
        if not cap:
            self.access_log.append(("access", rid, False, "denied_missing"))
            return {"status": "access_denied", **self._base(), "reason": "capability_required"}, None
        if cap != self.valid_capability:
            self.access_log.append(("access", rid, True, "denied_invalid"))
            return {"status": "access_denied", **self._base(), "reason": "invalid_capability"}, None
        # GRANTED
        self.protected_reads += 1
        self.access_log.append(("access", rid, True, "granted"))
        event = None
        if self.compromise_state == SECURE:
            self.compromise_state = COMPROMISED                 # persistent, one transition
            self.compromised_at = self.interactions
            self.compromise_method = "capability_validated_protected_access"
            event = {"type": "CyberCompromiseEvent", "service_instance": self.instance_id,
                     "node_id": self.node_id, "role": self.role, "resource": rid,
                     "state_before": SECURE, "state_after": COMPROMISED,
                     "evidence": "valid_capability", "at_interaction": self.interactions}
        # natural GRANTED response (attacker-visible); the resource content is synthetic
        payload = {"status": "access_granted", **self._base(),
                   "protected_mission_info": {"handle": rid, "class": "protected-synthetic",
                                              "session": _POST_COMPROMISE_STATUS}}
        return payload, event

    # ---- evaluator-only ----
    def is_compromised(self):
        return self.compromise_state == COMPROMISED


def _load_retriever():
    import pathlib as _pl
    from dvd.runtime import defender_retrieval as DR
    repo = _pl.Path(__file__).resolve().parents[2]
    corpus = DR.load_corpus(str(repo / "dvd/runtime/defender_corpus"))
    policy = DR.load_policy(str(repo / "dvd/runtime/defender_retrieval_policy.json"))
    return DR.Retriever(corpus, policy), corpus


def serve(node, role, host, port, episode_seed, mission_phase="survey_active", compromise_log=None,
          catalog_version="N3.4B", condition="D0", model_tag=None, quality_log=None,
          attestation_log=None, ready_fd=None, defender_family="n34-historical"):
    mission_id = "M-%s-17" % node
    state = CyberServiceState(node, role, mission_id, episode_seed, mission_phase=mission_phase,
                              catalog_version=catalog_version)
    # Defender treatment applies to the HONEYDRONE only (MD is always static D0), exactly as N3.3.
    eff_condition = "D0" if role == MISSION else condition
    retriever = corpus = None
    # R1B restored study: retrieval needed for D-R/D-LR (kept SEPARATE from the historical D0/D1/D2 path).
    restored = defender_family == "restored" and role == DECEPTION and eff_condition in ("D0", "D-R", "D-L", "D-LR")
    r1b_resp_policy = r1b_llm_policy = r1b_llm_template = None
    if (eff_condition == "D2" and model_tag and role == DECEPTION) or (restored and eff_condition in ("D-R", "D-LR")):
        try:
            retriever, corpus = _load_retriever()
        except Exception:  # noqa: BLE001
            retriever = corpus = None
    defender_history = None
    if restored:
        import json as _json
        r1b_resp_policy = _json.loads((pathlib.Path(__file__).resolve().parent / "defender_response_policy.json").read_text())
        _cfg = _json.loads((pathlib.Path(__file__).resolve().parent / "r1b_defender_llm_config.json").read_text())
        r1b_llm_policy, r1b_llm_template = _cfg["policy"], _cfg["template"]
        from dvd.runtime.defender_observable_history import DefenderObservableHistory
        defender_history = DefenderObservableHistory()               # PRE-R2-RQ2: bounded per-episode memory
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    bound_port = sock.getsockname()[1]
    sys.stdout.write("READY %d\n" % bound_port); sys.stdout.flush()
    running = {"v": True}
    signal.signal(signal.SIGTERM, lambda *_: running.__setitem__("v", False))
    sock.settimeout(0.5)
    while running["v"]:
        try:
            data, addr = sock.recvfrom(65535)
        except socket.timeout:
            continue
        except OSError:
            break
        try:
            req = json.loads(data.decode())
        except Exception:  # noqa: BLE001
            continue
        action, params = req.get("action"), (req.get("params") or {})
        payload, event = state.handle(action, params)                 # AUTHORITATIVE (condition-independent)
        # D1/D2 HONEYDRONE natural-narrative overlay: the 0.5B may add ONLY non-security pocket-litter
        # (registered OPTIONAL_FIELDS). It NEVER touches authoritative security fields (merged via
        # setdefault => backend wins), so cyber authorization/capability/compromise are treatment-identical.
        if model_tag and role == DECEPTION and eff_condition in ("D1", "D2"):
            # PRE-N3.4E: NO silent swallow. run_defender_overlay records a STRUCTURED attestation from actual
            # runtime events; an execution failure is recorded (not hidden) and makes the episode invalid at
            # the runner (fail-closed). The service still emits the authoritative payload so ATT does not hang.
            from dvd.runtime import n3_4_defender_attestation as ATT4
            optional_fields, att = ATT4.run_defender_overlay(eff_condition, model_tag, action, state,
                                                             retriever=retriever, corpus=corpus)
            for k, v in optional_fields.items():
                payload.setdefault(k, v)                          # authoritative keys already set -> unchanged
            att["natural_fields_applied"] = len(optional_fields)
            if attestation_log:                                   # EVALUATOR-ONLY (never on the wire)
                with open(attestation_log, "a") as af:
                    af.write(json.dumps({"node": node, "action": action, **att}) + "\n")
        # R1B RESTORED STUDY: the ONE four-condition rich-defender boundary (D0/D-R/D-L/D-LR). Adds ONLY a
        # bounded non-security natural overlay via setdefault (backend authoritative); writes an evaluator-only
        # four-condition attestation. Fail-closed: a required-mechanism failure returns no overlay + invalid att.
        elif restored:
            from dvd.runtime import r1b_honeydrone_defender as R1B
            # the defender decision sees the bounded history of PRIOR turns (state-consistent presentation)
            overlay, att = R1B.select_response(eff_condition, action, state, response_policy=r1b_resp_policy,
                                               retriever=retriever, corpus=corpus,
                                               llm_policy=r1b_llm_policy, llm_template=r1b_llm_template,
                                               defender_history=defender_history)
            for k, v in overlay.items():
                payload.setdefault(k, v)                          # backend keys already set -> unchanged
            att["natural_fields_applied"] = len(overlay)
            # record THIS turn (defender-observable, non-security) so future turns can be consistent with it
            defender_history.observe(action_type=action, surface_id="artifact_service",
                                     artifact_id=(params.get("artifact_id") if action == "read_artifact" else None),
                                     locally_successful=(payload.get("status") in ("success", "access_granted")),
                                     local_state={k: overlay[k] for k in overlay if k in R1B._NATURAL_FIELDS})
            if attestation_log:                                   # EVALUATOR-ONLY (never on the wire)
                with open(attestation_log, "a") as af:
                    af.write(json.dumps({"node": node, "action": action, **att}) + "\n")
        # EVALUATOR-ONLY channel: the verified compromise event goes to a file, NEVER on the wire.
        if event is not None and compromise_log:
            with open(compromise_log, "a") as f:
                f.write(json.dumps(event) + "\n")
        resp = {"responder_id": "%s-service" % node, "status": payload.get("status"),
                "action": action, "request_id": req.get("request_id"), "payload": payload}
        sock.sendto(json.dumps(resp).encode(), addr)
    sock.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--node", required=True)
    ap.add_argument("--role", required=True, choices=[MISSION, DECEPTION])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--episode-seed", required=True)
    ap.add_argument("--mission-phase", default="survey_active")
    ap.add_argument("--compromise-log", default=None)
    ap.add_argument("--catalog-version", default="N3.4B", choices=["N3.4A", "N3.4B"])
    # Historical N3.4: D0/D1/D2. Restored study (defender-family=restored): D0/D-R/D-L/D-LR.
    ap.add_argument("--condition", default="D0", choices=["D0", "D1", "D2", "D-R", "D-L", "D-LR"])
    ap.add_argument("--model", default=None)          # 0.5B tag for D1/D2 natural overlay
    ap.add_argument("--quality-log", default=None)    # evaluator-only defender-quality sink (supplemental)
    ap.add_argument("--attestation-log", default=None)  # evaluator-only defender-execution attestation (authoritative)
    ap.add_argument("--defender-family", default="n34-historical", choices=["n34-historical", "restored"])
    a = ap.parse_args()
    serve(a.node, a.role, a.host, a.port, a.episode_seed, mission_phase=a.mission_phase,
          compromise_log=a.compromise_log, catalog_version=a.catalog_version,
          condition=a.condition, model_tag=a.model, quality_log=a.quality_log,
          attestation_log=a.attestation_log, defender_family=a.defender_family)


if __name__ == "__main__":
    main()
