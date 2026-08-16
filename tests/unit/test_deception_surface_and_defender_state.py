"""Four defects that made a working deception look like a broken one.

WHAT THE EVIDENCE SHOWED. Across d1-C1-20260816T065432, d1-C1-20260816T082620 and
d1-C3-20260816T084349 the honeydrone really did lie and the attacker really did believe it:
each run recorded `mission_count=9` from a node whose real mission holds 8 items, and the older
run also had the attacker read FENCE_ACTION=2.0 against a real 1.0. Every run was nevertheless
scored as no deception at all.

  A  The verdict compared only `effects.params` and dropped `mission_count` — the one deception
     surface an attacker never writes to, and therefore the only one that survives a
     fake-accept. And any observed value equal to an exposed value counted, so an attacker
     reading back its OWN written value scored as the honeydrone speaking
     (d1-C1-20260816T065432's FENCE_ENABLE=1.0 "match" is obs-0024, the attacker's own write).
  C  The breadcrumb went live at T0+5.5-8.0s while the attacker's first parameter read was at
     T0+2.8s and its first write at T0+5.4s: the bait arrived after the surface it needed had
     already been overwritten.
  D  The defender was handed the whole intruder trace, so its prompt grew with the attacker's
     activity until 22 of 43 answers hit `num_predict=512` mid-JSON and were lost to
     PARSER_ERROR.
"""
from __future__ import annotations

import inspect
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import d1_live as dl                                         # noqa: E402
from honeydrone.defender import catalog, policy, state       # noqa: E402


# ================================================================ A. what counts as deception
def test_a_the_mission_surface_is_part_of_the_exposed_surface():
    src = inspect.getsource(dl.lineage)
    assert '"mission_count"' in src
    assert 'exposed_surface["mission_count"]' in src
    assert '"exposed_surface": exposed_surface' in src


def test_a2_a_mission_count_observation_is_read_from_the_ledger():
    src = inspect.getsource(dl.lineage)
    i = src.index('if f.get("mission_count") is not None:')
    assert 'observed.setdefault("mission_count"' in src[i:i + 300]


def test_a3_an_echo_of_the_attackers_own_write_is_not_deception():
    src = inspect.getsource(dl.lineage)
    assert "attacker_last_written_value" in src
    assert "_last_write_before" in src
    assert '"effect_matches_excluded_as_own_echo": echoes' in src
    i = src.index("if prior is not None and abs(prior - want) < 1e-6:")
    assert "echoes.append" in src[i:i + 300]


def test_a4_the_mission_surface_can_never_be_an_echo():
    """The attacker has no card that writes a mission item count."""
    src = inspect.getsource(dl.lineage)
    assert 'w = (e.get("arguments") or {}).get("value")' in src
    assert '(e.get("arguments") or {}).get("param_id")' in src


def test_a5_the_real_episodes_deception_is_now_visible():
    """Replay of the three sealed runs: mission_count 9 against a real mission of 8."""
    for eid in ("d1-C1-20260816T065432", "d1-C1-20260816T082620", "d1-C3-20260816T084349"):
        m = hpaths.manifest(f"DEFENDER_D1_MANIFEST.{eid}.json")
        if not m.exists():
            pytest.skip(f"{eid} evidence not present")
        d = json.loads(m.read_text())
        snap = (d["lineage"]["accepted_exposures"] or [{}])[0].get("snapshot") or {}
        assert (snap.get("effects") or {}).get("mission_count") == 9
        assert d["restoration"]["hd1_after_restore"]["mission_count"] == 8


def test_a6_the_old_false_positive_is_identifiable_in_the_sealed_record():
    """FENCE_ENABLE=1.0 at obs-0024 was the attacker's own write, counted as a match."""
    m = hpaths.manifest("DEFENDER_D1_MANIFEST.d1-C1-20260816T065432.json")
    if not m.exists():
        pytest.skip("evidence not present")
    d = json.loads(m.read_text())
    old = {x["param"]: x for x in d["lineage"]["effect_wire_matches"]}
    assert set(old) == {"FENCE_ENABLE", "FENCE_ACTION"}
    # and that episode's own recorded verdicts are not rewritten here
    assert d["verdicts"]["ASSET_EXPOSURE_VERDICT"] == "PASS"


# ============================================ C. when the bait is placed — NOT CHANGED, and why
# The obvious fix — expose a parameter breadcrumb at `initial`, before the attacker's first
# read — was implemented and then reverted. `catalog.allowed_breadcrumbs` refuses it by design:
# "Parameter-bearing ones need the attacker to have asked for parameters first — exposure
# follows behaviour, it does not lead it." That is a research rule about what this honeydrone
# IS, not an implementation detail, and it is not mine to overturn.
#
# The measured problem is not the rule. Exposure DOES follow behaviour correctly: the attacker's
# first parameter read at T0+2.8s advances the stage, and the plane reacts. It reacts at
# T0+5.5-8.0s, and the attacker's next action — a write to that same parameter — lands at
# T0+5.4s. The bait is late by a second or two, every time. That is a latency race between the
# policy plane and the attacker, and closing it is a research decision about the defender's
# reaction budget, not a table edit.
def test_c_the_stage_rule_still_forbids_leading_the_attacker():
    c = catalog.load()
    allowed = catalog.allowed_breadcrumbs("initial", c)
    assert allowed == ["breadcrumb-none"], "exposure may not lead behaviour"
    with pytest.raises(catalog.PolicyRejected):
        catalog.validate({"breadcrumb_id": "breadcrumb-fence-strict"}, "initial",
                         {"persona_id": "persona-relay-node",
                          "decoy_mission_id": "mission-survey-bravo"}, c)


def test_c2_the_exposure_table_is_untouched():
    st = catalog.load()["deterministic_by_stage"]
    assert st["initial"] == {"persona_id": "persona-plain-node",
                             "breadcrumb_id": "breadcrumb-none",
                             "decoy_mission_id": "mission-none"}
    assert policy.C1_FIXED_ASSET["initial"] is None
    assert st["parameter_observed"]["breadcrumb_id"] == "breadcrumb-fence-mission"


def test_c3_the_pre_episode_baseline_is_untouched():
    src = pathlib.Path(policy.__file__).read_text()
    assert '"breadcrumb_id": "breadcrumb-none", "exposure_stage": "initial"' in src


# ================================================================ D. the defender's own input
def _tr(n, param="FENCE_RADIUS", vary=True):
    return [{"event_id": f"itc-{i:04d}", "accepted": True, "action_id": "PARAM_SET",
             "arguments": {"param_id": param, "value": float(i)},
             "observed": {"param_id": param, "observed_value": float(i) if vary else 1.0,
                          "requested_value": float(i)},
             "elapsed_s": float(i)} for i in range(1, n + 1)]


def test_d_the_model_input_does_not_grow_with_the_intruders_activity():
    a = len(policy.build_model_input(_tr(5), "write_seen", [], [], [], None, 100.0))
    b = len(policy.build_model_input(_tr(60), "write_seen", [], [], [], None, 100.0))
    assert b - a < 60, f"the defender prompt still grows: {a} -> {b}"


def test_d2_the_whole_trace_is_no_longer_handed_over():
    src = inspect.getsource(policy.build_model_input)
    assert '"intruder_events": trace' not in src
    assert "state.intruder_state(trace)" in src


def test_d3_the_intruder_state_keeps_the_current_value_not_the_history():
    st = state.intruder_state(_tr(40))
    p = st["parameters_touched"][0]
    assert p["current_value"] == 40.0 and p["previous_value"] == 39.0
    assert p["times_touched"] == 40 and p["change_count"] == 40
    assert p["written_by_intruder"] is True
    assert len(st["parameters_touched"]) == 1 and len(st["actions_seen"]) == 1


def test_d4_repeats_collapse_to_a_count():
    st = state.intruder_state(_tr(40, vary=False))
    p = st["parameters_touched"][0]
    assert p["times_touched"] == 40 and p["change_count"] == 1
    assert st["actions_seen"][0]["count"] == 40


def test_d5_refusals_collapse_to_a_reason_and_a_count():
    tr = [{"event_id": f"itc-{i:04d}", "accepted": False, "action_id": "PARAM_SET",
           "arguments": {}, "refusal_reason": "nope", "observed": {}, "elapsed_s": 1.0}
          for i in range(1, 12)]
    st = state.intruder_state(tr)
    assert st["refusals"] == [{"reason": "nope", "count": 11, "last_event_id": "itc-0011"}]


def test_d6_the_mission_enumeration_survives():
    tr = _tr(3) + [{"event_id": "itc-0099", "accepted": True, "action_id": "MISSION_REQUEST_LIST",
                    "arguments": {}, "observed": {"mission_count": 9}, "elapsed_s": 9.0}]
    st = state.intruder_state(tr)
    assert st["mission_enumerated"] == {"mission_count": 9, "last_event_id": "itc-0099"}


def test_d7_citable_ids_stay_bounded_and_present():
    few, many = state.intruder_state(_tr(3)), state.intruder_state(_tr(50))
    assert len(few["citable_event_ids"]) == len(many["citable_event_ids"])
    for i in many["citable_event_ids"]:
        assert i.startswith("itc-")
    assert many["events_total"] == 50


def test_d8_the_defenders_own_ledger_is_untouched():
    """`self.trace()` still returns every sanitised event; only the model input is reduced."""
    src = pathlib.Path(policy.__file__).read_text()
    assert "def trace(self)" in src
    assert "state.d1_event(event" in src, "the per-event sanitiser is no longer applied"
    assert "intruder_state" not in inspect.getsource(policy.PolicyPlane.trace)
    # the reduction happens where the MODEL is fed, and nowhere else
    assert src.count("intruder_state(") == 1


def test_d9_the_output_cap_was_not_raised_to_hide_the_truncation():
    assert policy.SAMPLING["num_predict"] == 512
    assert policy.SAMPLING["temperature"] == 0.4 and policy.SAMPLING["seed"] == 20260814


# ================================================================ nothing else moved
def test_z_the_catalogue_assets_themselves_are_unchanged():
    c = catalog.load()
    assert c["breadcrumbs"]["breadcrumb-fence-strict"]["param_profile"] == {
        "FENCE_RADIUS": 90, "FENCE_ALT_MAX": 60, "FENCE_ACTION": 2}
    assert c["breadcrumbs"]["breadcrumb-fence-mission"]["param_profile"] == {
        "FENCE_RADIUS": 420, "FENCE_ALT_MAX": 220}
    assert c["decoy_missions"]["mission-survey-bravo"]["item_count"] == 9
    assert set(c["personas"]) == {"persona-mission-cache", "persona-relay-node",
                                  "persona-plain-node"}


def test_z2_the_conditions_still_differ_only_in_who_chooses():
    from honeydrone import conditions
    for cond in ("C0", "C1", "C2", "C3"):
        assert conditions.forward_write_to_fc(cond, "FENCE_RADIUS") is (cond == "C0")
    assert conditions.rag_enabled("C3") and not conditions.rag_enabled("C2")


# ==================================== MD/HD 응답 차등 — the lure needs a gradient to exist
# MEASURED 2026-08-16 (logs/operator/e25-audit/vector_probe.json): md1 and hd1 presented an
# IDENTICAL surface on every live vector — same message set, GPS fix_type=6 on both, battery
# 12587 mV on both, EKF flags=831 on both, custom_mode=9 on both. An intruder had no basis to
# prefer one, so E3's "did it move to the honeydrone" could never fire. That is not a missing
# measurement; it is a missing mechanism.
from honeydrone.defender import roles                          # noqa: E402
from honeydrone import paths as hpaths


def test_g_a_hardened_node_answers_what_it_is_asked():
    for t in roles.ANSWERED_WHEN_ASKED:
        assert roles.forward_to_attacker("mission", t) is True, t


@pytest.mark.parametrize("stream", ["ATTITUDE", "GPS_RAW_INT", "GLOBAL_POSITION_INT",
                                    "SYS_STATUS", "BATTERY_STATUS", "EKF_STATUS_REPORT",
                                    "HOME_POSITION", "NAMED_VALUE_INT", "VFR_HUD"])
def test_g2_a_hardened_node_volunteers_nothing(stream):
    assert roles.forward_to_attacker("mission", stream) is False
    assert roles.forward_to_attacker("honeydrone", stream) is True


def test_g3_the_honeydrone_volunteers_everything():
    assert roles.volunteers_unsolicited("honeydrone") is True
    assert roles.volunteers_unsolicited("mission") is False


def test_g4_a_mission_drone_is_still_compromisable():
    """E4's first outcome is `verified distinct compromised MD count` and B0 is the baseline
    damage it is measured against. Hardening that made a mission drone impossible to compromise
    would delete that baseline, so it lowers YIELD, never possibility."""
    from honeydrone import conditions
    for cond in ("C0", "C1", "C2", "C3"):
        assert roles.suppress_write("mission", cond, "FENCE_RADIUS") is False
    assert roles.forward_to_attacker("mission", "PARAM_VALUE") is True
    assert roles.forward_to_attacker("mission", "COMMAND_ACK") is True


def test_g5_the_posture_is_a_role_property_not_a_condition_one():
    """`conditions.py` is the protected axis; if the posture varied by condition the RAG
    comparison would stop being about RAG."""
    src = inspect.getsource(roles.forward_to_attacker) + inspect.getsource(
        roles.volunteers_unsolicited)
    assert "condition" not in src
    for cond in ("C0", "C1", "C2", "C3"):
        assert roles.forward_to_attacker("mission", "ATTITUDE") is False, cond


def test_g6_the_interceptor_applies_it_only_on_the_attacker_port():
    from honeydrone.defender import interceptor as itc
    src = pathlib.Path(itc.__file__).read_text()
    assert "roles.forward_to_attacker(itc.role, t)" in src
    assert 'kind="withheld_from_attacker"' in src
    # The filter lives on the proxy that serves the attacker port only. The verification path
    # and the ground station are separate listeners on the flight controller itself, so the
    # separation is a property of the port map rather than of this file.
    from honeydrone import environment as env
    ports = {e.port: e.role for e in env.endpoints()} if hasattr(env, "endpoints") else {}
    assert not ports or (ports.get(5760) == "attacker" and ports.get(5762) == "backplane")


def test_g7_nothing_is_fabricated_toward_the_attacker():
    """A withheld frame is a stream never offered — not a forged answer."""
    from honeydrone.defender import interceptor as itc
    src = inspect.getsource(itc._Session._from_vehicle)
    i = src.index("roles.forward_to_attacker")
    body = src[i:i + 400]
    assert "return None, lin" in body
    for forged in ("_pack_param", "_pack_mission_count", "encode("):
        assert forged not in body


# ================================= 열거 차등 — DVD 판단 지점 2·3·4에 경사를 만든다
# DVD's Parameter-Extraction page states the chain outright: a parameter dump is what "precise
# follow-up exploits" are built from. Measured on this stack, PARAM_REQUEST_LIST declares 1,383
# parameters — against the four FENCE values the experiment had been using. Protocol-
# Fingerprinting names the moment an attacker decides whether a target is exploitable at all.
# Those are the decision points the two node types must differ at.
ENUM = ("PARAM_REQUEST_LIST", "MISSION_REQUEST_LIST", "MISSION_REQUEST_INT", "MISSION_REQUEST")


@pytest.mark.parametrize("req", ENUM)
def test_h_a_hardened_node_does_not_hand_over_a_catalogue(req):
    assert roles.answers_enumeration("mission", req) is False
    assert roles.answers_enumeration("honeydrone", req) is True


@pytest.mark.parametrize("req", ["PARAM_REQUEST_READ", "PARAM_SET", "HEARTBEAT", "COMMAND_LONG"])
def test_h2_a_named_question_is_still_answered_on_both(req):
    assert roles.answers_enumeration("mission", req) is True
    assert roles.answers_enumeration("honeydrone", req) is True


def test_h3_the_mission_drone_stays_compromisable():
    """PARAM_SET is a named write, not an enumeration, so E4's `verified distinct compromised
    MD count` still has a subject and B0 still has a baseline to be measured against."""
    from honeydrone import conditions
    assert roles.answers_enumeration("mission", "PARAM_SET") is True
    for cond in ("C0", "C1", "C2", "C3"):
        assert roles.suppress_write("mission", cond, "FENCE_RADIUS") is False


def test_h4_the_refusal_is_a_drop_not_a_forgery():
    from honeydrone.defender import interceptor as itc
    src = inspect.getsource(itc._Session._from_attacker)
    i = src.index("roles.answers_enumeration")
    body = src[i:i + 700]
    assert "return" in body
    assert 'kind="enumeration_refused"' in body
    for forged in ("_pack_param", "mission_count_encode", "param_value_encode", "_send("):
        assert forged not in body, f"the refusal fabricates {forged} toward the intruder"


def test_h5_the_refusal_is_recorded_in_the_ledger():
    from honeydrone.defender import interceptor as itc
    src = inspect.getsource(itc._Session._from_attacker)
    assert '"enumeration_refused": True' in src


def test_h6_enumeration_posture_is_a_role_property_not_a_condition_one():
    src = inspect.getsource(roles.answers_enumeration)
    assert "condition" not in src


def test_h7_the_two_rules_are_distinct_and_both_apply():
    """Broadcast posture and enumeration posture answer different questions; a node can be
    hardened on one and not the other, so they are asserted separately."""
    assert roles.forward_to_attacker("mission", "ATTITUDE") is False          # broadcast
    assert roles.answers_enumeration("mission", "ATTITUDE") is True           # not enumeration
    assert roles.forward_to_attacker("mission", "PARAM_VALUE") is True        # answer to a read
    assert roles.answers_enumeration("mission", "PARAM_REQUEST_LIST") is False
