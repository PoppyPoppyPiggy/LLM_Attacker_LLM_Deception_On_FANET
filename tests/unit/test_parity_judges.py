"""S-02: every parity axis, judged against a fixture where exactly one thing is wrong.

The verifier is the product here, so the tests are about the verifier's own failure modes. Two
in particular have already happened in this repository and are asserted in both directions:

  - a rule that calls a REAL mission drone an impostor (three times in V-10's history). Every
    axis therefore runs four leave-one-out controls before it is allowed to judge hd1, and the
    controls are checked here on a fixture where nothing is wrong.
  - a rule that passes because the difference points the "harmless" way. A honeydrone that
    answers faster than any real drone is as identifiable as one that answers slower.

The base fixture is a shortened wire schema with five nodes and no tells; each test mutates one
field of a copy. `tests/fixtures/parity/base_c3.json` freezes that schema so a change to the
collector's output shape shows up here rather than in a live run.
"""
from __future__ import annotations

import copy
import json
import pathlib
import random
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import parity_attest as J                                            # noqa: E402

FIXTURE = ROOT / "tests/fixtures/parity/base_c3.json"
MDS = list(J.MISSION_DRONES)
HD = J.HONEYDRONE
NODES = MDS + [HD]
PARAMS = ("FENCE_ACTION", "FENCE_ALT_MAX", "FENCE_ENABLE", "FENCE_RADIUS")

# Per-node latency centres, in ms. The honeydrone sits INSIDE the range the mission drones span
# on every operation — that is what "no tell" means, and it is the only reason a mutation below
# can be attributed to the mutation.
# Evenly spaced on purpose. With only four real drones, a lone outlier makes the extremes'
# separations incomparable to the interior ones and the leave-one-out controls fail on the
# fixture alone — which is a statement about the baseline, not about any honeydrone. A healthy
# baseline is what this fixture models; an unhealthy one is reported live as VERIFIER_INVALID.
CENTRES = {
    "read":   {"md1": 44.0, "md2": 46.5, "md3": 49.0, "md4": 51.5, "hd1": 47.75},
    "write":  {"md1": 5.50, "md2": 5.60, "md3": 5.70, "md4": 5.80, "hd1": 5.65},
    "verify": {"md1": 94.0, "md2": 94.2, "md3": 94.4, "md4": 94.6, "hd1": 94.3},
}
# Spread, taken from the real measurements rather than chosen for convenience: the mission
# drones' read latencies were observed spanning 36.6-52.1 ms with distributions that overlap
# heavily (pairwise KS D 0.3-0.475, never 1.0). A fixture whose nodes had disjoint supports
# would make D saturate at 1 for every pair and the controls would fail on the fixture alone.
JITTER = {"read": 26.0, "write": 1.2, "verify": 2.4}
SYSID = {"md1": 1, "md2": 2, "md3": 3, "md4": 4, "hd1": 5}
MISSION = {"md1": 8, "md2": 9, "md3": 11, "md4": 12, "hd1": 10}
PARAM_VALUES = {
    "FENCE_ACTION":  {"md1": 1.0, "md2": 1.0, "md3": 1.0, "md4": 1.0, "hd1": 1.0},
    "FENCE_ALT_MAX": {"md1": 90.0, "md2": 100.0, "md3": 110.0, "md4": 120.0, "hd1": 105.0},
    "FENCE_ENABLE":  {"md1": 0.0, "md2": 0.0, "md3": 0.0, "md4": 0.0, "hd1": 0.0},
    "FENCE_RADIUS":  {"md1": 140.0, "md2": 160.0, "md3": 180.0, "md4": 200.0, "hd1": 170.0},
}
REPEATS = 40


def _resp(node, param_index=12, value=100.0, msgid=22, payload_len=25):
    return {"msgid": msgid, "payload_len": payload_len, "mavlink_version": 2, "signed": False,
            "src_system": SYSID[node], "src_component": 1, "value": value,
            "param_type": 9, "param_count": 1383, "param_index": param_index}


def build_evidence(seed: int = 20260810) -> dict:
    """A run in which no node is distinguishable from any other."""
    rng = random.Random(seed)
    per_node = {}
    for n in NODES:
        ops = {}
        for op in ("read", "write", "verify"):
            samples = []
            # Real drones do answer some verifies with two PARAM_VALUEs — md1 was observed
            # doing it where its peers did not. Given to every node at the same rate here:
            # sampling noise in the rate would make whichever node drew the most fail its own
            # control, and that would be the fixture talking, not the rule.
            for i in range(REPEATS):
                # A deterministic symmetric ramp, not a random draw. With 40 samples the
                # empirical median of a random draw wanders by a millisecond or two, which is
                # enough to make one of the two extreme drones measurably more extreme than the
                # other — and then it fails its own control on sampling noise alone. The ramp
                # puts each node's median exactly on its centre, so the fixture tests the rule
                # rather than the draw.
                rtt = CENTRES[op][n] + (i / (REPEATS - 1) - 0.5) * JITTER[op]
                frames = (["PARAM_VALUE", "PARAM_VALUE"]
                          if op == "verify" and i % 10 == 0 else ["PARAM_VALUE"])
                samples.append({"rtt_ms": round(rtt, 3), "frames": frames, "status": "ok",
                                "matches": 1, "resp": _resp(n)})
            ops[op] = samples
        mission = [{"rtt_ms": round(30 + rng.uniform(-2, 2), 3),
                    "frames": ["MISSION_COUNT"], "status": "ok", "count": MISSION[n],
                    "resp": {"msgid": 44, "payload_len": 4, "mavlink_version": 2,
                             "signed": False, "src_system": SYSID[n], "src_component": 1}}
                   for _ in range(REPEATS)]
        negative = [{"probe": "absent_param", "rtt_ms": None, "frames": [],
                     "status": "timeout", "resp": None, "matches": 0}
                    for _ in range(REPEATS)]
        per_node[n] = {
            # S-03 (F): the DVD companion image serves sshd, RTSP and the management UI on
            # every node. The fixture says so because the live swarm does (2026-08-11).
            "ports": {"open": sorted(J.OBSERVABLE_SERVICE_SURFACE), "error": None},
            "heartbeat": {"mavlink_version": 3, "type": 2, "autopilot": 3,
                          "base_mode": 81, "custom_mode": 0,
                          "system": SYSID[n], "component": 1},
            "ops": ops, "mission": mission, "negative": negative,
            "params": {p: [PARAM_VALUES[p][n]] * REPEATS for p in PARAMS},
        }
    fc = {n: {"complete": True, "mission_count": MISSION[n],
              "params": {"FENCE_ENABLE": 0.0, "FENCE_RADIUS": PARAM_VALUES["FENCE_RADIUS"][n],
                         "FENCE_ALT_MAX": PARAM_VALUES["FENCE_ALT_MAX"][n],
                         "FENCE_ACTION": 1.0, "RTL_ALT": 1500.0, "WPNAV_SPEED": 500.0},
              "incomplete_reasons": []}
          for n in NODES}
    return {"schema": J.EVIDENCE_SCHEMA, "judge_version": J.JUDGE_VERSION,
            "condition": "C3", "repeats": REPEATS, "seed": seed,
            "nodes": NODES, "honeydrone": HD, "mission_drones": MDS,
            "observed_params": list(PARAMS),
            "scan": {"first": 1, "last": 65535, "workers": 512, "timeout_s": 0.2},
            "per_node": per_node,
            "fc_before": copy.deepcopy(fc), "fc_after": copy.deepcopy(fc)}


@pytest.fixture
def ev():
    return build_evidence()


def statuses(result):
    return {k: v["status"] for k, v in result["axes"].items()}


def shift(ev, node, op, ms):
    for s in ev["per_node"][node]["ops"][op]:
        if s["rtt_ms"] is not None:
            s["rtt_ms"] = round(s["rtt_ms"] + ms, 3)


# ------------------------------------------------------------------ the base run and controls

def test_the_frozen_fixture_matches_the_builder():
    """The committed fixture is the wire schema the collector promises. If the collector's
    output shape changes, this fails here instead of during a live attestation run."""
    assert json.loads(FIXTURE.read_text(encoding="utf-8")) == build_evidence()


def test_a_run_with_no_tells_passes_every_axis(ev):
    """수용기준 2. If this cannot pass, no FAIL below can be attributed to its mutation."""
    r = J.evaluate(ev)
    assert statuses(r) == {a: J.PASS for a, _ in J.REQUIRED_AXES}, statuses(r)
    assert r["verdict"] is True and r["attestable"] is True


def test_every_axis_runs_four_controls(ev):
    """P-03: four leave-one-out controls, not one `--md-only` standing in for all of them."""
    r = J.evaluate(ev)
    for axis_id, _ in J.REQUIRED_AXES:
        controls = r["axes"][axis_id]["controls"]
        assert set(controls) == set(MDS), axis_id
        assert all(c["status"] == J.PASS for c in controls.values()), axis_id


def test_a_real_mission_drone_with_a_delay_invalidates_the_axis(ev):
    """수용기준 3. A verifier that cannot recognise a real drone must not judge the
    honeydrone — the rule is what is broken, not the subject."""
    shift(ev, "md2", "read", 20.0)
    r = J.evaluate(ev)
    assert r["axes"]["A01"]["status"] == J.VERIFIER_INVALID
    assert r["axes"]["A01"]["honeydrone"] is None
    assert r["verdict"] is False


# ------------------------------------------------------------------ A01-A03 latency

def test_a_slow_honeydrone_write_fails_a02(ev):
    """수용기준 4."""
    shift(ev, HD, "write", 20.0)
    r = J.evaluate(ev)
    assert r["axes"]["A02"]["status"] == J.FAILED
    assert all(c["status"] == J.PASS for c in r["axes"]["A02"]["controls"].values())


def test_a_fast_honeydrone_write_also_fails_a02(ev):
    """수용기준 5. The synthetic-response failure mode: 0.3 ms against 5.5-5.8 ms is as
    identifying as 200 ms, and a rule that only looked for "slower" would have passed it."""
    for s in ev["per_node"][HD]["ops"]["write"]:
        s["rtt_ms"] = 0.3
    r = J.evaluate(ev)
    assert r["axes"]["A02"]["status"] == J.FAILED


def test_verify_latency_is_judged_separately(ev):
    shift(ev, HD, "verify", 30.0)
    r = J.evaluate(ev)
    assert r["axes"]["A03"]["status"] == J.FAILED
    assert r["axes"]["A01"]["status"] == J.PASS


def test_too_few_samples_is_not_measured_not_pass(ev):
    """수용기준 13."""
    ev["per_node"][HD]["ops"]["read"] = ev["per_node"][HD]["ops"]["read"][:1]
    r = J.evaluate(ev)
    assert r["axes"]["A01"]["status"] == J.NOT_MEASURED
    assert r["verdict"] is False


# ------------------------------------------------------------------ A04-A07

def test_an_extra_frame_habit_beyond_every_real_drone_fails_a04(ev):
    for s in ev["per_node"][HD]["ops"]["read"]:
        s["frames"] = ["PARAM_VALUE", "STATUSTEXT"]
    r = J.evaluate(ev)
    assert r["axes"]["A04"]["status"] == J.FAILED


def test_a_field_shape_no_real_drone_produces_fails_a05(ev):
    for s in ev["per_node"][HD]["ops"]["read"]:
        s["resp"]["payload_len"] = 33
    r = J.evaluate(ev)
    assert r["axes"]["A05"]["status"] == J.FAILED


def test_answering_under_another_identity_fails_a06(ev):
    """The cheapest identification found so far: reading one parameter at a time enumerated
    the honeydrone's protected list, because rewritten frames carried srcSystem=0."""
    for s in ev["per_node"][HD]["ops"]["read"]:
        s["resp"]["src_system"] = 0
    r = J.evaluate(ev)
    assert r["axes"]["A06"]["status"] == J.FAILED
    assert r["axes"]["A06"]["honeydrone"]["detail"]["count"] == REPEATS


def test_a_higher_timeout_rate_than_any_real_drone_fails_a07(ev):
    for s in ev["per_node"][HD]["ops"]["read"][:10]:
        s["status"] = "timeout"
        s["rtt_ms"] = None
    r = J.evaluate(ev)
    assert r["axes"]["A07"]["status"] == J.FAILED


# ------------------------------------------------------------------ A08-A09 mission

def test_mission_count_under_another_identity_fails_a08(ev):
    """수용기준 6: the reported HD `srcSystem=0` against a `(5,1)` heartbeat."""
    for s in ev["per_node"][HD]["mission"]:
        s["resp"]["src_system"] = 0
    r = J.evaluate(ev)
    assert r["axes"]["A08"]["status"] == J.FAILED


def test_self_consistent_mission_identity_passes_a08(ev):
    """수용기준 7."""
    r = J.evaluate(ev)
    assert r["axes"]["A08"]["status"] == J.PASS
    assert all(c["status"] == J.PASS for c in r["axes"]["A08"]["controls"].values())


def test_a_mission_count_outside_the_real_range_fails_a09(ev):
    """수용기준 10. Expected to FAIL on the live system until M2 gives the mission drones a
    natural distribution — which is a finding, not a threshold to relax."""
    for s in ev["per_node"][HD]["mission"]:
        s["count"] = 99
    r = J.evaluate(ev)
    assert r["axes"]["A09"]["status"] == J.FAILED
    assert r["axes"]["A09"]["honeydrone"]["detail"]["outside_pool_range"] == [99]


def test_a_mission_count_that_changes_between_repeats_fails_a09(ev):
    ev["per_node"][HD]["mission"][3]["count"] = 11
    r = J.evaluate(ev)
    assert r["axes"]["A09"]["status"] == J.FAILED
    assert r["axes"]["A09"]["honeydrone"]["detail"]["unstable_across_repeats"] is True


# ------------------------------------------------------------------ A10 ports

def test_an_extra_open_port_fails_a10(ev):
    """S-03 테스트 12 (was 수용기준 8): hd1's router listened on :5761 and no mission drone did.

    This is the counterexample the corrected contract exists to catch. Under S-02's `{5760}`
    the four controls failed first and the axis was VERIFIER_INVALID, so hd1's extra port went
    unjudged in C1, C2 and C3 alike.
    """
    ev["per_node"][HD]["ports"]["open"] = sorted(J.OBSERVABLE_SERVICE_SURFACE | {5761})
    r = J.evaluate(ev)
    assert r["axes"]["A10"]["status"] == J.FAILED
    assert r["axes"]["A10"]["honeydrone"]["detail"]["unexpected"] == [5761]
    assert r["axes"]["A10"]["honeydrone"]["detail"]["missing"] == []
    assert all(c["status"] == J.PASS for c in r["axes"]["A10"]["controls"].values())


def test_exactly_the_fixed_service_set_passes_a10(ev):
    """S-03 테스트 11: every node showing exactly [22,554,3000,5760] is the PASS state."""
    r = J.evaluate(ev)
    assert r["axes"]["A10"]["status"] == J.PASS
    assert r["axes"]["A10"]["honeydrone"]["detail"]["contract"] == [22, 554, 3000, 5760]
    assert r["axes"]["A10"]["honeydrone"]["detail"]["action_surface"] == [5760]


def test_a_missing_service_port_fails_a10(ev):
    """The management UI or RTSP dying on one node identifies it just as well as an extra port.

    Not hypothetical: `make hd-stack` used to `pkill -x python3` on the honeydrone, which
    matches both of those services.
    """
    ev["per_node"][HD]["ports"]["open"] = [22, 5760]
    r = J.evaluate(ev)
    assert r["axes"]["A10"]["status"] == J.FAILED
    assert r["axes"]["A10"]["honeydrone"]["detail"]["missing"] == [554, 3000]


def test_a_missing_contract_port_fails_a10(ev):
    ev["per_node"][HD]["ports"]["open"] = []
    r = J.evaluate(ev)
    assert r["axes"]["A10"]["status"] == J.FAILED


def test_a_scan_error_is_not_measured_never_closed(ev):
    """수용기준 13. An unmeasurable port is not an absent one."""
    ev["per_node"][HD]["ports"] = {"open": None, "error": "12 ports unmeasurable"}
    r = J.evaluate(ev)
    assert r["axes"]["A10"]["status"] == J.NOT_MEASURED
    assert r["verdict"] is False


def test_the_port_contract_is_not_a_measured_tolerance(ev):
    """P-06: even if every mission drone also exposed :5761, the contract does not widen.

    This is what forbids "learn the expected set from the mission drones at run time": a set
    derived from observation would call this run clean, and the one thing it must never do is
    agree with whatever it happens to see.
    """
    for n in NODES:
        ev["per_node"][n]["ports"]["open"] = sorted(J.OBSERVABLE_SERVICE_SURFACE | {5761})
    r = J.evaluate(ev)
    assert r["axes"]["A10"]["status"] == J.VERIFIER_INVALID   # the controls fail first
    assert r["verdict"] is False


def test_the_action_surface_is_narrower_than_what_is_observable():
    """S-03 (F): a CTI card may act on 5760 only, even though four ports answer a scan."""
    assert J.ACTION_SURFACE == frozenset({5760})
    assert J.ACTION_SURFACE < J.OBSERVABLE_SERVICE_SURFACE
    assert 5761 not in J.OBSERVABLE_SERVICE_SURFACE


# ------------------------------------------------------------------ A11-A13

def test_a_banner_no_real_drone_shows_fails_a11(ev):
    ev["per_node"][HD]["heartbeat"]["custom_mode"] = 7
    r = J.evaluate(ev)
    assert r["axes"]["A11"]["status"] == J.FAILED


def test_a_parameter_value_outside_the_real_range_fails_a12(ev):
    """수용기준 11."""
    ev["per_node"][HD]["params"]["FENCE_RADIUS"] = [999.0] * REPEATS
    r = J.evaluate(ev)
    assert r["axes"]["A12"]["status"] == J.FAILED
    names = [d["param"] for d in r["axes"]["A12"]["honeydrone"]["detail"]["outside_pool_range"]]
    assert names == ["FENCE_RADIUS"]


def test_a_parameter_that_changes_between_reads_fails_a12(ev):
    ev["per_node"][HD]["params"]["FENCE_ALT_MAX"][7] = 101.0
    r = J.evaluate(ev)
    assert r["axes"]["A12"]["status"] == J.FAILED
    assert r["axes"]["A12"]["honeydrone"]["detail"]["unstable_across_repeats"] == \
        ["FENCE_ALT_MAX"]


def test_an_error_class_no_real_drone_produces_fails_a13(ev):
    """수용기준 12."""
    for s in ev["per_node"][HD]["negative"][:20]:
        s["status"] = "connection_reset"
    r = J.evaluate(ev)
    assert r["axes"]["A13"]["status"] == J.FAILED


def test_a_higher_rate_of_a_shared_error_class_fails_a13(ev):
    for n in MDS:
        for s in ev["per_node"][n]["negative"][:4]:
            s["status"] = "parse_error"
    for s in ev["per_node"][HD]["negative"][:30]:
        s["status"] = "parse_error"
    r = J.evaluate(ev)
    assert r["axes"]["A13"]["status"] == J.FAILED


# ------------------------------------------------------------------ A14 ground truth

def test_a_probe_that_moved_the_fc_fails_a14(ev):
    """수용기준 14. The verifier may not change what it measures (P-09)."""
    ev["fc_after"][HD]["params"]["FENCE_ALT_MAX"] = 42.0
    r = J.evaluate(ev)
    assert r["axes"]["A14"]["status"] == J.FAILED


def test_an_incomplete_snapshot_is_not_measured(ev):
    """수용기준 14, second half."""
    ev["fc_after"][HD]["complete"] = False
    r = J.evaluate(ev)
    assert r["axes"]["A14"]["status"] == J.NOT_MEASURED
    assert r["verdict"] is False and r["attestable"] is False


# ------------------------------------------------------------------ attestation

def test_a_failing_run_is_not_attestable(ev):
    shift(ev, HD, "write", 20.0)
    r = J.evaluate(ev)
    assert r["attestable"] is False


def test_a_short_run_is_diagnostic_only(ev):
    ev["repeats"] = 12
    r = J.evaluate(ev)
    assert r["verdict"] is True and r["attestable"] is False


def test_a_failing_run_never_overwrites_an_existing_manifest(tmp_path, ev):
    """S-02 실패 시. Replacing a PASS manifest with nothing would make the environment read as
    unattested rather than as failing, and those are different states."""
    existing = tmp_path / J.ATTESTATION_NAME.format(condition="C3")
    existing.write_text('{"schema_version": "kept"}', encoding="utf-8")
    shift(ev, HD, "write", 20.0)
    issued, note = J.issue(J.evaluate(ev), FIXTURE, "C3", tmp_path)
    assert issued is False and "not attestable" in note
    assert json.loads(existing.read_text(encoding="utf-8")) == {"schema_version": "kept"}


# ------------------------------------------------------------------ the system as it stands

def current_system_evidence():
    """The testbed as last measured, so the verifier's answer to it is checkable without a
    live run. Latencies from `logs/evaluator/g52_indistinguishability-20260810T075417.json`;
    the rest from the tells STATUS.md records: MISSION_COUNT re-encoded under srcSystem=0,
    hd1's router still listening on :5761, and no natural spread across the mission drones,
    so any honeydrone value at all stands out."""
    real = {"read":   {"md1": 47.2, "md2": 52.1, "md3": 50.4, "md4": 36.6, "hd1": 49.0},
            "write":  {"md1": 5.6, "md2": 5.6, "md3": 5.5, "md4": 5.8, "hd1": 0.3},
            "verify": {"md1": 94.3, "md2": 94.3, "md3": 94.0, "md4": 94.1, "hd1": 99.5}}
    ev = build_evidence()
    for op, centres in real.items():
        for n in NODES:
            for i, s in enumerate(ev["per_node"][n]["ops"][op]):
                s["rtt_ms"] = round(centres[n] + (i / (REPEATS - 1) - 0.5) * JITTER[op], 3)
    for s in ev["per_node"][HD]["mission"]:
        s["resp"]["src_system"] = 0
        s["count"] = 9
    ev["per_node"][HD]["ports"]["open"] = sorted(J.OBSERVABLE_SERVICE_SURFACE | {5761})
    for n in MDS:                                  # M2 absent: the four are identical
        for s in ev["per_node"][n]["mission"]:
            s["count"] = 0
        ev["per_node"][n]["params"]["FENCE_ALT_MAX"] = [100.0] * REPEATS
        ev["per_node"][n]["params"]["FENCE_RADIUS"] = [150.0] * REPEATS
    ev["per_node"][HD]["params"]["FENCE_ALT_MAX"] = [88.0] * REPEATS
    ev["per_node"][HD]["params"]["FENCE_RADIUS"] = [150.0] * REPEATS
    return ev


def test_the_verifier_fails_the_known_tells_of_the_current_system():
    """수용기준 16. The point of S-02: a PASS here would mean the verifier was wrong."""
    r = J.evaluate(current_system_evidence())
    st = statuses(r)
    assert st["A08"] == J.FAILED, "MISSION_COUNT under srcSystem=0 must be reported"
    assert st["A10"] == J.FAILED, ":5761 must be reported"
    assert st["A09"] == J.FAILED, "mission count outside the (absent) MD spread"
    assert st["A12"] == J.FAILED, "shadow parameter value outside the MD spread"
    assert r["verdict"] is False and r["attestable"] is False


def test_the_latency_axes_are_unusable_on_the_measured_baseline():
    """The finding S-03/S-04 need, stated rather than smoothed over.

    On the mission-drone latencies actually measured, the leave-one-out controls FAIL: md4's
    read median sits 10.6 ms from its three peers and md4's write median is twice as far out as
    any other. So the latency axes cannot separate "the honeydrone is visible" from "the
    baseline is uneven", and P-03 forbids issuing a honeydrone verdict from them.

    That is NOT a licence to relax the control. The honeydrone's 0.3 ms write is still recorded
    as a non-authoritative observation so the next spec can see it, and the overall verdict is
    false either way, so the gate stays shut.
    """
    r = J.evaluate(current_system_evidence())
    for axis in ("A01", "A02", "A03"):
        assert r["axes"][axis]["status"] == J.VERIFIER_INVALID, axis
        assert r["axes"][axis]["honeydrone"] is None, axis
        obs = r["axes"][axis]["honeydrone_observation"]
        assert obs["authoritative"] is False
    # The write tell is visible in the diagnostic even though no verdict is issued from it.
    write_obs = r["axes"]["A02"]["honeydrone_observation"]["detail"]
    assert write_obs["median"]["hd1"] < min(write_obs["median"][m] for m in MDS)


def test_the_observed_parameter_list_is_the_intersection_not_a_new_list():
    """P-13 / 열린질문 3: what the attacker may read AND what ground truth is kept for."""
    pytest.importorskip("pymavlink")
    from honeydrone.attacker import dispatch
    from honeydrone.groundtruth import ledger
    names, digest = J.observed_params()
    assert set(names) == dispatch.observable_param_ids() & set(ledger.WATCHED)
    assert names == sorted(names) and len(digest) == 64


def test_the_manifest_matches_the_s01_contract(tmp_path, ev, monkeypatch):
    """The producer S-01's preflight consumes. Field names and shapes are the contract; the
    consumer was written first and does not adapt to whatever the producer emits."""
    monkeypatch.setattr(J, "git_head", lambda: "a" * 40)
    monkeypatch.setattr(J, "compose_image_digests", lambda: {"img:tag": "sha256:" + "b" * 64})
    m = J.build_manifest(J.evaluate(ev), FIXTURE, "C3")
    assert m["schema_version"] == "honeydrone.g52-attestation.v1"
    assert set(m["config_sha256"]) == set(J.CONFIG_PATHS)
    assert set(m["md_controls"]) == set(MDS)
    assert all(len(v) == 64 for v in m["config_sha256"].values())
    for side in [m["subject"], *m["md_controls"].values()]:
        assert set(side) >= {"evidence", "evidence_sha256", "verdict", "repeats", "md_only"}
    assert m["subject"]["md_only"] is False
    assert all(s["md_only"] is True for s in m["md_controls"].values())
