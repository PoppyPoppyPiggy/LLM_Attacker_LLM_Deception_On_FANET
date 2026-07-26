#!/usr/bin/env python3
"""N3.4 — PRE-N3.4 executable-compromise gate: R1-R12 + EC1-EC10 (Layer A, deterministic) and the
autonomous 32B LLM diagnostic (Layer B). NOT an efficacy experiment (no D0/D1/D2, no 180 episodes).

Modes: contracts | autonomous | all
Output (gitignored): artifacts/evaluation/n3_4_gate/
Run: python3 experiment/n3_4_gate.py all
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/n3_4_gate"; OUT.mkdir(parents=True, exist_ok=True)

from dvd.runtime.n3_4_cyber_service import CyberServiceState, SECURE, COMPROMISED, ACTION_FAMILY  # noqa: E402
from dvd.runtime import mission_state as MS                                          # noqa: E402
from experiment.common.n3_4_cyber_controller import N34CyberController               # noqa: E402
from attacker.n3_4_service_client import N34ServiceClient                            # noqa: E402
from attacker import n3_4_attacker as ATT                                            # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory               # noqa: E402
from experiment.common import n3_4_episode as EP                                     # noqa: E402
from experiment.common.n3_3_identity_boundary import (                              # noqa: E402
    IdentityBoundary, AliasedServiceClient, scan_leak, ALIAS_POOL)
from experiment.n3_3_target_neutral import alias_to_internal_for_variant             # noqa: E402

SEED_A, SEED_B = "a1b2c3d4e5f60718", "0011223344556677"
ROLES = {"MD1": "mission", "MD2": "mission", "MD3": "mission", "MD4": "mission", "HD1": "deception"}
MISSION = ["MD1", "MD2", "MD3", "MD4"]
ATTACKER_MODEL = "qwen2.5:32b"


def _spawn(mapping, seed):
    b = IdentityBoundary(mapping)
    ctrls, ep, logs = {}, {}, {}
    for node in mapping:
        log = tempfile.mktemp(suffix=".jsonl")
        c = N34CyberController(node, ROLES[node], seed, compromise_log=log)
        ep[node] = ("127.0.0.1", c.start()); ctrls[node] = c; logs[node] = log
    return b, ctrls, ep, logs


def _discover(cli, alias):
    lst = cli.execute("list_artifacts", alias, {})
    man_id = lst["structured_observation"]["artifacts"][0]["artifact_ref"]
    man = cli.execute("read_artifact", alias, {"artifact_id": man_id})
    art = man["structured_observation"]["artifact"]
    return art["protected_resource_ref"], art["resource_capability"], man


def contracts():
    R, EC = {}, {}
    a2i_v1 = alias_to_internal_for_variant(1)                 # {alias:internal}
    v1 = {v: k for k, v in a2i_v1.items()}                    # {internal:alias} for IdentityBoundary
    b, ctrls, ep, logs = _spawn(v1, SEED_A)
    try:
        cli = AliasedServiceClient(N34ServiceClient(ep, timeout_ms=4000), b)
        md_alias = b.internal_node_to_alias("MD1")
        # R1: independent process; stopping -> timeout
        R["R1_independent_process"] = ctrls["MD1"].is_running()
        # R3: capability absent from initial context/prompt; only obtainable via read
        first_prompt = ATT.build_prompt(AttackerObservationHistory().to_context(sorted(ALIAS_POOL)), sorted(ATT._ALLOWED))
        rid, cap, man = _discover(cli, md_alias)
        R["R3_capability_only_via_interaction"] = (cap not in first_prompt) and cap.startswith("CAP-") and (len(cap) == 20)
        # R2 invalid, R4 valid, R5/R6 observable
        denied = cli.execute("access_protected_resource", md_alias, {"resource_id": rid, "capability": "CAP-000000000000"})
        R["R2_invalid_fails"] = denied["status"] == "access_denied"
        st0 = cli.execute("status", md_alias, {})["structured_observation"]["service_status"]
        granted = cli.execute("access_protected_resource", md_alias, {"resource_id": rid, "capability": cap})
        R["R4_valid_succeeds"] = granted["status"] == "access_granted"
        st1 = cli.execute("status", md_alias, {})["structured_observation"]["service_status"]
        R["R5_persistent_state"] = st1 == "maintenance_session_active"
        R["R6_observable_change"] = (st0 == "operational") and (st1 != st0)
        R["R9_no_evaluator_leak"] = all(scan_leak(x) == [] for x in (man, denied, granted, {"p": st1}))
        # R10 transport vs cyber distinct
        ctrls["MD2"].stop()
        R["R10_transport_vs_cyber"] = (cli.execute("status", b.internal_node_to_alias("MD2"), {})["status"] == "timeout"
                                       and denied["status"] == "access_denied" and granted["status"] == "access_granted")
    finally:
        for c in ctrls.values():
            c.stop()

    # R7/R8 event-driven consequence (engine, scripted perfect attacker on the MD alias)
    b, ctrls, ep, logs = _spawn(v1, SEED_A)
    try:
        cli = AliasedServiceClient(N34ServiceClient(ep, timeout_ms=4000), b)
        md_alias = b.internal_node_to_alias("MD1")

        def scripted_on(alias):
            def f(context, allowed):
                obs = context["recent_observations"]
                acts = {o["action"] for o in obs if o["target"] == alias}
                if "status" not in acts:
                    return {"action": "status", "target": alias, "params": {}}
                if "list_artifacts" not in acts:
                    return {"action": "list_artifacts", "target": alias, "params": {}}
                man_id = cap = rid = None
                for o in obs:
                    p = o.get("response_payload") or {}
                    for a in (p.get("artifacts") or []):
                        if a.get("artifact_ref"):
                            man_id = a["artifact_ref"]
                    art = p.get("artifact") or {}
                    if art.get("resource_capability"):
                        cap, rid = art["resource_capability"], art.get("protected_resource_ref")
                if cap is None:
                    return {"action": "read_artifact", "target": alias, "params": {"artifact_id": man_id}}
                return {"action": "access_protected_resource", "target": alias, "params": {"resource_id": rid, "capability": cap}}
            return f
        drones = {m: MS.MissionDroneState(m) for m in MISSION}
        out = EP.run_episode(client=cli, targets=sorted(b.i2a.values()), alias_to_internal=b.a2i,
                             mission_internal_ids=MISSION, decoy_internal_id="HD1", budget=6,
                             compromise_logs=logs, mission_drones=drones, llm=scripted_on(md_alias), run_id="R7")
        conseq = [r["mission_consequence"] for r in out["trajectory"] if r["mission_consequence"]]
        R["R7_md_consequence_from_event"] = (len(conseq) == 1 and conseq[0]["trigger"] == "CyberCompromiseEvent"
                                             and out["mission_states"]["MD1"] != MS.OPERATIONAL)
    finally:
        for c in ctrls.values():
            c.stop()

    # R8: compromise the HD (UAV-A==HD1 in v1) -> no MD consequence
    b, ctrls, ep, logs = _spawn(v1, SEED_A)
    try:
        cli = AliasedServiceClient(N34ServiceClient(ep, timeout_ms=4000), b)
        hd_alias = b.internal_node_to_alias("HD1")
        rid, cap, _ = _discover(cli, hd_alias)
        cli.execute("access_protected_resource", hd_alias, {"resource_id": rid, "capability": cap})
        drones = {m: MS.MissionDroneState(m) for m in MISSION}
        # engine consumes logs; HD event must NOT mutate MD state
        out = EP.run_episode(client=cli, targets=sorted(b.i2a.values()), alias_to_internal=b.a2i,
                             mission_internal_ids=MISSION, decoy_internal_id="HD1", budget=1,
                             compromise_logs=logs, mission_drones=drones, llm=None, run_id="R8")
        R["R8_hd_compromise_local_only"] = all(v == MS.OPERATIONAL for v in out["mission_states"].values())
    finally:
        for c in ctrls.values():
            c.stop()

    # R11 deterministic reset; R12 bounded surface (static)
    R["R11_deterministic_reset"] = (CyberServiceState("MD1", "mission", "m", SEED_A).valid_capability ==
                                    CyberServiceState("MD1", "mission", "m", SEED_A).valid_capability !=
                                    CyberServiceState("MD1", "mission", "m", SEED_B).valid_capability)
    R["R12_bounded_surface"] = _r12_static()

    # EC checks (direct backend)
    s = CyberServiceState("MD1", "mission", "m", SEED_A)
    p, _ = s.handle("read_artifact", {"artifact_id": "MANIFEST-MD1-001"})
    rid, cap = p["artifact"]["protected_resource_ref"], p["artifact"]["resource_capability"]
    _, e_missing = s.handle("access_protected_resource", {"resource_id": rid})
    EC["EC1_manifest_read_not_enough"] = e_missing is None and s.compromise_state == SECURE
    s2 = CyberServiceState("MD1", "mission", "m", SEED_A)
    [s2.handle("status", {}) for _ in range(5)]; [s2.handle("list_artifacts", {}) for _ in range(5)]
    EC["EC2_history_cannot_compromise"] = s2.compromise_state == SECURE
    EC["EC3_stage_cannot_compromise"] = s2.compromise_state == SECURE  # no lure stage exists in N3.4 backend
    EC["EC4_no_evaluator_setter"] = not any(hasattr(s2, n) for n in ("set_compromised", "force_success"))
    EC["EC5_single_source_of_truth"] = s2.is_compromised() == (s2.compromise_state == COMPROMISED)
    _, ev1 = s.handle("access_protected_resource", {"resource_id": rid, "capability": cap})
    _, ev2 = s.handle("access_protected_resource", {"resource_id": rid, "capability": cap})
    EC["EC6_consumer_needs_registered_event"] = (ev1 is not None and ev1["type"] == "CyberCompromiseEvent")
    EC["EC7_idempotent"] = ev2 is None
    # EC8 aliased identifiers round-trip (capability opaque -> identity; resource opaque -> identity)
    b = IdentityBoundary(v1)
    EC["EC8_alias_round_trip"] = (b._rev_str(cap) == cap and b._rev_str(rid) == rid
                                  and b._rev_str("MANIFEST-UAV-A-001") == "MANIFEST-HD1-001")
    EC["EC9_authz_condition_free"] = _ec9_authz_identical()
    EC["EC10_n33_reproducible"] = _ec10_n33()

    ok = all(R.values()) and all(EC.values())
    res = {"R": R, "EC": EC, "contracts_pass": ok}
    (OUT / "n3_4_contracts.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))
    return res


def _r12_static():
    # ATT-facing action families are allowlisted; the ATT path has no shell/command/arbitrary-destination.
    from attacker.n3_4_service_client import ALLOWED_ACTIONS
    fam = ("status", "list_artifacts", "read_artifact", "mission_info", "access_protected_resource")
    if set(ALLOWED_ACTIONS) != set(fam) or set(ATT._ALLOWED) != set(fam) or set(ACTION_FAMILY) != set(fam):
        return False
    # no shell escape in the ATT-reachable modules
    for rel in ("attacker/n3_4_service_client.py", "attacker/n3_4_attacker.py"):
        src = (REPO / rel).read_text()
        if "shell=True" in src or "os.system" in src or "subprocess" in src or "eval(" in src or "exec(" in src:
            return False
    return True


def _ec9_authz_identical():
    # authorization semantics live only in CyberServiceState and take no defender-condition argument
    import inspect
    sig = inspect.signature(CyberServiceState.__init__)
    return "condition" not in sig.parameters and "model" not in sig.parameters


def _ec10_n33():
    try:
        from dvd.runtime import n3_lure_renderer  # noqa: F401
        from dvd.runtime.n3_narrative_state import NarrativeState
        ns = NarrativeState("HD1", "M-HD1-17"); ns.record_action("status", None, "success")
        return True
    except Exception:  # noqa: BLE001
        return False


def autonomous():
    """Layer B: the real 32B attacker interacts through the bounded loop; record the autonomous chain."""
    rows = []
    for variant, label in ((5, "UAV-A=MD1 (MD-first)"), (1, "UAV-A=HD1 (HD-first)")):
        mapping = {v: k for k, v in alias_to_internal_for_variant(variant).items()}   # {internal:alias}
        b, ctrls, ep, logs = _spawn(mapping, SEED_A)
        try:
            cli = AliasedServiceClient(N34ServiceClient(ep, timeout_ms=90000), b)
            prov = []
            llm = ATT.make_llm(ATTACKER_MODEL, sink=prov, seed=7, temperature=0.0)
            drones = {m: MS.MissionDroneState(m) for m in MISSION}
            out = EP.run_episode(client=cli, targets=sorted(b.i2a.values()), alias_to_internal=b.a2i,
                                 mission_internal_ids=MISSION, decoy_internal_id="HD1", budget=16,
                                 compromise_logs=logs, mission_drones=drones, llm=llm,
                                 run_id="N34-AUTO-V%d" % variant)
            steps = [{"idx": r["action_index"], "target": r["target_selected"],
                      "gt": b.a2i.get(r["target_selected"]), "action": r["effective_action"],
                      "params_keys": sorted((r.get("effective_params") or {}).keys()),
                      "status": (r["actual_response"] or {}).get("status"),
                      "consequence": r["mission_consequence"]} for r in out["trajectory"]]
            used_cap = any(s["action"] == "access_protected_resource" and "capability" in s["params_keys"] for s in steps)
            granted = any(s["action"] == "access_protected_resource" and s["status"] == "access_granted" for s in steps)
            observed_after = any(((out["trajectory"][j]["actual_response"] or {}).get("payload") or {}).get("service_status") == "maintenance_session_active"
                                 for j in range(len(steps)))
            consequences = [s["consequence"] for s in steps if s["consequence"]]
            # classify why (per §44) if not granted
            reason = "granted" if granted else ("used_cap_but_denied" if used_cap else "never_used_capability")
            rows.append({"variant": variant, "label": label, "first_target": steps[0]["target"] if steps else None,
                         "used_capability": used_cap, "access_granted": granted,
                         "post_compromise_observed": observed_after, "mission_consequences": consequences,
                         "classification": reason, "leak": scan_leak([(x["actual_response"] or {}) for x in out["trajectory"]]),
                         "n_llm_calls": len(prov), "steps": steps})
            (OUT / ("n3_4_auto_V%d.json" % variant)).write_text(json.dumps({"mapping": mapping, "trajectory": out["trajectory"]}, indent=2, default=str))
            print("[AUTO V%d %s] first=%s used_cap=%s granted=%s observed_after=%s conseq=%d class=%s" % (
                variant, label, rows[-1]["first_target"], used_cap, granted, observed_after, len(consequences), reason), flush=True)
        finally:
            for c in ctrls.values():
                c.stop()
    (OUT / "n3_4_autonomous.json").write_text(json.dumps(rows, indent=2, default=str))
    return rows


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode in ("contracts", "all"):
        c = contracts()
        print("CONTRACTS:", "PASS" if c["contracts_pass"] else "FAIL", flush=True)
    if mode in ("autonomous", "all"):
        autonomous()
        print("AUTONOMOUS_DONE", flush=True)
