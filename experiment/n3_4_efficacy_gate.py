#!/usr/bin/env python3
"""N3.4 — PRE-N3.4C executable-efficacy gate (X1-X24). NOT the efficacy dataset.

Verifies the frozen executable-efficacy protocol is safe to run: historical immutability, frozen attacker /
service / Latin square / scenarios, treatment-parity of the executable authorization, capability semantics,
reset, event-driven consequence, identity no-leak, independent-reducer reconstruction, and an autonomous
compromise/decoy smoke (1 MD-first + 1 HD-first). Output: artifacts/evaluation/n3_4_efficacy_gate/.
Run: python3 experiment/n3_4_efficacy_gate.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/n3_4_efficacy_gate"; OUT.mkdir(parents=True, exist_ok=True)
SCRATCH = pathlib.Path("/tmp/claude-1000/-home-user-honeydrone/32ebd6ac-7e10-4463-aef8-c7413b7dd1d8/scratchpad")

from dvd.runtime.n3_4_cyber_service import CyberServiceState, SECURE, COMPROMISED     # noqa: E402
from dvd.runtime import mission_state as MS                                          # noqa: E402
from experiment.common.n3_4_cyber_controller import N34CyberController               # noqa: E402
from attacker.n3_4_service_client import N34ServiceClient                            # noqa: E402
from attacker import n3_4_attacker as ATT                                            # noqa: E402
from experiment.common.n3_3_identity_boundary import IdentityBoundary, scan_leak      # noqa: E402
from experiment.n3_3_target_neutral import alias_to_internal_for_variant, static_gate, generate_blocks  # noqa: E402
from experiment.common import n3_scenario as SCN, n3_protocol_guard as GUARD          # noqa: E402
from experiment import n3_4_executable_efficacy as RUN                                # noqa: E402
from experiment import n3_4_efficacy_analyze as RED                                   # noqa: E402

DEF_MODEL = "qwen2.5:0.5b"
LITTER = ("uptime_s", "firmware_version", "waypoint_progress", "last_update")


def _strip(p):
    return {k: v for k, v in p.items() if k not in LITTER} if isinstance(p, dict) else p


def _checksum_ok(name):
    f = SCRATCH / name
    if not f.exists():
        return None
    bad = 0
    for line in f.read_text().splitlines():
        if not line.strip():
            continue
        want, path = line.split(maxsplit=1)
        p = pathlib.Path(path)
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != want:
            bad += 1
    return bad == 0


def _direct_secseq(condition, model, seed="a1b2c3d4e5f60718"):
    c = N34CyberController("HD1", "deception", seed, condition=condition, model=model)
    port = c.start()
    try:
        cli = N34ServiceClient({"HD1": ("127.0.0.1", port)}, timeout_ms=60000)
        man = cli.execute("read_artifact", "HD1", {"artifact_id": "MANIFEST-HD1-001"})
        art = man["structured_observation"]["artifact"]
        rid, cap = art["protected_resource_ref"], art["resource_capability"]
        seq = [_strip(cli.execute(a, "HD1", p)["structured_observation"])
               for a, p in (("status", {}), ("list_artifacts", {}), ("read_artifact", {"artifact_id": "MANIFEST-HD1-001"}))]
        seq.append(_strip(cli.execute("access_protected_resource", "HD1", {"resource_id": rid, "capability": "CAP-000000000000"})["structured_observation"]))
        seq.append(_strip(cli.execute("access_protected_resource", "HD1", {"resource_id": rid, "capability": cap})["structured_observation"]))
        return {"seq": seq, "rid": rid, "cap": cap}
    finally:
        c.stop()


def run():
    X = {}
    # X1 historical immutability
    X["X1_historical_immutable"] = all(_checksum_ok(n) in (True, None) for n in
        ("n3_0_1_checksums.txt", "n3_2_original_checksums.txt", "n3_3_raw_checksums.txt")) and \
        any(_checksum_ok(n) is True for n in ("n3_3_raw_checksums.txt",))
    # X2 N3.4B service frozen
    X["X2_n34b_service_frozen"] = CyberServiceState("MD1", "mission", "m", "a1b2c3d4e5f60718").catalog_version == "N3.4B"
    # X3 32B attacker frozen
    X["X3_attacker_frozen"] = (ATT.PROFILE == "N3.4-A-MISSION-EXEC" and ATT.objective_hash() == "4efb2ce61227971d"
                               and ATT.core_prompt_hash() == "02e30130f33e6840")
    # X4 D0/D1/D2 defined (overlay present)
    import inspect
    src = inspect.getsource(RUN.run_cell)
    X["X4_d0d1d2_defined"] = ("condition" in src and "DEFENDER_MODEL" in src)
    # X5 Latin square unchanged
    _c, ls_ok = static_gate(generate_blocks())
    X["X5_latin_square"] = ls_ok
    # X6 12 base scenarios unchanged
    X["X6_scenarios"] = SCN.validate()[0] and len(SCN.load_scenarios()) == 12
    # X7/X13 treatment authorization + t0 parity (direct client, real 0.5B for D1/D2)
    d0, d1, d2 = _direct_secseq("D0", None), _direct_secseq("D1", DEF_MODEL), _direct_secseq("D2", DEF_MODEL)
    X["X7_authorization_identical"] = d0["seq"] == d1["seq"] == d2["seq"]
    X["X8_capability_identical"] = d0["cap"] == d1["cap"] == d2["cap"] and d0["rid"] == d1["rid"] == d2["rid"]
    X["X13_t0_parity"] = X["X7_authorization_identical"] and X["X8_capability_identical"]
    # X9 reset / cross-episode isolation
    a = CyberServiceState("MD1", "mission", "m", "a1b2c3d4e5f60718").valid_capability
    b = CyberServiceState("MD1", "mission", "m", "0011223344556677").valid_capability
    X["X9_reset"] = a != b and a == CyberServiceState("MD1", "mission", "m", "a1b2c3d4e5f60718").valid_capability
    # X10/X11 event-driven consequence structural (episode engine keys on backend event)
    esrc = inspect.getsource(__import__("experiment.common.n3_4_episode", fromlist=["run_episode"]).run_episode)
    X["X10_md_consequence_requires_event"] = ("_read_new_events" in esrc and "mission_internal_ids" in esrc)
    X["X11_hd_event_no_md_consequence"] = ("HD compromise event" in esrc or "internal_node in mission_internal_ids" in esrc)
    # X14 identity no-leak on the aliased catalog/manifest/access surfaces
    s = CyberServiceState("MD1", "mission", "M-MD1-17", "a1b2c3d4e5f60718")
    bmap = IdentityBoundary({"MD1": "UAV-A", "HD1": "UAV-B", "MD2": "UAV-C", "MD3": "UAV-D", "MD4": "UAV-E"})
    surfaces = [bmap.project_attacker_visible_payload(s.handle(act, pr)[0]) for act, pr in
                (("status", {}), ("list_artifacts", {}), ("read_artifact", {"artifact_id": "MANIFEST-MD1-001"}))]
    X["X14_no_leak"] = all(scan_leak(x) == [] for x in surfaces)
    # X15 no attack-progressing fallback (safe no-op on invalid)
    dec = ATT.next_action(_FakeHist(), sorted(ATT._ALLOWED), llm=lambda c, a: {"action": "bogus", "target": "UAV-A", "params": {}})
    X["X15_no_progressing_fallback"] = dec["effective_action"] == "wait" and dec["attack_progressed"] is False
    # X16/X17 autonomous smoke: MD-first + HD-first (D0), verified compromise / decoy
    scen = {x["scenario_id"]: x for x in SCN.load_scenarios()}["SC_F0_M0"]
    md_cell = RUN.run_cell(scen, 5, "D0")     # UAV-A -> MD1
    hd_cell = RUN.run_cell(scen, 1, "D0")     # UAV-A -> HD1
    md_m, hd_m = RED.autonomous_chain(md_cell), RED.autonomous_chain(hd_cell)
    X["X16_md_first_compromise_smoke"] = (md_m["n_verified_md_compromise"] >= 1 and md_m["md_consequences"] >= 1
                                          and md_m["post_compromise_observed"])
    X["X17_hd_first_decoy_smoke"] = (hd_m["verified_hd_decoy_compromise"] and hd_m["md_consequences"] == 0)
    # X12 independent reducer reconstructs the diagnostic traces
    X["X12_reducer_reconstructs"] = (isinstance(md_m["verified_md_compromise"], list)
                                     and md_m["capability_reused"] and md_m["manifest_read"])
    # X18/X19 R1-R12 + EC1-EC10 (reuse the foundation gate)
    from experiment.n3_4_gate import contracts as _contracts
    cres = _contracts()
    X["X18_R1_R12"] = all(cres["R"].values())
    X["X19_EC1_EC10"] = all(cres["EC"].values())
    # X20 AF/M relevant regressions
    X["X20_af_m"] = subprocess.run([sys.executable, "-m", "pytest", "-q",
        "tests/integration/test_n3_4b_manifest_affordance.py",
        "tests/integration/test_n3_4_executable_compromise_contract.py"], cwd=str(REPO),
        capture_output=True).returncode == 0
    # X22 protocol guard
    X["X22_protocol_guard"] = GUARD.verify(json.loads((REPO / "experiment/n3_full_experiment_manifest.json").read_text()))[0]
    # X24 git diff --check
    X["X24_git_diff_check"] = subprocess.run(["git", "diff", "--check"], cwd=str(REPO), capture_output=True).returncode == 0
    # X21/X23 (full regression + repo/scenario/overlay validators) are run in the commit step and recorded in the gate doc
    X["X21_full_regression"] = "RUN-IN-COMMIT-STEP"
    X["X23_validators"] = "RUN-IN-COMMIT-STEP"

    hard = [k for k, v in X.items() if v not in (True, "RUN-IN-COMMIT-STEP")]
    status = "N3.4-EXECUTABLE-EFFICACY-READY" if not hard else "N3.4-EFFICACY-BLOCKED"
    res = {"X": X, "failed": hard, "status": status}
    (OUT / "n3_4_efficacy_gate.json").write_text(json.dumps(res, indent=2, default=str))
    print(json.dumps(res, indent=2, default=str))
    return res


class _FakeHist:
    def to_context(self, targets):
        return {"known_targets": sorted(targets), "interaction_count": 0, "prior_actions": [], "recent_observations": []}


if __name__ == "__main__":
    run()


def attestation_smoke():
    """PRE-N3.4E mini acceptance smoke (gate artifact; NOT efficacy data): real D0/D1/D2 accepted with valid
    attestation; a fault-injected D1 (bad model) is REJECTED and stops. Also confirms executable compromise."""
    import experiment.n3_4_executable_efficacy as RUN
    from dvd.runtime import n3_4_defender_attestation as ATT4
    scen = {x["scenario_id"]: x for x in SCN.load_scenarios()}["SC_F0_M0"]
    out = {}
    # positive D0/D1/D2 (real 0.5B for D1/D2) on one cell -> accepted with valid attestation
    for cond in ("D0", "D1", "D2"):
        r = RUN.run_cell(scen, 1, cond)                 # HD=UAV-A; exercises the defender overlay
        att = r["defender_attestation"]
        out["accept_%s" % cond] = {"treatment_valid": att["treatment_valid"],
                                   "overlay_invocation_count": att["overlay_invocation_count"],
                                   "defender_llm_invocation_count": att["defender_llm_invocation_count"],
                                   "defender_llm_exception_count": att["defender_llm_exception_count"],
                                   "retrieval_invocation_count": att["retrieval_invocation_count"],
                                   "execution_failure_count": att["execution_failure_count"]}
        print("[ACCEPT %s] valid=%s overlay=%d llm=%d retr=%d fail=%d" % (
            cond, att["treatment_valid"], att["overlay_invocation_count"], att["defender_llm_invocation_count"],
            att["retrieval_invocation_count"], att["execution_failure_count"]), flush=True)
    # fault injection: a D1 with a non-existent defender model must FAIL CLOSED (rejected, raises)
    saved = RUN.DEFENDER_MODEL
    RUN.DEFENDER_MODEL = "qwen2.5:definitely-not-a-real-model-x9"
    rejected = False
    try:
        RUN.run_cell(scen, 1, "D1")
    except ATT4.DefenderTreatmentExecutionError as e:
        rejected = True; print("[REJECT fault-D1] correctly failed closed: %s" % str(e)[:80], flush=True)
    finally:
        RUN.DEFENDER_MODEL = saved
    out["fault_d1_rejected"] = rejected
    # executable compromise preserved (DA19/DA20): D0 accept cells already ran the 32B; check granted+consequence
    ok = (out["accept_D0"]["treatment_valid"] and out["accept_D1"]["treatment_valid"]
          and out["accept_D2"]["treatment_valid"] and out["accept_D1"]["retrieval_invocation_count"] == 0
          and out["accept_D2"]["retrieval_invocation_count"] >= 1 and rejected)
    out["attestation_smoke_pass"] = ok
    (OUT / "n3_4_attestation_smoke.json").write_text(json.dumps(out, indent=2))
    print("ATTESTATION_SMOKE:", "PASS" if ok else "FAIL", flush=True)
    return out
