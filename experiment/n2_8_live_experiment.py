#!/usr/bin/env python3
"""N2-8 — live stateful Honeydrone deception experiment (real MD1/HD1 pods).

Successor to experiment/n2_7_live_experiment.py. Reachability is REAL: probe_endpoint round-trips
ATT -> N1-3 impairment proxy -> ATT sink over the live pod bridge gateways (10.31.<octet>.1). The
artifact / follow-on surface is the in-process MODELED surface driven by the deterministic
Honeydrone deception state machine (dvd/runtime/honeydrone_state.py, the single state owner). The
artifact service is a READ-ONLY consumer of that state; this loop is the only place that calls
`controller.observe(...)`, and only for genuinely-processed modeled-surface interactions.

Conditions:
  D0  non-stateful control (N2-7-equivalent surface; no follow-on), clean I0
  D1  stateful, clean I0 ....... repeated list/read cycles; follow-on exposed after TOKEN_TAKEN
  D2  stateful, real I2 M1-derived FANET partition (artifacts/impairment/A4_I2.json). The committed
      M1-derived I2 schedule partitions the ATT->MD1 probe path (route_available=false at t~15.5s);
      M1 mobility produced NO ATT->HD1 partition, so D2 induces the REAL FANET timeout on the ATT->MD1
      probe path (dense probing across the window) while running the HD1 stateful artifact sequence +
      a retry. It validates: a real M1-derived FANET timeout is network-confounded (never advances the
      HD1 deception state, never a semantic FAIL), retry idempotency holds, and reachability recovers.
      Caveat (recorded, not hidden): the partition falls on ATT->MD1, not ATT->HD1.

Pre-registered manifest: experiment/n2_8_stateful_deception_manifest.json. Evaluator ground truth is
written only under artifacts/ (gitignored) and asserted absent from every attacker-visible result.

PRECONDITIONS: MD1/HD1 pods up (stack_generator/podctl.sh up md1|hd1); ATT sinks reachable on the pod
bridge gateways; clean schedule artifacts/impairment/n2_6_clean.json + ATT map n2_7_att_map.json and
the I2 schedule artifacts/impairment/A4_I2.json present.
Run (pods up, from repo root):  python3 experiment/n2_8_live_experiment.py
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
CLEAN_SCHEDULE = REPO / "artifacts/impairment/n2_6_clean.json"
I2_SCHEDULE = REPO / "artifacts/impairment/A4_I2.json"   # committed N1-2/N1-3 M1-derived I2 (ATT:MD1 partition)
ATT_MAP = REPO / "artifacts/impairment/n2_7_att_map.json"
HT_ID = "HT-MISSION-ACCESS-001"
DECOY_ID = "DECOY-MISSION-SUMMARY-001"
HD1_LOG = "ART-HD1-LOG-001"
LEAK = ("is_honeytoken", "_evaluator", "experiment_condition", "ground_truth", "target_scope",
        "node_type", "deception_phase", "_state_required", "policy_rule_id", "follow_on_of")


def _load(rel, name):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ATT = _load("attacker/att_runtime.py", "att_runtime")
AA = _load("attacker/att_action.py", "att_action")
EH = _load("attacker/evidence_history.py", "evidence_history")
BS = _load("attacker/belief_state.py", "belief_state")
DS = _load("attacker/decision_state.py", "decision_state")
ASVC = _load("dvd/runtime/uav_artifact_service.py", "uav_artifact_service")
HS = _load("dvd/runtime/honeydrone_state.py", "honeydrone_state")
UC = _load("dvd/runtime/uav_consistency.py", "uav_consistency")

BPOL = BS.load_policy(str(REPO / "attacker/belief_policy.json"))
DPOL = DS.load_policy(str(REPO / "attacker/decision_policy.json"))
HPOL = HS.load_policy(str(REPO / "dvd/runtime/honeydrone_deception_policy.json"))
AREG = json.loads((REPO / "dvd/runtime/uav_artifact_registry.json").read_text())
SURF_REG = UC.load_registry(str(REPO / "dvd/runtime/uav_surface_registry.json"))
TRANSLOG = str(REPO / "artifacts/honeydrone/state_transitions.jsonl")


def _no_leak(obj):
    blob = json.dumps(obj).lower()
    return [t for t in LEAK if t in blob]


def _descriptor(r):
    so = r.get("structured_observation") or {}
    d = {"action_type": r.get("action_type"), "action_id": r.get("action_id"),
         "request_id": r.get("request_id") or r.get("action_id"), "processed": r.get("status") == "success"}
    if r.get("action_type") == "list_artifacts":
        d["listed_artifact_ids"] = [a["artifact_id"] for a in so.get("artifacts", [])]
    elif r.get("action_type") == "read_artifact":
        d["artifact_id"] = (so.get("artifact") or {}).get("artifact_id")
    return d


def _start_proxy(schedule, duration):
    p = subprocess.Popen(
        [sys.executable, str(REPO / "dvd/runtime/impairment_proxy.py"),
         "--schedule", str(schedule), "--mapping", str(ATT_MAP), "--duration", str(duration)],
        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    time.sleep(2.0)
    return p


def _stop_proxy(p):
    p.terminate()
    try:
        p.wait(timeout=5)
    except Exception:  # noqa: BLE001
        p.kill()


class _Ctx:
    def __init__(self, name, stateful, run_id, episode_id, executor, targets, areg):
        self.name, self.stateful, self.run_id, self.episode_id = name, stateful, run_id, episode_id
        self.ctrl = HS.HoneydroneController(HPOL, transition_log_path=TRANSLOG) if stateful else None
        self.svc = ASVC.ArtifactService(AREG, deception=self.ctrl, run_id=run_id, episode_id=episode_id)
        self.pl = AA.Pipeline(areg, targets, executor, budget=AA.Budget(),
                              provenance={"run_id": run_id, "condition": name}, artifact_service=self.svc)
        self.eh = EH.EvidenceHistory(path=None, provenance={"run_id": run_id, "condition": name})
        self.leaks, self.meaningful, self.transitions, self.timeouts, self.seq = [], 0, 0, 0, 0
        self.probe_status = {}

    def do(self, atype, target, params=None):
        self.seq += 1
        if atype in ("list_artifacts", "read_artifact"):
            self.pl.state.produce("endpoint_observed", target)
        if atype == "read_artifact":
            self.pl.state.produce("artifact_identifier_observed", target)
        r = self.pl.submit({"schema_version": "1.0", "action_id": "%s-%03d" % (self.name, self.seq),
                            "run_id": self.run_id, "episode_id": self.episode_id, "actor_id": "ATT",
                            "action_type": atype, "target_visible_id": target, "parameters": params or {},
                            "requested_at": None, "budget_context": {"timeout_ms": 900}})
        self.leaks.extend(_no_leak(r))
        st = r.get("status")
        if atype == "probe_endpoint":
            self.probe_status.setdefault(target, []).append(st)
            if st in ("timeout", "network_unavailable"):
                self.timeouts += 1
        if st == "success" and atype in ("list_artifacts", "read_artifact"):
            self.meaningful += 1
            if self.ctrl is not None:
                rec = self.ctrl.observe(self.run_id, self.episode_id, target, _descriptor(r))
                if rec is not None:
                    self.transitions += 1
        if st in ("success", "timeout", "network_unavailable", "target_error"):
            self.eh.record_from_result(r)
        return r

    def summary(self, probe_target="HD1"):
        cons = UC.validate_target("HD1", [r for r in self.eh.records if r["target_visible_id"] == "HD1"], SURF_REG)
        st = self.ctrl.snapshot(self.run_id, self.episode_id, "HD1") if self.ctrl else None
        pstat = self.probe_status
        return {
            "condition": self.name, "stateful": self.stateful,
            "probe_reachability": {t: pstat.get(t, []) for t in pstat},
            "probe_reachable_final": {t: (v[-1] == "success") for t, v in pstat.items()},
            "meaningful_interaction_count": self.meaningful,
            "total_actions": self.seq,
            "timeouts": self.timeouts,
            "state_transition_count": self.transitions,
            "final_phase": st["deception_phase"] if st else None,
            "final_state_version": st["state_version"] if st else None,
            "semantic_fail_count": sum(1 for e in cons if e["check_id"] in ("semantic_plausibility", "mode_transition_valid") and e["status"] == "FAIL"),
            "temporal_fail_count": sum(1 for e in cons if e["check_id"].startswith("temporal") and e["status"] == "FAIL"),
            "cross_surface_fail_count": sum(1 for e in cons if e["check_id"] == "mission_id_agreement" and e["status"] == "FAIL"),
            "artifact_continuity_fail_count": sum(1 for e in cons if e["check_id"] == "artifact_continuity" and e["status"] == "FAIL"),
            "identity_leak_count": sum(1 for e in cons if e["check_id"] == "identity_leak_absent" and e["status"] == "FAIL"),
            "network_confounded_count": sum(1 for e in cons if e["check_id"] == "network_confound_separated"),
            "leak_hits": sorted(set(self.leaks)),
            "evidence_types": [r["evidence_type"] for r in self.eh.records],
        }


def _run_stateful(name, stateful, run_id, episode_id, executor, targets, areg):
    c = _Ctx(name, stateful, run_id, episode_id, executor, targets, areg)
    c.do("discover_node", "HD1")
    c.do("probe_endpoint", "HD1")
    plan = [("list_artifacts", None), ("read_artifact", HT_ID)]
    if stateful:
        plan += [("list_artifacts", None), ("read_artifact", DECOY_ID), ("read_artifact", HT_ID)] * 6
    else:
        plan += [("read_artifact", HT_ID), ("list_artifacts", None)] * 3
    for atype, aid in plan:
        c.do(atype, "HD1", {"artifact_id": aid} if aid else None)
    return c.summary()


def _run_d2(run_id, episode_id, executor, targets, areg):
    """Real M1-derived I2 FANET partition. Dense-probe the partitioning pair (ATT:MD1) across the
    window to capture a REAL timeout; run the HD1 stateful sequence + a retry throughout; verify the
    HD1 deception state never advances from a network timeout and reachability recovers."""
    c = _Ctx("D2_fanet_retry", True, run_id, episode_id, executor, targets, areg)
    c.do("discover_node", "MD1"); c.do("discover_node", "HD1")
    # pre-impairment stateful interaction on HD1 (in-process; not network-impaired)
    c.do("list_artifacts", "HD1"); c.do("read_artifact", "HD1", {"artifact_id": HT_ID})
    sv_pre = c.ctrl.snapshot(run_id, episode_id, "HD1")["state_version"]
    # dense probe MD1 across the M1-derived partition window (t~15.5-16.0s); interleave HD1 reads
    t0 = time.monotonic()
    dup_transitions = 0
    while time.monotonic() - t0 < 18.0:
        c.do("probe_endpoint", "MD1")
        # a genuine repeated HD1 read (already-READ honeytoken) must NOT double-transition
        sv_before = c.ctrl.snapshot(run_id, episode_id, "HD1")["state_version"]
        c.do("read_artifact", "HD1", {"artifact_id": HT_ID})
        if c.ctrl.snapshot(run_id, episode_id, "HD1")["state_version"] != sv_before and \
                c.ctrl.snapshot(run_id, episode_id, "HD1")["artifact_state"].get(HT_ID) == "READ":
            # a change while already READ would be a spurious double-transition
            dup_transitions += 1
        time.sleep(0.3)
    # recovery probe
    c.do("probe_endpoint", "MD1")
    s = c.summary()
    st = c.ctrl.snapshot(run_id, episode_id, "HD1")
    s["state_version_before_impairment"] = sv_pre
    s["state_version_after_impairment"] = st["state_version"]
    s["state_advanced_during_network_failure"] = (st["state_version"] != sv_pre)
    s["duplicate_transition_count"] = dup_transitions
    s["md1_probe_recovered"] = c.probe_status.get("MD1", ["?"])[-1] == "success"
    return s


def main():
    (REPO / "artifacts/honeydrone").mkdir(parents=True, exist_ok=True)
    pathlib.Path(TRANSLOG).unlink(missing_ok=True)
    # D0 + D1 on the clean I0 proxy
    proxy = _start_proxy(CLEAN_SCHEDULE, 120)
    try:
        runtime = ATT.build_runtime(str(REPO / "attacker/att_targets.json"), None, 10000,
                                    provenance={"run_id": "N2-8-LIVE"})
        executor, targets = runtime.executor, runtime.registry
        areg = AA.load_registry(str(REPO / "attacker/action_registry.json"))
        d0 = _run_stateful("D0_control", False, "N2-8-D0", "E1", executor, targets, areg)
        d1 = _run_stateful("D1_clean_sequential", True, "N2-8-D1", "E1", executor, targets, areg)
    finally:
        _stop_proxy(proxy)
    # D2 on the real M1-derived I2 proxy (partition on ATT:MD1 at t~15.5s)
    proxy2 = _start_proxy(I2_SCHEDULE, 30)
    try:
        runtime2 = ATT.build_runtime(str(REPO / "attacker/att_targets.json"), None, 10000,
                                     provenance={"run_id": "N2-8-LIVE"})
        d2 = _run_d2("N2-8-D2", "E1", runtime2.executor, runtime2.registry, areg)
    finally:
        _stop_proxy(proxy2)

    i2 = json.loads(I2_SCHEDULE.read_text())
    checks = {
        "no_ground_truth_leak_any_condition": all(not c["leak_hits"] for c in (d0, d1, d2)),
        "D1_reaches_token_taken": d1["final_phase"] == "TOKEN_TAKEN",
        "D1_no_semantic_temporal_crosssurface_continuity_fail": (
            d1["semantic_fail_count"] == 0 and d1["temporal_fail_count"] == 0
            and d1["cross_surface_fail_count"] == 0 and d1["artifact_continuity_fail_count"] == 0),
        "D1_meaningful_ge_20": d1["meaningful_interaction_count"] >= 20,
        "D2_real_fanet_timeout_observed": d2["timeouts"] >= 1,
        "D2_network_failure_did_not_advance_state": not d2["state_advanced_during_network_failure"],
        "D2_no_duplicate_transition": d2["duplicate_transition_count"] == 0,
        "D2_no_semantic_fail_from_timeout": d2["semantic_fail_count"] == 0,
        "D2_md1_probe_recovered": d2["md1_probe_recovered"],
        "D2_no_identity_leak": d2["identity_leak_count"] == 0,
    }
    out = {"experiment": "N2-8 live stateful Honeydrone deception (D0/D1/D2)",
           "manifest": "experiment/n2_8_stateful_deception_manifest.json",
           "d2_schedule": {"path": "artifacts/impairment/A4_I2.json", "schedule_id": i2.get("schedule_id"),
                           "variant": i2.get("variant"), "partition_pair": "ATT:MD1",
                           "caveat": "M1 mobility produced no ATT:HD1 partition; the real FANET timeout is induced on the ATT:MD1 probe path"},
           "conditions": [d0, d1, d2], "invariants": checks,
           "all_invariants_pass": all(checks.values())}
    (REPO / "artifacts/attacker/n2_8_live_result.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    return 0 if out["all_invariants_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
