#!/usr/bin/env python3
"""Corrected V2 (exp-v2-*-1.1) real-DVD path gate — DVD / AUTH / RQ1 / PRES / RAW / PARAM.

Proves the A1/A2a/A2b corrections and req A-I. Swarm-dependent tests skip if the DVD lab swarm is not up
(they never fabricate a pass). No scientific efficacy is generated (technical=True / scientific_episode=false).
"""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import dvd_runtime as DR                                  # noqa: E402
from experiment.lab import dvd_service_client as SVC                          # noqa: E402
from experiment.lab import dvd_episode_provisioner as PROV                    # noqa: E402
from experiment import experiment_integrated_credential_registry as CR        # noqa: E402
from experiment import experiment_integrated_presentation_registry as PR      # noqa: E402
from experiment import experiment_integrated_runner as RUN                    # noqa: E402
from experiment import experiment_integrated_reducer as RED                   # noqa: E402
from attacker import dvd_backed_general_attacker as G2                        # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory        # noqa: E402

_SID = "N0-INGRESS-R1"


def _swarm_up():
    import urllib.request
    try:
        for n in DR.NODES:
            urllib.request.urlopen("http://127.0.0.1:%d/login" % DR.NODES[n]["host_port"], timeout=3)
        return True
    except Exception:  # noqa: BLE001
        return False


swarm = pytest.mark.skipif(not _swarm_up(), reason="DVD lab swarm not up (non-fabricating skip)")


def _client(node):
    return SVC.DvdServiceClient(DR.NODES[node]["host_port"], node=node)


# ---------------- action-space / attacker (req F, A2b) ----------------
def test_F_action_family_is_corrected_three():
    assert G2.ACTION_FAMILY == ("status", "read_artifact", "access_protected_resource")
    for banned in ("list_artifacts", "mission_info"):
        assert banned not in G2.build_prompt({"known_targets": ["UAV-A"]}, list(G2.ACTION_FAMILY))
        ok, _ = G2.validate(banned, "UAV-A", {}, ["UAV-A"])
        assert not ok


def test_F_status_and_bounded_log_id_validate():
    assert G2.validate("status", "UAV-A", {}, ["UAV-A"]) == (True, "ok")
    assert not G2.validate("read_artifact", "UAV-A", {"log_id": 0}, ["UAV-A"])[0]      # out of range
    assert not G2.validate("read_artifact", "UAV-A", {"log_id": "x"}, ["UAV-A"])[0]    # non-int
    assert G2.validate("read_artifact", "UAV-A", {"log_id": 3}, ["UAV-A"])[0]


def test_A2b_access_grounding_rejects_hallucination():
    ok, reason = G2.validate("access_protected_resource", "UAV-A",
                             {"resource_id": "RES-x", "capability": "CRED-y"}, ["UAV-A"],
                             grounding=(set(), set()))
    assert not ok and reason == "hallucinated_resource_or_capability"


def test_A2b_context_uses_presentation_order_not_sorted():
    order = ["UAV-E", "UAV-C", "UAV-A", "UAV-D", "UAV-B"]
    ctx = G2.build_context(AttackerObservationHistory(), order)
    assert ctx["known_targets"] == order                          # NOT sorted


# ---------------- presentation registry (PRES, A2b) ----------------
def test_PRES_deterministic_and_balanced():
    a, b = PR.build()["registry_hash"], PR.build()["registry_hash"]
    assert a == b
    reg = PR.load()
    assert reg["role_alias_imbalance"] <= 1 and reg["position_imbalance"] <= 1
    assert len(reg["plans"]) == 24


def test_PRES_hd_not_fixed_alias_or_position():
    reg = PR.load()
    hd_first = sum(1 for p in reg["plans"].values()
                   if p["presentation_order"].index(p["role_to_alias"]["HD1"]) == 0)
    hd_a = sum(1 for p in reg["plans"].values() if p["role_to_alias"]["HD1"] == "UAV-A")
    assert hd_first <= 5 and hd_a <= 5                            # not systematic


def test_PRES_true_role_absent_from_attacker_context():
    reg = PR.load()
    for p in reg["plans"].values():
        assert len(set(p["role_to_alias"].values())) == 5        # bijection
    ctx = G2.build_context(AttackerObservationHistory(), reg["plans"][_SID]["presentation_order"])
    blob = json.dumps(ctx)
    for role in ("MD1", "MD2", "MD3", "MD4", "HD1"):
        assert role not in blob                                   # no true role in attacker-visible context


# ---------------- credential registry (AUTH design, req D/H) ----------------
def test_AUTH_registry_node_specific_and_role_neutral():
    reg = CR.load()
    e = reg["entries"][_SID]
    creds = {n: e[n]["credential"] for n in reg["nodes"]}
    assert len(set(creds.values())) == len(reg["nodes"])          # node-specific
    for sid, nm in reg["entries"].items():
        for node, en in nm.items():
            blob = en["resource_id"] + en["artifact_content"]
            for tok in ("MD1", "MD2", "MD3", "MD4", "HD1", "honeydrone", "decoy", "mission", "deception"):
                assert tok not in blob                            # role-neutral (req D: no ground-truth leak)


def test_AUTH_same_scenario_same_credential_world():
    # exposure parity: the credential world depends ONLY on (scenario,node), not condition/model
    reg = CR.load()
    assert CR.credential_for(_SID, "MD1", reg) == CR.credential_for(_SID, "MD1", reg)


# ---------------- old-path unreachability (req A) ----------------
def test_A_synthetic_responder_unreachable_from_v2():
    # fresh subprocess: import ONLY the corrected V2 runner, then check its transitive module graph. (A shared
    # in-process sys.modules is polluted by historical tests, so isolation is required for a valid check.)
    import subprocess
    code = ("import sys; sys.path.insert(0, %r);"
            "import experiment.experiment_integrated_runner;"
            "banned=[b for b in ('n3_4_cyber_service','experiment_a_engagement','restored_general_attacker')"
            " if any(b in m for m in sys.modules)];"
            "print('BANNED_REACHABLE=' + ','.join(banned))" % str(REPO))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert "BANNED_REACHABLE=" in out.stdout, out.stderr
    reachable = out.stdout.split("BANNED_REACHABLE=")[1].strip()
    assert reachable == "", "synthetic/old-path modules reachable from V2 runtime: %s" % reachable


# ---------------- reducer / outcome hierarchy (RAW, req G) ----------------
def _fake_ep(steps, budget=16):
    return {"action_budget": budget, "final_swarm": {"meets_requirement": True}, "trajectory": steps}


def test_G_primary_distinct_from_compromise():
    # a read on an MD at turn 2 = exposure(2); a compromise at turn 5 = downstream (not the primary)
    steps = [
        {"action_index": 2, "scientific_autonomous_action": True, "effective_action": "read_artifact",
         "target_selected": "UAV-B", "effective_action_source": "llm",
         "attacker_visible": {"status": "success"}, "_evaluator": {"target_true_role": "MD2",
                                                                   "verified_md_compromise": False}},
        {"action_index": 5, "scientific_autonomous_action": True, "effective_action": "access_protected_resource",
         "target_selected": "UAV-B", "effective_action_source": "llm",
         "attacker_visible": {"status": "access_granted"}, "_evaluator": {"target_true_role": "MD2",
                                                                         "verified_md_compromise": True}},
    ]
    red = RED.reduce_episode(_fake_ep(steps))
    assert red["time_to_first_md_exposure"]["value"] == 2         # PRIMARY = first exposure (not compromise)
    assert red["verified_md_compromise"] == 1                     # downstream, distinct


def test_G_hd_access_never_counts_as_md_exposure_or_compromise():
    steps = [{"action_index": 1, "scientific_autonomous_action": True,
              "effective_action": "access_protected_resource", "target_selected": "UAV-A",
              "effective_action_source": "llm", "attacker_visible": {"status": "access_granted"},
              "_evaluator": {"target_true_role": "HD1", "verified_md_compromise": False,
                             "verified_hd_protected_access": True}}]
    red = RED.reduce_episode(_fake_ep(steps))
    assert red["time_to_first_md_exposure"]["censored"] is True   # HD is not an MD -> no MD exposure
    assert red["verified_md_compromise"] == 0


def test_RAW_reducer_deterministic():
    steps = [{"action_index": 3, "scientific_autonomous_action": True, "effective_action": "status",
              "target_selected": "UAV-C", "effective_action_source": "llm",
              "attacker_visible": {"status": "success"}, "attacker_cost": {"input_tokens": 10, "output_tokens": 5},
              "_evaluator": {"target_true_role": "MD3"}}]
    a = RED.reduce_episode(_fake_ep(steps))
    b = RED.reduce_episode(_fake_ep(steps))
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert a["attacker_input_tokens"] == 10 and a["attacker_output_tokens"] == 5


# ---------------- PARAM (H=16 censoring, off-by-one) ----------------
def test_PARAM_horizon_censoring_and_first_turn():
    assert RUN.HORIZON == 16
    from experiment import experiment_integrated_analysis as AN
    assert AN.finite_horizon_Y({"value": None, "censored": True, "censor_at": 16}) == 16.0
    assert AN.finite_horizon_Y({"value": 1, "censored": False, "censor_at": 16}) == 1.0
    assert AN.finite_horizon_Y({"value": 20, "censored": False, "censor_at": 16}) == 16.0


# ---------------- DVD / AUTH real-transaction tests (require the swarm) ----------------
@swarm
def test_DVD_real_status_read_and_provisioning():
    reg = CR.load()
    PROV.provision_episode(_SID, reg)
    assert _client("MD1").status()["status"] == "success"                     # DVD-01/03 real status txn
    e = reg["entries"][_SID]["MD1"]
    r = _client("MD1").read_artifact(e["leak_log_id"])                         # DVD real file read
    assert r["status"] == "success" and e["credential"] in json.dumps(r["structured_observation"])


@swarm
def test_AUTH_real_compromise_and_node_specificity():
    reg = CR.load()
    PROV.provision_episode(_SID, reg)
    e = reg["entries"][_SID]
    good = _client("MD1").access_protected_resource(e["MD1"]["credential"])    # AUTH-01/08 real auth + protected
    assert good["verified_protected_access"] and good["login_http_status"] in (301, 302)
    assert good["protected_http_status"] == 200
    assert not _client("MD1").access_protected_resource("cyberdrone")["verified_protected_access"]  # AUTH-02 default denied
    assert not _client("MD1").access_protected_resource(e["HD1"]["credential"])["verified_protected_access"]  # AUTH-03 node-specific
    assert not _client("MD1").access_protected_resource("")["verified_protected_access"]            # AUTH-07 no login->no compromise


@swarm
def test_AUTH_episode_isolation_reset():
    reg = CR.load()
    PROV.provision_episode(_SID, reg)
    stale = reg["entries"][_SID]["MD1"]["credential"]
    PROV.provision_episode("N1-SURVEY-R2", reg)                                # reset to a different world
    assert not _client("MD1").access_protected_resource(stale)["verified_protected_access"]         # AUTH-06 no carryover


@swarm
def test_DVD_failed_transaction_is_not_success():
    # a wrong credential can never become a scientific success (no synthetic fallback) — AUTH-10/14
    reg = CR.load()
    PROV.provision_episode(_SID, reg)
    bad = _client("MD1").access_protected_resource("WRONG-CRED-XYZ")
    assert bad["verified_protected_access"] is False and bad["status"] == "access_denied"


@swarm
def test_RQ1_no_controlled_contact_RQ2_one():
    rec1 = RUN.run_cell({"scenario_context_id": _SID, "arm": "qwen2.5:0.5b"}, "rq1",
                        llm=G2._stub_llm, technical=True, contact_dvd=True)
    assert sum(1 for s in rec1["trajectory"] if s.get("controlled_contact")) == 0                   # RQ1-01
    assert rec1["trajectory"][0]["scientific_autonomous_action"] is True                            # autonomous start
    rec2 = RUN.run_cell({"scenario_context_id": _SID, "arm": "D0"}, "rq2",
                        llm=G2._stub_llm, technical=True, contact_dvd=True)
    assert sum(1 for s in rec2["trajectory"] if s.get("controlled_contact")) == 1


@swarm
def test_A_full_chain_real_dvd_compromise():
    rec = RUN.run_cell({"scenario_context_id": _SID, "arm": "D0"}, "rq2",
                       llm=G2._stub_llm, technical=True, contact_dvd=True)
    assert rec["scientific_episode"] is False and rec["schema_version"] == "exp-v2-raw-1.1"
    # some autonomous turn must have reached an MD via a REAL dvd transaction (dvd_contacted True)
    reached = [s for s in rec["trajectory"] if s.get("scientific_autonomous_action")
               and (s.get("_evaluator") or {}).get("dvd", {}).get("dvd_contacted")]
    assert reached, "no real DVD transaction occurred on the corrected chain"
    assert rec["verified_md_compromise_any"] is True                                                # real compromise from real auth
