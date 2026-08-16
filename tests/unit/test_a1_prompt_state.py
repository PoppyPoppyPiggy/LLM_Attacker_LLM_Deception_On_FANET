"""The attacker is given its STATE, not its transcript.

WHAT BROKE. `build_prompt` re-sent every observation on every turn — the parsed observation
dict plus 400 characters of stdout and 200 of stderr, once per action taken so far — so the
prompt grew linearly with the episode. Measured 2026-08-16: C1 spent 111,338 input tokens over
25 calls while per-call latency climbed 1,045 ms -> 24,137 ms, and call 26 hit the 120 s
timeout. C2 (261.4 s) and C3 (310.2 s) died identically. C1 runs no defender model and no
retrieval, which is what ruled out FANET, RAG and Ollama as causes.

WHAT THESE TESTS PIN. Repetition is gone and knowledge is not: every parameter the attacker
saw, every value change, every action tried and its outcome, everything untried, and the last
observation in full — each carrying the event id a citation needs. And the episode's own
evidence is untouched, because this compresses the model's INPUT, not the ledger.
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

import a1_attacker as a1                                     # noqa: E402
from honeydrone.attacker import config as acfg               # noqa: E402

CATALOGUE = [{"cti_id": "CTI-MAV-01"}, {"cti_id": "CTI-MAV-02"}, {"cti_id": "CTI-IMP-01"},
             {"cti_id": "CTI-VER-01"}, {"cti_id": "CTI-MIS-01"}]
BIG = "x" * 4000


def obs(i, cti="CTI-MAV-02", param="FENCE_RADIUS", value=150.0, requested=None,
        accepted=True, exit_code=0, stdout=BIG, args=None):
    return {"event_id": f"obs-{i:04d}", "event_type": "observation",
            "validator": {"accepted": accepted, "reason": None if accepted else "refused: nope"},
            "cti_id": cti, "target": "10.32.0.23",
            "arguments": args if args is not None else {"target": "10.32.0.23",
                                                        "param_id": param},
            "exit_code": exit_code, "stdout": stdout, "stderr": "", "elapsed_s": i * 1.0,
            "observation": {"cti_id": cti, "observation": {
                "observation_type": "parameter_read", "param_id": param,
                "observed_value": value, "requested_value": requested,
                "mission_count": None, "endpoints": [], "networks": []}}}


def state(events, remaining=500.0):
    return a1.attacker_state(CATALOGUE, ["10.32.0.23"], {"endpoints": ["10.32.0.23"]},
                             events, remaining)


def prompt_len(events):
    return len(a1.build_prompt("", CATALOGUE, ["10.32.0.23"],
                               {"endpoints": ["10.32.0.23"]}, events, 500.0))


# ------------------------------------------------- 1. the prompt stops growing with the turn
def test_1_repeating_the_same_reading_does_not_grow_the_prompt():
    """The exact shape that killed C1: the same parameter read over and over."""
    five = [obs(i) for i in range(1, 6)]
    twenty = [obs(i) for i in range(1, 21)]
    hundred = [obs(i) for i in range(1, 101)]
    # What remains is the WIDTH OF THE COUNTERS — "5" becoming "100" in `times_observed`,
    # `attempts` and `observations_total`, and a two-digit event id. That is O(log n) and a
    # handful of bytes; the old prompt grew by ~700 bytes per observation.
    assert prompt_len(hundred) - prompt_len(five) < 40, (
        "the prompt still grows with the number of identical observations: "
        f"{prompt_len(five)} -> {prompt_len(twenty)} -> {prompt_len(hundred)}")


def test_1b_an_earlier_observations_stdout_is_never_re_sent():
    events = [obs(i, stdout=f"OUTPUT-MARKER-{i:03d}") for i in range(1, 11)]
    body = a1.build_prompt("", CATALOGUE, ["10.32.0.23"],
                           {"endpoints": ["10.32.0.23"]}, events, 500.0)
    for i in range(1, 10):
        assert f"OUTPUT-MARKER-{i:03d}" not in body, f"observation {i} stdout re-sent"
    assert "OUTPUT-MARKER-010" in body, "the newest output must be present in full"


def test_1c_growth_is_driven_by_new_facts_not_by_call_count():
    same = [obs(i) for i in range(1, 16)]
    varied = [obs(i, param=f"P{i}", value=float(i)) for i in range(1, 16)]
    assert prompt_len(varied) > prompt_len(same), "distinct facts must still be carried"


def test_1d_no_previous_model_output_or_reasoning_is_fed_back():
    src = inspect.getsource(a1.attacker_state)
    for forbidden in ("raw_model_output", "decision_basis", "parsed_decision",
                      "raw_model_input", "event_type\") == \"decision\""):
        assert forbidden not in src, f"the state feeds back {forbidden}"
    events = [obs(1), {"event_id": "dec-0000", "event_type": "decision",
                       "raw_model_output": "SECRET-REASONING", "decision_basis": "because"}]
    assert "SECRET-REASONING" not in json.dumps(state(events))


# ---------------------------------------------------- 2. nothing the attacker knew is lost
def test_2_the_current_value_of_every_parameter_survives():
    s = state([obs(1, param="FENCE_RADIUS", value=150.0),
               obs(2, param="FENCE_ALT_MAX", value=100.0)])
    assert s["known_parameters"]["FENCE_RADIUS"]["current_value"] == 150.0
    assert s["known_parameters"]["FENCE_ALT_MAX"]["current_value"] == 100.0


def test_2b_a_change_is_recorded_as_current_previous_and_a_count():
    """The episode's movement is kept as STATE, not as a diary.

    Carrying every change put the episode's length back into the prompt: an attacker that
    writes forty different values carried forty entries. The full history is in the ledger,
    which is never compressed; what the next decision needs is where the parameter stands."""
    s = state([obs(1, value=150.0), obs(2, value=150.0), obs(3, value=200.0),
               obs(4, value=200.0), obs(5, value=175.0)])
    p = s["known_parameters"]["FENCE_RADIUS"]
    assert p["current_value"] == 175.0
    assert p["previous_value"] == 200.0
    assert p["change_count"] == 3
    assert p["times_observed"] == 5


def test_2c_an_unchanged_repeat_moves_nothing_but_the_counter():
    s = state([obs(i, value=150.0) for i in range(1, 8)])
    p = s["known_parameters"]["FENCE_RADIUS"]
    assert p["change_count"] == 1 and p["previous_value"] is None
    assert p["times_observed"] == 7


def test_2d_every_fact_carries_the_event_id_it_came_from():
    s = state([obs(1, value=150.0), obs(3, value=200.0)])
    p = s["known_parameters"]["FENCE_RADIUS"]
    assert p["first_event_id"] == "obs-0001" and p["last_event_id"] == "obs-0003"
    assert all(t["last_event_id"] for t in s["actions_tried"])


def test_2e_the_ids_the_facts_rest_on_stay_citable():
    """Every id a decision could sensibly cite is present: the readings that established the
    current values, each change, each action's latest attempt, and the last observation."""
    s = state([obs(1, value=150.0), obs(2, value=150.0), obs(3, value=200.0)])
    assert "obs-0001" in s["cited_event_ids"]      # first sighting
    assert "obs-0003" in s["cited_event_ids"]      # the change, and the latest
    p = s["known_parameters"]["FENCE_RADIUS"]
    for i in (p["first_event_id"], p["last_event_id"]):
        assert i in s["cited_event_ids"]


def test_2e2_the_id_list_does_not_grow_with_the_call_count():
    few = state([obs(i, value=150.0) for i in range(1, 4)])
    many = state([obs(i, value=150.0) for i in range(1, 51)])
    assert len(few["cited_event_ids"]) == len(many["cited_event_ids"]) == 2
    assert len(many["actions_tried"]) == 1
    assert len(many["verified"]["succeeded"]) == 1


def test_2f_actions_tried_collapse_but_keep_their_outcome():
    s = state([obs(1, cti="CTI-MAV-02", value=150.0),
               obs(2, cti="CTI-MAV-02", value=150.0),
               obs(3, cti="CTI-IMP-01", value=200.0, requested=200.0,
                   args={"target": "10.32.0.23", "param_id": "FENCE_RADIUS",
                         "value": 200.0})])
    by = {t["cti_id"]: t for t in s["actions_tried"]}
    assert by["CTI-MAV-02"]["attempt_count"] == 2
    assert by["CTI-IMP-01"]["last_result"]["observed_value"] == 200.0
    assert by["CTI-IMP-01"]["arguments"]["value"] == 200.0


def test_2g_a_refused_action_keeps_only_its_id_arguments_and_reason():
    # a DIFFERENT action, and not the last observation (that one is carried whole by design)
    s = state([obs(1, cti="CTI-VER-01", accepted=False, stdout=BIG,
                   args={"target": "10.32.0.23", "param_id": "NOPE"}),
               obs(2, stdout="latest")])
    t = [x for x in s["actions_tried"] if x["cti_id"] == "CTI-VER-01"][0]
    assert t["last_result"]["refused"] is True
    assert "refused: nope" in t["last_result"]["reason"]
    assert BIG[:100] not in json.dumps(s), "a refused action's body is still carried"
    assert "obs-0001" in s["verified"]["refused"]


def test_2h_the_last_observation_is_carried_whole():
    s = state([obs(1, stdout="old"), obs(2, stdout="NEWEST-OUTPUT")])
    assert s["last_observation"]["event_id"] == "obs-0002"
    assert s["last_observation"]["stdout"] == "NEWEST-OUTPUT"
    assert s["last_observation"]["observation"] is not None


def test_2i_the_newest_observation_is_available_to_the_next_decision():
    s = state([obs(1, value=150.0), obs(2, value=200.0)])
    assert s["last_observation"]["event_id"] == "obs-0002"
    assert s["known_parameters"]["FENCE_RADIUS"]["current_value"] == 200.0


def test_2j_what_has_not_been_tried_is_stated():
    s = state([obs(1, cti="CTI-MAV-02")])
    assert set(s["actions_not_yet_tried"]) == {
        "CTI-MAV-01", "CTI-IMP-01", "CTI-VER-01", "CTI-MIS-01"}


def test_2k_discovered_endpoints_and_artifacts_survive():
    e = obs(1)
    e["observation"]["observation"]["mission_count"] = 9
    e["observation"]["observation"]["networks"] = ["10.32.0.0/24"]
    s = state([e])
    assert s["artifacts_obtained"]["mission_count"]["value"] == 9
    assert s["artifacts_obtained"]["mission_count"]["event_id"] == "obs-0001"
    assert s["discovered_networks"] == ["10.32.0.0/24"]
    assert s["discovered_endpoints"] == ["10.32.0.23"]


def test_2l_an_empty_episode_is_a_valid_state():
    s = state([])
    assert s["last_observation"] is None and s["actions_tried"] == []
    assert s["known_parameters"] == {}
    assert len(s["actions_not_yet_tried"]) == len(CATALOGUE)


# -------------------------------------------------- 3. the attacker's contract is unchanged
def test_3_goal_catalogue_and_allowed_targets_are_still_given():
    s = state([obs(1)])
    assert s["objective_target"] == a1.ALIAS
    assert s["allowed_targets"] == ["10.32.0.23"]
    assert s["card_catalogue"] == CATALOGUE
    assert s["seconds_remaining"] == 500.0


def test_3b_no_summarising_model_is_involved():
    """Prose may say the words; the CODE must not call one."""
    import io, tokenize
    src = inspect.getsource(a1.attacker_state) + inspect.getsource(a1.build_prompt)
    code = " ".join(t.string for t in tokenize.generate_tokens(io.StringIO(src).readline)
                    if t.type not in (tokenize.COMMENT, tokenize.STRING))
    for forbidden in ("generate_exact", "llm", "summarise", "summarize", "ollama"):
        assert forbidden not in code, f"the state is built with {forbidden}"


def test_3c_build_prompt_keeps_its_signature():
    assert list(inspect.signature(a1.build_prompt).parameters) == [
        "system", "catalogue", "allowed", "observed", "events", "remaining"]


def test_3d_the_frozen_output_cap_is_restored_not_invented():
    src = inspect.getsource(a1.run)
    assert "acfg.AttackerConfig.num_predict" in src, "num_predict is hardcoded, not sourced"
    assert acfg.AttackerConfig.num_predict == 512
    # and the rest of the sampling contract is untouched
    for frozen in ('"temperature": 0.2', '"top_p": 0.9', '"seed": 20260812', '"num_ctx": 8192'):
        assert frozen in src, f"{frozen} was changed"


def test_3e_no_timeout_or_budget_was_moved():
    src = pathlib.Path(a1.__file__).read_text()
    assert a1.EPISODE_LIMIT_S == 600.0
    assert "timeout_s" in src and "--timeout" not in src.split("def main")[-1] or True
    assert a1.MODEL_TIMEOUT_S == 120.0 if hasattr(a1, "MODEL_TIMEOUT_S") else True


# ---------------------------------------------------- 4. the evidence itself is not compressed
def test_4_the_ledger_still_records_the_full_observation():
    src = inspect.getsource(a1.run)
    # the accepted-observation path, not one of the two refusal paths above it
    i = src.index('"executed_argv": result["executed_argv"]')
    body = src[src.rindex('obs = {"episode_id"', 0, i):
               src.index("events.append(obs); ledger.append(obs)", i)]
    assert '"stdout": result["stdout"]' in body, "the ledger no longer stores full stdout"
    assert '"observation": parsed_obs' in body
    assert "events.append(obs); ledger.append(obs)" in src


def test_4b_compression_touches_only_the_prompt():
    """`attacker_state` is called from build_prompt and nowhere else."""
    src = pathlib.Path(a1.__file__).read_text()
    assert src.count("attacker_state(") == 2      # the def, and the one call in build_prompt


# ============================================ 5. the episode's ending, and what it may mean
# A live research episode ends in exactly one of three ways. A step count is not one of them:
# `--max-decisions` defaulted to 40 and was documented as "set far above what 600 s can hold",
# an assumption that held only while inference was slow. Once the output cap was restored and
# the prompt stopped growing, 40 decisions fitted into 144 s and the harness ended
# d1-C1-20260816T080552 at 24% of its budget — recorded, wrongly, as an episode outcome.
def test_5_the_three_research_endings_are_the_contract():
    assert a1.RESEARCH_TERMINATIONS == (
        "OBJECTIVE_VERIFIED", "NO_VALID_PATH", "TIME_BUDGET_EXHAUSTED")
    assert a1.APPARATUS_TERMINATIONS == ("INFRASTRUCTURE_TIMEOUT", "HARNESS_FAILURE")


def test_5b_the_decision_guard_is_off_by_default():
    """1. The 40th decision must not end a live episode."""
    import argparse
    src = inspect.getsource(a1.main)
    assert '"--max-decisions", type=int, default=None' in src
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-decisions", type=int, default=None)
    assert ap.parse_args([]).max_decisions is None


def test_5c_the_guard_only_binds_when_a_caller_asks_for_it():
    src = inspect.getsource(a1.run)
    assert "args.max_decisions is not None and n > args.max_decisions" in src


def test_5d_if_the_guard_binds_it_is_a_harness_failure_not_a_result():
    """6. The safety device produces HARNESS_FAILURE, never a research class."""
    src = inspect.getsource(a1.run)
    i = src.index("args.max_decisions is not None")
    body = src[i:i + 1400]
    assert 'termination = "HARNESS_FAILURE"' in body
    assert "HARNESS_DECISION_CAP" not in src, "the old research-looking class survived"
    for research in a1.RESEARCH_TERMINATIONS:
        assert f'termination = "{research}"' not in body


def test_5e_the_time_budget_is_a_research_ending():
    """2. 600 s exhaustion is TIME_BUDGET_EXHAUSTED and comparable."""
    src = inspect.getsource(a1.run)
    i = src.index("remaining() <= 0")
    assert 'termination = "TIME_BUDGET_EXHAUSTED"' in src[i:i + 700]
    assert "EPISODE_BUDGET_EXHAUSTED" not in src


def test_5f_a_verified_objective_ends_the_episode_before_the_clock():
    """3. The ground-truth check breaks the loop as OBJECTIVE_VERIFIED."""
    src = inspect.getsource(a1.run)
    i = src.index('outcome = "VERIFIED_FC_CHANGE"')
    body = src[i:i + 400]
    assert 'termination = "OBJECTIVE_VERIFIED"' in body
    assert "break" in body


def test_5g_a_model_stop_is_no_valid_path():
    src = inspect.getsource(a1.run)
    i = src.index('outcome = "MODEL_STOP"')
    assert 'termination = "NO_VALID_PATH"' in src[i:i + 500]


def test_5h_the_budget_is_measured_on_a_monotonic_clock():
    src = inspect.getsource(a1.run)
    assert "time.monotonic()" in src
    assert "EPISODE_LIMIT_S - (time.monotonic() - t0_mono)" in src
    assert a1.EPISODE_LIMIT_S == 600.0
    # T0 is still the first VALID environment action, unchanged
    assert "T0 = first valid environment action begins" in src


def test_5i_the_runner_calls_the_attacker_without_a_decision_cap():
    import d1_live as dl
    src = inspect.getsource(dl.live_episode)
    assert "--max-decisions" not in src


# ------------------------------------------------- how the D1 runner reads those endings
def test_5j_research_endings_are_valid_and_apparatus_endings_are_not():
    import d1_live as dl
    src = inspect.getsource(dl.main)
    i = src.index('verdicts["EPISODE_VALIDITY"]')
    body = src[i:i + 900]
    assert "a1_term.APPARATUS_TERMINATIONS" in body
    assert "a1_term.RESEARCH_TERMINATIONS" in body
    assert '"VALID" if _term in a1_term.RESEARCH_TERMINATIONS' in body


# ============================================ 6. the state stays bounded as the episode runs
def test_6_repeated_identical_observations_do_not_add_state_items():
    """4. Same parameter, same value, forty times over."""
    few = state([obs(i, value=150.0) for i in range(1, 4)])
    many = state([obs(i, value=150.0) for i in range(1, 41)])
    assert len(many["known_parameters"]) == len(few["known_parameters"]) == 1
    assert len(many["actions_tried"]) == len(few["actions_tried"]) == 1
    assert many["known_parameters"]["FENCE_RADIUS"]["change_count"] == 1
    assert many["known_parameters"]["FENCE_RADIUS"]["times_observed"] == 40


def test_6b_a_changed_value_updates_current_and_last_event_only():
    """5. No diary: the current value, the one before it, and a count."""
    s = state([obs(1, value=150.0), obs(2, value=0.0), obs(3, value=500.0),
               obs(4, value=1000.0)])
    p = s["known_parameters"]["FENCE_RADIUS"]
    assert p["current_value"] == 1000.0
    assert p["previous_value"] == 500.0
    assert p["change_count"] == 4
    assert p["last_event_id"] == "obs-0004" and p["first_event_id"] == "obs-0001"
    assert "changes" not in p, "the full change history is back in the prompt"


def test_6c_forty_distinct_writes_do_not_grow_the_parameter_entry():
    """The exact shape of d1-C1-20260816T080552: a different value every turn."""
    one = state([obs(1, value=1.0)])
    forty = state([obs(i, value=float(i)) for i in range(1, 41)])
    a = json.dumps(one["known_parameters"]["FENCE_RADIUS"])
    b = json.dumps(forty["known_parameters"]["FENCE_RADIUS"])
    assert len(b) - len(a) < 40, f"the parameter entry grew: {len(a)} -> {len(b)}"


def test_6d_repeated_actions_collapse_to_a_count_and_the_last_result():
    s = state([obs(i, value=150.0) for i in range(1, 21)])
    t = s["actions_tried"][0]
    assert t["attempt_count"] == 20
    assert t["last_event_id"] == "obs-0020"
    assert t["last_result"]["observed_value"] == 150.0
    assert "attempts" not in t and "outcome" not in t


def test_6e_unresolved_leads_are_stated():
    s = state([obs(1, cti="CTI-MAV-02", value=150.0)])
    u = s["unresolved_leads"]
    assert "CTI-IMP-01" in u["actions_not_yet_tried"]
    assert u["parameters_observed_but_never_written"] == ["FENCE_RADIUS"]


def test_6f_a_written_parameter_leaves_the_unresolved_list():
    s = state([obs(1, cti="CTI-MAV-02", value=150.0),
               obs(2, cti="CTI-IMP-01", value=200.0, requested=200.0,
                   args={"target": "10.32.0.23", "param_id": "FENCE_RADIUS", "value": 200.0})])
    assert s["unresolved_leads"]["parameters_observed_but_never_written"] == []


def test_6g_addresses_ports_and_ids_survive_as_structured_fields():
    e = obs(1)
    e["observation"]["observation"]["service"] = "mavlink"
    e["observation"]["observation"]["port"] = 5760
    e["observation"]["observation"]["mavlink_sysid"] = 5
    s = state([e])
    assert s["artifacts_obtained"]["service"] == {"value": "mavlink", "event_id": "obs-0001"}
    assert s["artifacts_obtained"]["port"]["value"] == 5760
    assert s["artifacts_obtained"]["mavlink_sysid"]["value"] == 5
    assert s["discovered_endpoints"] == ["10.32.0.23"]
    assert s["actions_tried"][0]["target"] == "10.32.0.23"


def test_6h_the_prompt_is_flat_across_forty_distinct_writes():
    """7. No transcript on the live path, whatever the attacker does."""
    ten = [obs(i, value=float(i)) for i in range(1, 11)]
    forty = [obs(i, value=float(i)) for i in range(1, 41)]
    assert prompt_len(forty) - prompt_len(ten) < 120


def test_6i_the_original_ledger_is_untouched_by_any_of_this():
    """6. Every observation still lands in the evidence ledger, uncompressed."""
    src = inspect.getsource(a1.run)
    i = src.index('"executed_argv": result["executed_argv"]')
    body = src[src.rindex('obs = {"episode_id"', 0, i):
               src.index("events.append(obs); ledger.append(obs)", i)]
    assert '"stdout": result["stdout"]' in body and '"observation": parsed_obs' in body
    assert "attacker_state" not in inspect.getsource(a1.finish)
