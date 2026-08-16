"""A verification read that reports nothing is not a verification.

WHAT BROKE. `CTI-VER-01` answers on the wire with

    READBACK endpoint=10.32.0.23 param=FENCE_RADIUS values=[200.0, 200.0, 200.0] consistent=True

and `dispatch.parse_output` fills `observed_values` and `consistent` — but not the singular
`observed_value`, because that card's pattern has no such group. Every consumer reads the
singular field. Measured on d1-C1-20260816T082620 and d1-C3-20260816T084349: after the opening
read, EVERY later parameter observation carried `observed_value=None`, so the attacker's own
state, the defender's view and the deception match were all blind to the attacker's readbacks.

The wire carried the value the whole time. `dispatch.py` is a frozen attacker-cognition file
and is untouched; the value is derived from the samples the endpoint actually sent.
"""
from __future__ import annotations

import glob
import inspect
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import a1_attacker as a1                                     # noqa: E402
import d1_live as dl                                         # noqa: E402
from honeydrone import observation as obsv                    # noqa: E402
from honeydrone.attacker import dispatch                      # noqa: E402
from honeydrone.defender import state                         # noqa: E402
from honeydrone import paths as hpaths

REAL = "READBACK endpoint=10.32.0.23 param=FENCE_RADIUS values=[200.0, 200.0, 200.0] consistent=True"


# ------------------------------------------- 1. a real readback yields its number
def test_1_a_real_readback_response_yields_the_value():
    parsed = dispatch.parse_output("CTI-VER-01", {"stdout": REAL + "\n"})
    f = parsed["observation"]
    assert f["observed_values"] == [200.0, 200.0, 200.0] and f["consistent"] is True
    assert obsv.scalar_value(f) == 200.0


def test_1b_the_sealed_episodes_readbacks_are_now_readable():
    """Replayed from evidence, not from a fixture. Not modified — read only."""
    seen = 0
    for eid in ("d1-C1-20260816T082620", "d1-C3-20260816T084349"):
        hits = glob.glob(str(ROOT / f"logs/attacker/{eid}/10-episode/*/events.jsonl"))
        if not hits:
            continue
        for line in open(hits[0]):
            e = json.loads(line)
            if e.get("cti_id") != "CTI-VER-01":
                continue
            f = (e.get("observation") or {}).get("observation") or {}
            assert f.get("observed_value") is None, "the sealed record is what it was"
            if f.get("consistent") is True:
                assert obsv.scalar_value(f) is not None
                seen += 1
    if not seen:
        pytest.skip("no sealed readbacks available")


# ------------------------------------------- 2. a bad response keeps its None
@pytest.mark.parametrize("fields", [
    {},
    {"observed_values": [], "consistent": True},
    {"observed_values": [200.0, 150.0], "consistent": False},
    {"observed_values": [200.0, 150.0], "consistent": True},      # flag contradicts the samples
    {"observed_values": ["not-a-number"], "consistent": True},
    {"observed_values": [200.0, 200.0], "consistent": None},
])
def test_2_an_unusable_readback_stays_unmeasured(fields):
    assert obsv.scalar_value(fields) is None


def test_2b_an_unparsed_response_is_not_promoted():
    parsed = dispatch.parse_output("CTI-VER-01", {"stdout": "garbage\n"})
    assert parsed["parse_status"] != "matched"
    assert obsv.scalar_value(parsed["observation"]) is None


def test_2c_disagreeing_samples_are_never_resolved_in_favour_of_one():
    """`consistent=True` beside differing samples is a contradiction, not a value."""
    assert obsv.scalar_value({"observed_values": [1.0, 2.0, 1.0], "consistent": True}) is None


# ------------------------------------------- 3. the ground-truth channel stays out
def test_3_the_derivation_reads_only_the_observation():
    src = inspect.getsource(obsv.scalar_value) + inspect.getsource(obsv)
    for forbidden in ("ground_truth", "gt_", "5762", "fc_ip", "GT_PROBE", "restore"):
        assert forbidden not in src, f"the readback value could come from {forbidden}"
    assert list(inspect.signature(obsv.scalar_value).parameters) == ["fields"]


def test_3b_the_attackers_state_never_touches_the_backplane():
    src = inspect.getsource(a1.attacker_state)
    for forbidden in ("ground_truth", "gt-", "5762", "GT_PROBE"):
        assert forbidden not in src


def test_3c_ground_truth_events_are_not_observations():
    """A gt event is a different event_type and cannot enter the observation tables."""
    src = inspect.getsource(a1.attacker_state)
    assert 'e.get("event_type") == "observation"' in src


# ------------------------------------------- 4. the value reaches the next model input
def _obs(i, values, consistent=True, param="FENCE_RADIUS"):
    return {"event_id": f"obs-{i:04d}", "event_type": "observation",
            "validator": {"accepted": True}, "cti_id": "CTI-VER-01", "target": "10.32.0.23",
            "arguments": {"target": "10.32.0.23", "param_id": param},
            "exit_code": 0, "stdout": "", "stderr": "", "elapsed_s": float(i),
            "observation": {"observation": {
                "observation_type": "parameter_readback", "param_id": param,
                "observed_value": None, "observed_values": values,
                "consistent": consistent, "requested_value": None,
                "mission_count": None, "endpoints": [], "networks": []}}}


def test_4_a_readback_after_a_write_reaches_the_attackers_next_input():
    st = a1.attacker_state([{"cti_id": "CTI-VER-01"}], ["10.32.0.23"],
                           {"endpoints": []},
                           [_obs(1, [200.0, 200.0, 200.0])], 500.0)
    p = st["known_parameters"]["FENCE_RADIUS"]
    assert p["current_value"] == 200.0
    assert p["last_event_id"] == "obs-0001"
    assert st["last_observation"]["event_id"] == "obs-0001"


def test_4b_an_inconsistent_readback_does_not_become_a_current_value():
    st = a1.attacker_state([], ["10.32.0.23"], {"endpoints": []},
                           [_obs(1, [200.0, 150.0], consistent=False)], 500.0)
    assert st["known_parameters"] == {}


def test_4c_the_recorded_ledger_path_sees_the_readback_too():
    """`sanitize_event` reads A1 ledger entries; the LIVE defender path (`d1_event`) reads
    MAVLink messages off its own parser and never sees a card id at all, so it has no readback
    to lose. Both are checked here so the distinction stays explicit."""
    ev = {"event_type": "observation", "event_id": "obs-0001",
          "validator": {"accepted": True}, "cti_id": "CTI-VER-01", "arguments": {},
          "observation": {"observation": {"param_id": "FENCE_RADIUS",
                                          "observed_value": None,
                                          "observed_values": [90.0, 90.0],
                                          "consistent": True,
                                          "observation_type": "parameter_readback"}},
          "elapsed_s": 1.0}
    s = state.sanitize_event(ev)
    assert s["observed"]["observed_value"] == 90.0
    st = state.intruder_state([s])
    assert st["parameters_touched"][0]["current_value"] == 90.0
    # the live path is driven by msgids, not by cards
    assert state.d1_event(ev, 1) is None


def test_4d_the_evaluator_counts_a_readback_as_an_observation():
    src = inspect.getsource(dl.lineage)
    assert "obsv.scalar_value(f)" in src
    assert 'f.get("observed_value") is not None' not in src


# ------------------------------------------- 5. the attacker's contract did not move
def test_5_the_frozen_cognition_files_are_untouched():
    d1 = json.loads(hpaths.manifest(dl.UPSTREAM["d1_simple_offline_pass"]).read_text())
    recorded = d1["upstream"]["frozen_attacker"]
    for rel in ("config/attacker/a1_system_prompt.txt", "config/attacker/cti_corpus.json",
                "src/honeydrone/attacker/dispatch.py"):
        assert dl.sha(ROOT / rel) == recorded[rel], f"{rel} changed"


def test_5b_the_card_pattern_itself_was_not_rewritten():
    src = inspect.getsource(dispatch)
    assert 'values=\\[(?P<observed_values>[^\\]]*)\\] ' in src
    assert "CTI-VER-01" in dispatch._LINE


def test_5c_the_action_catalogue_is_unchanged():
    doc = json.loads((ROOT / "config/attacker/cti_corpus.json").read_text())
    ids = sorted(c["card_id"] for c in doc["cards"])
    assert "CTI-VER-01" in ids and len(ids) == len(set(ids))
    assert dl.sha(ROOT / "config/attacker/cti_corpus.json") == \
        json.loads(hpaths.manifest(dl.UPSTREAM["d1_simple_offline_pass"]).read_text())[
            "upstream"]["frozen_attacker"]["config/attacker/cti_corpus.json"]


def test_5d_the_attacker_prompt_is_unchanged():
    assert dl.sha(ROOT / "config/attacker/a1_system_prompt.txt") == \
        json.loads(hpaths.manifest(dl.UPSTREAM["d1_simple_offline_pass"]).read_text())[
            "upstream"]["frozen_attacker"]["config/attacker/a1_system_prompt.txt"]
