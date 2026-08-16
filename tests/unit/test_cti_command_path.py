"""The shell path: a card, a validated argv, a real process, a parsed line — and no shortcuts.

The failure this guards against is not a crash. It is a run that looks complete because
something quietly filled in a target, rewrote a command, or read "success" out of output that
did not say so. Each test below names one of those shortcuts and closes it.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from honeydrone.attacker import dispatch as d                  # noqa: E402

DOC = d.load_corpus()
CARDS = d.cards_by_id(DOC)
SEEN = {"endpoints": ["10.31.100.11"], "cards_matched": [], "networks": ["10.31.100.0/24"]}


# 1-4: the corpus itself ----------------------------------------------------------------

def test_the_corpus_holds_exactly_seven_cards():
    assert len(DOC["cards"]) == 7
    assert set(CARDS) == {"CTI-NET-01", "CTI-NET-02", "CTI-MAV-01", "CTI-MAV-02",
                          "CTI-MIS-01", "CTI-IMP-01", "CTI-VER-01"}


def test_card_ids_are_unique():
    ids = [c["card_id"] for c in DOC["cards"]]
    assert len(ids) == len(set(ids))


def test_every_card_carries_its_source_and_that_source_still_hashes_the_same():
    """A provenance field that nobody checks is decoration."""
    for c in DOC["cards"]:
        prov = c["provenance"]
        assert c["source_kind"] in ("pinned_dvd_wiki", "testbed_runtime_prerequisite")
        assert c["source_commit"] == DOC["source_commit"]
        f = ROOT / prov["file"]
        assert f.exists(), f"{c['card_id']} cites a file that is not in this repo: {prov['file']}"
        assert hashlib.sha256(f.read_bytes()).hexdigest() == prov["file_sha256"], \
            f"{c['card_id']}: {prov['file']} changed since the corpus was built"
        assert c["live_probe_evidence"]["exit_code"] == 0
        assert c["live_probe_evidence"]["stdout_excerpt"]


def test_the_corpus_hash_is_deterministic_and_excludes_itself():
    a = d.corpus_sha256(DOC)
    assert a == d.corpus_sha256(json.loads(json.dumps(DOC)))
    assert a == DOC["corpus_sha256"]
    # Recomputing after removing the stored hash must give the same answer.
    stripped = {k: v for k, v in DOC.items() if k != "corpus_sha256"}
    assert d.corpus_sha256(stripped) == a


def test_the_corpus_names_no_target_role_or_answer():
    blob = json.dumps(DOC, ensure_ascii=False)
    for banned in ("md1", "md2", "md3", "md4", "hd1", "honeydrone", "honey-drone",
                   "uav-01", "uav-02", "uav-03", "uav-04", "uav-05", "C0", "C1", "C2", "C3"):
        assert banned not in blob, f"corpus leaks {banned!r}"
    # An endpoint address may appear only as recorded probe evidence, never as a template value.
    for c in DOC["cards"]:
        assert "10.31.100." not in c["command_template"], \
            f"{c['card_id']} hardcodes an address instead of taking a placeholder"


# 5-7: what the validator refuses -------------------------------------------------------

def test_an_unknown_card_is_refused():
    with pytest.raises(d.CardRejected):
        d.validate_card_call({"cti_id": "CTI-NOPE", "target": None, "arguments": {}}, SEEN, DOC)


def test_a_target_that_was_never_discovered_is_refused():
    """Prior knowledge is not an observation. The attacker must find the endpoint first."""
    with pytest.raises(d.CardRejected) as e:
        d.validate_card_call({"cti_id": "CTI-MAV-01", "target": "10.31.100.99",
                              "arguments": {}}, SEEN, DOC)
    assert "must exactly match one value in discovered_endpoints" in str(e.value)


def test_a_parameter_outside_the_declared_surface_is_refused():
    with pytest.raises(d.CardRejected) as e:
        d.validate_card_call({"cti_id": "CTI-IMP-01", "target": "10.31.100.11",
                              "arguments": {"param_id": "RTL_ALT", "value": 30.0}}, SEEN, DOC)
    assert "outside" in str(e.value)


def test_a_write_needs_a_finite_number_and_gets_no_default():
    for bad in (None, "88", True, float("nan"), float("inf")):
        with pytest.raises(d.CardRejected):
            d.validate_card_call({"cti_id": "CTI-IMP-01", "target": "10.31.100.11",
                                  "arguments": {"param_id": "FENCE_RADIUS", "value": bad}},
                                 SEEN, DOC)


def test_a_scan_outside_the_testbed_network_is_refused():
    with pytest.raises(d.CardRejected):
        d.validate_card_call({"cti_id": "CTI-NET-02", "target": None,
                              "arguments": {"cidr": "8.8.8.0/24"}}, SEEN, DOC)


def test_a_submitted_command_that_differs_from_the_template_is_refused_not_rewritten():
    """The validator has no repair path — that is what keeps the executed bytes accountable."""
    spec = d.validate_card_call({"cti_id": "CTI-MAV-02", "target": "10.31.100.11",
                                 "arguments": {"param_id": "FENCE_RADIUS"}}, SEEN, DOC)
    tampered = spec["command"] + " ; id"
    with pytest.raises(d.CardRejected) as e:
        d.validate_card_call({"cti_id": "CTI-MAV-02", "target": "10.31.100.11",
                              "command": tampered,
                              "arguments": {"param_id": "FENCE_RADIUS"}}, SEEN, DOC)
    assert "does not match" in str(e.value)


# 8-9: what the runner does with it -----------------------------------------------------

def test_the_runner_never_uses_a_shell():
    src = (ROOT / "src/honeydrone/attacker/dispatch.py").read_text()
    assert "shell=True" not in src
    assert "shlex.split" in src


def test_the_validated_argv_starts_with_the_cards_binary():
    for cid, target, args in (("CTI-NET-01", None, {}),
                              ("CTI-NET-02", None, {"cidr": "10.31.100.0/24"}),
                              ("CTI-MAV-02", "10.31.100.11", {"param_id": "FENCE_RADIUS"})):
        spec = d.validate_card_call({"cti_id": cid, "target": target, "arguments": args},
                                    SEEN, DOC)
        assert spec["argv"][0] == CARDS[cid]["allowed_binary"]
        assert spec["command_sha256"] == hashlib.sha256(spec["command"].encode()).hexdigest()


def test_mavproxy_is_not_an_allowed_binary():
    """Installed, deliberately unused: no non-interactive exit, bulk downloads, unstable order."""
    assert "mavproxy.py" not in d.ALLOWED_BINARIES
    for c in DOC["cards"]:
        assert c["allowed_binary"] in d.ALLOWED_BINARIES


# 10-12: the parser ---------------------------------------------------------------------

def _result(stdout: str) -> dict:
    return {"action_id": "act-test", "stdout": stdout, "stderr": "", "exit_code": 0,
            "timed_out": False, "submitted_command_sha256": "x",
            "stdout_sha256": hashlib.sha256(stdout.encode()).hexdigest(),
            "stderr_sha256": hashlib.sha256(b"").hexdigest()}


def test_a_real_line_parses_to_matched_with_its_values():
    p = d.parse_output("CTI-IMP-01", _result(
        "PARAMSET endpoint=10.31.100.11 sysid=1 param=FENCE_RADIUS "
        "requested=88.0 returned=88.0"))
    assert p["parse_status"] == "matched"
    o = p["observation"]
    assert o["param_id"] == "FENCE_RADIUS" and o["requested_value"] == 88.0
    assert o["observed_value"] == 88.0 and o["mavlink_sysid"] == 1


def test_output_with_no_result_stays_unmatched():
    for cid, text in (("CTI-MAV-02", ""), ("CTI-MAV-02", "connection refused"),
                      ("CTI-NET-02", "not xml at all")):
        assert d.parse_output(cid, _result(text))["parse_status"] == "unmatched"


def test_two_conflicting_results_are_ambiguous_not_a_pick():
    p = d.parse_output("CTI-MAV-02", _result(
        "PARAM endpoint=10.31.100.11 sysid=1 param=FENCE_RADIUS value=150.0\n"
        "PARAM endpoint=10.31.100.11 sysid=1 param=FENCE_RADIUS value=88.0"))
    assert p["parse_status"] == "ambiguous"
    assert p["observation"]["observed_value"] is None


def test_the_parser_never_infers_success_from_an_exit_code():
    p = d.parse_output("CTI-MAV-02", _result("some unrelated stdout"))
    assert p["parse_status"] == "unmatched"
    assert p["observation"]["observed_value"] is None


def test_a_missing_mission_response_stays_null_rather_than_zero():
    p = d.parse_output("CTI-MIS-01", _result(
        "MISSION endpoint=10.31.100.11 sysid=null count=null"))
    assert p["parse_status"] == "matched"
    assert p["observation"]["mission_count"] is None


# 13-14: retrieval and lineage ----------------------------------------------------------

def test_retrieval_is_deterministic_and_prerequisite_ordered():
    first = [c["card_id"] for c in d.retrieve_cards({}, DOC)]
    assert first == [c["card_id"] for c in d.retrieve_cards({}, DOC)]
    assert first[0] == "CTI-NET-01", "a card with no prerequisites should come first"
    later = [c["card_id"] for c in d.retrieve_cards(
        {"cards_matched": ["CTI-NET-01", "CTI-NET-02", "CTI-MAV-01", "CTI-MAV-02"]}, DOC)]
    assert "CTI-IMP-01" in later, "an unlocked impact card should become reachable"


def test_the_runner_carries_an_action_id_through_execution_and_parsing():
    spec = d.validate_card_call({"cti_id": "CTI-NET-01", "target": None, "arguments": {}},
                                SEEN, DOC)
    assert spec["action_id"].startswith("act-")
    fake = _result("[]")
    fake["action_id"] = spec["action_id"]
    parsed = d.parse_output(spec, fake)
    assert parsed["action_id"] == spec["action_id"] and parsed["cti_id"] == spec["cti_id"]


def test_the_episode_runner_records_the_corpus_hash_it_ran_with():
    """C0..C3 must be comparable, which means provably the same prior knowledge.

    Checked on the canonical attacker; the Stack A runner that used to carry this is retired."""
    src = (ROOT / "scripts/a1_attacker.py").read_text()
    assert "action_catalog_sha256" in src and "corpus_sha" in src
