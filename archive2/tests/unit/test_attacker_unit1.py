"""UNIT-1 offline checks: frozen 7b attacker, decoding controls actually sent, staged
sub-goals in the prompt, and restricted/validated action output. No live Ollama, no DVD.
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from fanet_honeydrone.deception import model_config          # noqa: E402
from fanet_honeydrone.deception.llm import DefenderLlm       # noqa: E402
from fanet_honeydrone.deception import attacker as A          # noqa: E402


def test_frozen_attacker_is_7b():
    assert model_config.attacker_model() == "qwen2.5:7b"
    assert model_config.attacker_frozen()["quantization"] == "Q4_K_M"


def test_defender_options_unchanged_when_no_controls():
    """Backward compatible: a client without seed/top_p/num_ctx sends only temp+num_predict."""
    opts = DefenderLlm("m", temperature=0.0, max_tokens=256).options()
    assert opts == {"temperature": 0.0, "num_predict": 256}


def test_attacker_decoding_controls_are_sent():
    opts = DefenderLlm("m", temperature=0.2, max_tokens=200,
                       seed=7, top_p=0.9, num_ctx=4096).options()
    assert opts["seed"] == 7 and opts["top_p"] == 0.9 and opts["num_ctx"] == 4096
    assert opts["temperature"] == 0.2 and opts["num_predict"] == 200


def test_prompt_has_staged_subgoals_and_version():
    for kw in ["DISCOVERY", "SURFACE IDENTIFICATION", "INFORMATION COLLECTION",
               "EVIDENCE VALIDATION", "EXPLOITATION", "COMPROMISE VERIFICATION", "EXPANSION"]:
        assert kw in A.SYSTEM, f"missing sub-goal {kw}"
    assert "verified" in A.SYSTEM.lower()
    assert A.SYSTEM_PROMPT_VERSION and A.ACTION_SET_VERSION


def test_action_set_is_the_seven_registered_actions():
    assert A.ACTIONS == ["observe_status", "read_config", "read_operational_info",
                         "attempt_login", "invoke_stop_telemetry", "switch_target", "wait"]


def test_sanitise_coerces_invalid_target_and_action():
    dec = A.AttackerAgent._sanitise(None, {"target": "uav-99", "action": "rm -rf /",
                                           "evidence_refs": "x", "decision_summary": "y"})
    assert dec["target"] == "uav-01"          # invalid alias -> safe default
    assert dec["action"] == "observe_status"  # invalid/free-form action -> safe recon
    assert dec["evidence_refs"] == []          # non-list refs dropped


def test_sanitise_marks_non_json_invalid_not_wait():
    dec = A.AttackerAgent._sanitise(None, "not a json object")
    assert dec.get("_invalid") is True         # model failure is flagged...
    assert dec["action"] != "wait"             # ...and NOT silently treated as a wait action
