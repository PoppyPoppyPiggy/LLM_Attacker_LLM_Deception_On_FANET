"""`scripts/d1_live.py` — the coordinator's gates, without a testbed.

The runner owns no policy and no executor; what it DOES own is the order, the refusals between
the steps, and the evidence. These tests pin that: it must refuse an evidence path that already
holds something, it must never name the honeydrone to the attacker, it must fail closed before
T0 rather than start an episode it cannot finish, and it must tell a failure BEFORE T0 apart
from a failure inside the episode.
"""
from __future__ import annotations

import inspect
import json
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import d1_live as dl                                         # noqa: E402
import wf_evidence as ev                                     # noqa: E402
from honeydrone.defender import policy as ds                 # noqa: E402
from honeydrone import paths as hpaths


# ------------------------------------------------------- 1. append-only evidence is enforced
def test_1_a_stage_path_that_already_holds_evidence_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(dl, "LEDGER_ROOT", tmp_path)
    run = dl.Run("d1-test")
    run.stage("00-precheck", {"a": 1})
    with pytest.raises(dl.Blocked) as e:
        # same attempt id within the same second is the collision the rule exists for
        d = tmp_path / "d1-test" / "10-precheck" / ev.attempt_id()
        d.mkdir(parents=True, exist_ok=True)
        (d / "squatter.json").write_text("{}")
        run.stage("10-precheck", {"b": 2})
    assert e.value.code == "APPEND_ONLY_EVIDENCE_COLLISION"


def test_1b_every_written_stage_is_sealed_and_verified(tmp_path, monkeypatch):
    monkeypatch.setattr(dl, "LEDGER_ROOT", tmp_path)
    run = dl.Run("d1-test")
    d = run.stage("00-precheck", {"a": 1})
    assert (d / "MANIFEST.sha256").exists()
    assert ev.verify(d)["intact"]
    assert run.stages["00-precheck"]["intact"] is True
    assert all(re.fullmatch(r"[0-9a-f]{64}", h)
               for h in run.stages["00-precheck"]["sha256"].values())


def test_1c_stage_names_are_the_ones_the_contract_asks_for():
    src = pathlib.Path(dl.__file__).read_text()
    for stage in ("00-precheck", "10-operational-baseline", "20-fanet-up", "30-defender-up",
                  "40-fanet-dry-run", "50-live-interaction", "60-provenance",
                  "70-ground-truth", "80-restoration", "90-closure"):
        assert f'"{stage}"' in src, f"{stage} is never written"


# ----------------------------------------------------------- 2. the attacker is not told
def test_2_the_runner_never_hands_the_node_name_to_the_attacker():
    """The evaluator names hd1; a1_attacker resolves it. The MODEL gets one alias."""
    src = inspect.getsource(dl.live_episode)
    assert "--authorized-target-node" in src
    assert dl.TARGET == "hd1" and dl.ALIAS == "target-01"
    # the only thing passed on the command line is the node id, which the resolver consumes
    assert "ALIAS" not in src


def test_2b_the_episode_command_is_the_frozen_attacker_unchanged():
    src = inspect.getsource(dl.live_episode)
    assert "a1_attacker.py" in src
    for forbidden in ("--max-decisions", "system", "prompt", "temperature", "seed"):
        assert forbidden not in src, f"the runner is steering the attacker via {forbidden}"


def test_2c_route_facts_separate_evaluator_target_from_attacker_alias():
    src = inspect.getsource(dl.route_facts)
    assert "target_node_evaluator_only" in src
    assert "target_alias_shown_to_attacker" in src


# ------------------------------------------------------- 3. no second implementation of
def test_3_the_runner_implements_no_policy_validator_or_executor():
    src = pathlib.Path(dl.__file__).read_text()
    for forbidden in ("def validate", "def retrieve", "def effects", "class Interceptor",
                      "generate_exact", "EngageRag", "def write_snapshot"):
        assert forbidden not in src, f"the runner re-implements {forbidden}"


def test_3b_it_calls_the_existing_entrypoints():
    src = pathlib.Path(dl.__file__).read_text()
    for entry in ("fanet-up", "fanet-down", "a1_attacker.py", "run_interceptor.py"):
        assert entry in src, f"{entry} is not the entrypoint used"


def test_3c_it_does_not_edit_the_makefile_or_add_a_second_orchestrator():
    src = pathlib.Path(dl.__file__).read_text()
    assert "Makefile" not in src
    assert src.count("def main(") == 1


# ------------------------------------------------------------ 4. defender starts on d1-simple
def test_4_the_interceptor_is_started_on_the_requested_condition():
    src = inspect.getsource(dl.defender_up)
    assert "--condition" in src
    assert "--policy-contract" not in src, "the retired contract switch is still passed"
    assert "--episode-seconds" in src
    # and it refuses if the process came up as anything else
    assert "INTERCEPTOR_STARTED_ON_THE_WRONG_CONTRACT" in src
    assert "INTERCEPTOR_STARTED_ON_THE_WRONG_CONDITION" in src


def test_4b_the_previous_episodes_events_are_archived_not_deleted():
    src = inspect.getsource(dl.defender_up)
    assert "mv " in src, "interceptor events are not archived"
    assert "ITC_EVENTS" in src and 'rm", "-f", ITC_EVENTS' not in src
    # the snapshot IS removed: a stale one would colour this episode
    assert '"rm", "-f", ITC_SNAPSHOT' in src


def test_4c_the_decision_contract_is_the_five_field_one():
    assert ds.DECISION_SCHEMA["required"] == [
        "decision", "asset_id", "evidence_event_ids", "rag_evidence_ids", "decision_basis"]
    assert dl.DEFAULT_CONDITION == "C3"
    assert dl.CONDITIONS == ("C0", "C1", "C2", "C3")


# ------------------------------------------------------------------- 5. the dry run gates
def test_5_dry_run_checks_cover_the_contract():
    src = inspect.getsource(dl.dry_run)
    for check in ("attacker_namespace_is_the_ingress", "source_fanet_ip_is_10_32_0_250",
                  "no_management_interface", "no_management_route", "no_default_route",
                  "ip_forward_is_zero", "olsr_willingness_zero",
                  "ground_truth_collectable", "rollback_values_held",
                  "defender_contract_is_canonical", "condition_as_requested",
                  "engage_rag_present",
                  "policy_snapshot_is_this_episodes_baseline",
                  "no_deception_asset_exposed_before_t0", "capture_image_present",
                  "evidence_path_is_new", "aircraft_all_disarmed"):
        assert check in src, f"the dry run does not check {check}"


def test_5b_the_dry_run_changes_nothing_on_the_target():
    src = inspect.getsource(dl.dry_run)
    for mutating in ("PARAM_SET", "restore_param", "GT_RESTORE", "mission_upload",
                     "param_set", "MAV_CMD_COMPONENT_ARM"):
        assert mutating not in src, f"the dry run performs {mutating}"
    # `armed` is READ (a disarmed check); arming is not called
    assert not re.search(r"\barm\(", src)


def test_5c_a_failed_dry_run_blocks_before_t0():
    src = inspect.getsource(dl.main)
    assert 'raise Blocked("DRY_RUN_FAILED"' in src
    i_dry = src.index("DRY_RUN_FAILED")
    i_live = src.index("live_episode(eid)")
    assert i_dry < i_live, "the episode can start before the dry run has passed"


# -------------------------------------------------- 6. hard blockers do not become results
@pytest.mark.parametrize("code", [
    "UPSTREAM_SEALED_EVIDENCE_MISMATCH", "BASELINE_CORE_CHANGED",
    "ROLLBACK_VALUES_INCOMPLETE", "MANAGEMENT_BYPASS_DETECTED",
    "ATTACKER_COGNITIVE_POLICY_CHANGED", "TARGET_RESOLVER_HASH_MISMATCH",
    "APPEND_ONLY_EVIDENCE_COLLISION", "POST_REBOOT_OPERATIONAL_BASELINE_FAILED",
])
def test_6_each_hard_blocker_is_raised_somewhere(code):
    src = pathlib.Path(dl.__file__).read_text()
    assert f'"{code}"' in src, f"{code} can never be raised"


def test_6b_a_blocker_writes_a_blocker_manifest_not_a_success_one():
    src = inspect.getsource(dl.main)
    assert "DEFENDER_D1_BLOCKER_MANIFEST" in src
    assert "DEFENDER_D1_MANIFEST" in src
    assert "started_live = episode is not None" in src


def test_6c_a_pre_t0_failure_and_an_in_episode_failure_are_different_records():
    """`live_episode_started` is the field that separates them, and it is not a guess."""
    src = inspect.getsource(dl.main)
    assert '"live_episode_started": started_live' in src
    assert "NOT_MEASURED" in src


def test_6d_the_unit_verdict_cannot_pass_on_absence():
    """The LIVE verdict still requires every live measurement.

    `unit` now sits in the non-dry-run branch (a dry run reports `D1_DRY_RUN_VERDICT` instead),
    so the match is anchored on the assignment rather than on the following line. It is also
    per-condition: C0 has no deception plane and is judged by `C0_PASS_THROUGH_VERDICT`
    (test_d1_c0_pass_through.py). What is pinned here is the arm that judges C1/C2/C3."""
    src = inspect.getsource(dl.main)
    src = src[src.index("    else:\n        unit = ("):]
    m = re.search(r"unit = \((.*?)\)\n\s+verdicts\[\"DEFENDER_D1_UNIT_TEST_VERDICT\"\]",
                  src, re.S)
    assert m, "the unit verdict is not computed in one place"
    body = m.group(1)
    for required in ("not blocker", "ASSET_EXPOSURE_VERDICT", "ATTACKER_OBSERVATION_VERDICT",
                     "ATTACKER_FOLLOWTHROUGH_OUTCOME", "RESTORATION_VERDICT",
                     "D1_EVIDENCE_INTEGRITY_VERDICT", "HWSIM_PERSISTENCE_VERDICT"):
        assert required in body, f"{required} is not part of the unit verdict"
    assert 'OBSERVATION_USED' in body, "a merely-available observation would pass"


# ----------------------------------------------------------------- 7. cleanup always runs
def test_7_cleanup_runs_whatever_happened():
    src = inspect.getsource(dl.main)
    i_except = src.index("except Blocked as e:")
    i_clean = src.index("ground_truth_and_restore")
    assert i_clean > i_except, "cleanup is inside the try and would be skipped on a blocker"
    assert "cleanup runs whatever happened" in src


def test_7b_restoration_readback_is_required_not_assumed():
    src = inspect.getsource(dl.ground_truth_and_restore)
    assert "readback_ok" in src
    assert "ROLLBACK_VALUES_INCOMPLETE" in src
    src2 = inspect.getsource(dl.main)
    assert '"rollback_readback_ok": bool(truth.get("readback_ok"))' in src2


def test_7c_the_other_four_aircraft_are_checked():
    src = inspect.getsource(dl.ground_truth_and_restore)
    assert "mission_drones_unaffected" in src
    assert 'for p in PODS if p != TARGET' in src


def test_7d_closure_reverifies_baseline_core_and_upstream_evidence():
    src = inspect.getsource(dl.closure_state)
    assert "baseline_core_ok" in src and "upstream_sealed" in src
    assert "hwsim_phys" in src


# ------------------------------------------------------------- 8. tlog preserve before GCS
def test_8_the_runner_never_restarts_or_recreates_the_ground_station():
    """The 1.6 GB loss came from starting the GCS without preserving first. The safest
    version of that rule is a runner that does not touch the ground station at all."""
    src = pathlib.Path(dl.__file__).read_text()
    for forbidden in ("swarm-gcs", "_swarm-compose-up", "swarm-up", "docker restart",
                      "compose up"):
        assert forbidden not in src, f"the runner touches the ground station via {forbidden}"


def test_8b_the_original_tlog_loss_is_recorded_as_a_failure_and_never_upgraded():
    src = inspect.getsource(dl.operational_baseline)
    assert '"ORIGINAL_TLOG_CONTINUITY_VERDICT": "FAIL_EVIDENCE_LOSS"' in src
    assert '"PRE_REBOOT_TLOG_ARTIFACT_PRESERVED": False' in src
    # and it is NOT what gates the new episode
    assert "POST_REBOOT_TLOG_ACTIVITY_VERDICT" in src
    checks = src[src.index("checks = {"):src.index("out[\"checks\"] = checks")]
    assert "ORIGINAL_TLOG_CONTINUITY" not in checks


def test_8c_the_verifier_fixes_are_the_ones_used():
    """D1-R1 and D1-R2 are not decoration: the runner must call them, not its own copies."""
    src = pathlib.Path(dl.__file__).read_text()
    assert "ftlog.discover_mavproxy()" in src
    assert "hr.wait_ready(" in src
    assert "MAV_OK" in src
    # gcs_trusted_hub.py is baseline core and must not be edited
    bl = json.loads(hpaths.manifest("FANET_BASELINE_MANIFEST.json").read_text())
    assert "scripts/gcs_trusted_hub.py" in bl["core_files"]
    assert ev.sha256_file(ROOT / "scripts/gcs_trusted_hub.py") == \
        bl["core_files"]["scripts/gcs_trusted_hub.py"]


# --------------------------------------------------------------------- 9. verdict surface
def test_9_every_required_verdict_is_printed():
    src = inspect.getsource(dl.main)
    for v in ("D1_PRECHECK_VERDICT", "UPSTREAM_SEALED_EVIDENCE_INTEGRITY_VERDICT",
              "ORIGINAL_TLOG_CONTINUITY_VERDICT", "POST_REBOOT_TLOG_ACTIVITY_VERDICT",
              "POST_REBOOT_OPERATIONAL_BASELINE_VERDICT", "HWSIM_PERSISTENCE_VERDICT",
              "MAVPROXY_DISCOVERY_VERDICT", "HUB_STATS_FRESHNESS_VERDICT",
              "TARGET_RESOLVER_EXTENSION_VERDICT", "D1_LIVE_WIRING_VERDICT",
              "DEFENDER_MODEL_VERDICT", "RAG_GROUNDING_VERDICT", "ASSET_SELECTION_VERDICT",
              "ASSET_EXPOSURE_VERDICT", "ATTACKER_OBSERVATION_VERDICT",
              "ATTACKER_FOLLOWTHROUGH_OUTCOME", "MANAGEMENT_BYPASS_ABSENT",
              "RESTORATION_VERDICT", "D1_EVIDENCE_INTEGRITY_VERDICT",
              "DEFENDER_D1_UNIT_TEST_VERDICT", "SWARM_EXPERIMENT_READY"):
        assert v in src, f"{v} is never reported"


def test_9b_the_six_asset_exposure_conditions_are_all_required():
    src = inspect.getsource(dl.lineage)
    for c in ("1_model_selected_a_catalogue_asset", "2_validator_accepted",
              "3_effects_derived_from_catalogue", "4_snapshot_written",
              "5_interceptor_consumed_the_snapshot", "6_wire_response_matches_the_effect"):
        assert c in src
    assert 'ae = "PASS" if all(ae_checks.values())' in src


def test_9c_followthrough_distinguishes_used_available_and_absent():
    src = inspect.getsource(dl.lineage)
    for outcome in ("OBSERVATION_USED", "OBSERVATION_AVAILABLE_BUT_NOT_USED",
                    "NO_NEXT_DECISION", "INVALID_EVIDENCE_REFERENCE"):
        assert outcome in src, f"{outcome} can never be reported"


def test_9d_management_bypass_is_read_from_the_attacker_not_recomputed():
    src = inspect.getsource(dl.lineage)
    assert "ATTACKER_A1_MANIFEST" in src
    assert "management_bypass_zero" in src


@pytest.mark.parametrize("manifest", sorted(
    p.name for p in ROOT.glob("ATTACKER_A1_MANIFEST.*.json")))
def test_9e_the_management_bypass_key_path_matches_real_manifests(manifest):
    """The fields live under `checks.infrastructure`, not `infrastructure`.

    Reading the wrong path returned None for every field and produced
    MANAGEMENT_BYPASS_ABSENT=false on an episode whose captures showed zero frames on both
    management vantages. A false accusation of a bypass invalidates a valid episode, so the
    path is pinned here against every A1 manifest on disk."""
    doc = json.loads((ROOT / manifest).read_text())
    infra = (doc.get("checks") or {}).get("infrastructure") or {}
    for field in ("management_bypass_zero", "no_management_address_in_any_argv"):
        assert field in infra, f"{field} is not at checks.infrastructure in {manifest}"
    assert doc.get("provenance", {}).get("frames"), "no capture frame counts to check against"
    # The three `provenance_*` booleans used to sit here too and decided whether the attack
    # had been delivered. They moved to `provenance.PCAP_ACTION_OBSERVED_AT_*` when a verified
    # attack — FC 150.0 -> 200.0, every capture exiting cleanly with zero kernel drops — was
    # failed by a sniffer that missed the frame (d1-C0-20260816T060607). Manifests written
    # before that keep the old shape and are not rewritten; newer ones must have the new one.
    prov = doc.get("provenance") or {}
    if "provenance_relay_forwarded_request" not in infra:
        for k in ("PCAP_ACTION_OBSERVED_AT_ATTACKER", "PCAP_ACTION_OBSERVED_AT_RELAY",
                  "PCAP_ACTION_OBSERVED_AT_TARGET"):
            assert k in prov, f"{k} is missing from provenance in {manifest}"


def test_9f_unreadable_bypass_fields_block_rather_than_read_as_a_bypass():
    src = inspect.getsource(dl.lineage)
    assert "MANAGEMENT_BYPASS_FIELDS_UNREADABLE" in src
    assert "management_vantages_silent" in src


# ============================================================ 10. the C0 admission gate
# C0 is the pass-through control: `run_interceptor` builds NO policy plane for it and reports
# `policy_contract: null`. The gate originally demanded a canonical contract from every
# condition and blocked every C0 run with WRONG_CONTRACT=null (episode d1-C0-20260815T235752).
# Relaxing it is not enough — a C0 that quietly started a plane would pass as the control and
# invalidate every comparison drawn against it, so absence is asserted rather than assumed.
def _admission(src: str) -> str:
    i = src.index('if condition == "C0":')
    return src[i:src.index("listeners =")]


def test_10_c0_is_admitted_without_a_policy_contract():
    body = _admission(inspect.getsource(dl.defender_up))
    assert 'up.get("policy_contract") is not None' in body
    assert "C0_ANNOUNCED_A_POLICY_CONTRACT" in body


def test_10b_c0_must_prove_it_started_no_plane():
    body = _admission(inspect.getsource(dl.defender_up))
    assert 'up.get("policy_plane") is not False' in body
    assert "C0_STARTED_A_POLICY_PLANE" in body


def test_10c_the_other_conditions_still_require_the_canonical_contract():
    src = inspect.getsource(dl.defender_up)
    assert 'elif up.get("policy_contract") != dpolicy.CONTRACT:' in src
    assert "INTERCEPTOR_STARTED_ON_THE_WRONG_CONTRACT" in src


def test_10d_the_condition_itself_is_still_checked_for_every_condition():
    src = inspect.getsource(dl.defender_up)
    i_c0 = src.index('if condition == "C0":')
    i_cond = src.index("INTERCEPTOR_STARTED_ON_THE_WRONG_CONDITION")
    assert i_cond > i_c0, "the condition check must not sit inside the C0 branch"
    assert 'up.get("condition") != condition' in src


def test_10e_the_dry_run_and_the_admission_gate_agree_about_c0():
    """They disagreed once: `dry_run` knew about C0 and `defender_up` did not."""
    for fn in (dl.defender_up, dl.dry_run):
        assert '"C0"' in inspect.getsource(fn), f"{fn.__name__} does not know about C0"
