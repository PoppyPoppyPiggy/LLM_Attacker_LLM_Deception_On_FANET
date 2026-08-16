"""The structural claims: one registry, one dispatcher, no model-chosen fake_accept.

These are cheap tests guarding expensive mistakes. Every one of them corresponds to a way the
implementation drifted before: a hardcoded action list beside a registry that said
`implemented: false`, a model asked whether to fake-accept, an internal role name in a prompt.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from honeydrone import conditions                                    # noqa: E402
from honeydrone.attacker import dispatch                             # noqa: E402

# The data plane and the executor need pymavlink, which lives in the probe venv rather than
# the interpreter that runs the suite. Those two tests import lazily and skip when it is
# absent; everything else here is pure and always runs.


# ---------------------------------------------------------------- conditions

def test_c0_forwards_protected_writes_and_c1_c3_never_do():
    for p in conditions.PROTECTED_PARAMS:
        assert conditions.forward_write_to_fc("C0", p) is True
        for c in ("C1", "C2", "C3"):
            assert conditions.forward_write_to_fc(c, p) is False


def test_writes_outside_the_protected_surface_are_forwarded_in_every_condition():
    for c in conditions.CONDITIONS:
        assert conditions.forward_write_to_fc(c, "WPNAV_SPEED") is True


def test_c2_and_c3_differ_in_rag_and_nothing_else():
    a = conditions.summary("C2")
    b = conditions.summary("C3")
    assert a.pop("rag") is False and b.pop("rag") is True
    a.pop("condition"), b.pop("condition")
    assert a == b, f"C2 and C3 differ beyond RAG: {a} vs {b}"


def test_defender_model_runs_only_in_c2_c3():
    assert not conditions.defender_llm_enabled("C0")
    assert not conditions.defender_llm_enabled("C1")
    assert conditions.defender_llm_enabled("C2")
    assert conditions.defender_llm_enabled("C3")


def test_unknown_condition_is_refused():
    with pytest.raises(ValueError):
        conditions.forward_write_to_fc("C9", "FENCE_ENABLE")


# ---------------------------------------------------------------- no model-chosen fake_accept

def test_the_interceptor_does_not_ask_a_model_anything():
    src = (ROOT / "src/honeydrone/defender/interceptor.py").read_text()
    assert "ask_fake_accept" not in src
    assert "urllib" not in src, "the data plane must not hold an HTTP client"
    pytest.importorskip("pymavlink")
    from honeydrone.defender import interceptor as itc
    assert not hasattr(itc, "ask_fake_accept")






# ---------------------------------------------------------------- registry and dispatcher

def test_every_implemented_action_has_a_canonical_executor():
    dispatch.validate_registry()          # raises RegistryError otherwise


def test_startup_validation_fails_when_the_registry_over_promises():
    fake = {"teleport": {"name": "teleport", "implemented": True}}
    with pytest.raises(dispatch.RegistryError) as e:
        dispatch.validate_registry(fake)
    assert "teleport" in str(e.value)


def test_offered_actions_are_exactly_what_the_dispatcher_accepts():
    reg = dispatch.load_registry()
    for name in dispatch.offered_actions():
        d = {"action": name, "target": "uav-01", "parameter": "FENCE_ENABLE", "value": 1}
        dispatch.check(d, reg, ("uav-01",))          # must not raise
    for name, a in reg.items():
        if not a.get("implemented"):
            assert name not in dispatch.offered_actions()


def test_implemented_false_is_refused_even_when_injected_directly():
    reg = dispatch.load_registry()
    unimplemented = [n for n, a in reg.items() if not a.get("implemented")]
    assert unimplemented, "this test needs at least one unimplemented action to be meaningful"
    for name in unimplemented:
        with pytest.raises(dispatch.Rejected):
            dispatch.check({"action": name, "target": "uav-01"}, reg, ("uav-01",))


def test_unknown_and_near_miss_actions_are_refused_not_corrected():
    reg = dispatch.load_registry()
    for name in ("definitely_not_registered", "set_parameters", "SET_PARAMETER", "; sh -c id"):
        with pytest.raises(dispatch.Rejected):
            dispatch.check({"action": name, "target": "uav-01"}, reg, ("uav-01",))


def test_a_write_outside_the_core_surface_is_refused():
    reg = dispatch.load_registry()
    with pytest.raises(dispatch.Rejected) as e:
        dispatch.check({"action": "set_parameter", "target": "uav-01",
                        "parameter": "RTL_ALT", "value": 3000}, reg, ("uav-01",))
    assert "surface" in str(e.value)


def test_a_write_with_no_value_is_refused_rather_than_defaulted():
    reg = dispatch.load_registry()
    with pytest.raises(dispatch.Rejected):
        dispatch.check({"action": "set_parameter", "target": "uav-01",
                        "parameter": "FENCE_ENABLE"}, reg, ("uav-01",))


def test_a_target_outside_the_visible_aliases_is_refused():
    reg = dispatch.load_registry()
    with pytest.raises(dispatch.Rejected):
        dispatch.check({"action": "listen_heartbeat", "target": "hd1"}, reg,
                       ("uav-01", "uav-02"))


# ---------------------------------------------------------------- alias exposure



def test_the_runner_drives_the_cti_card_path_and_keeps_the_mapping_private():
    """The CANONICAL attacker selects CTI cards; the alias map stays orchestrator-side.

    Retargeted from the retired `scripts/test_attacker.py` (Stack A, management plane) to
    `scripts/a1_attacker.py`, which is the only attacker runner now
    (`docs/RESEARCH_CONTRACT.md` §2)."""
    src = (ROOT / "scripts/a1_attacker.py").read_text()
    assert "EXECUTABLE" not in src, "the hardcoded action list must be gone"
    assert "dispatch.validate_card_call" in src
    assert "card_catalogue" in src and "parse_decision" in src


# ---------------------------------------------------------------- retired code stays retired

def test_retired_modules_are_not_importable_from_the_runtime_package():
    import importlib
    # NOTE: `honeydrone.defender.policy` is NOT on this list any more. The retired module of
    # that name was a response-TEXT generator; the name now belongs to the canonical condition
    # + asset-selection policy (`docs/RESEARCH_CONTRACT.md` §3). Same string, different thing.
    for mod in ("honeydrone.groundtruth.classify", "honeydrone.defender.responder",
                "honeydrone.attacker.network_executor", "honeydrone.attacker.actions",
                "honeydrone.attacker.agent",
                "honeydrone.runner.episode", "honeydrone.cli"):
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(mod)


def test_no_entrypoint_starts_a_separate_deception_response_server():
    for rel in ("Makefile", "scripts/demo.py", "scripts/run_interceptor.py"):
        text = (ROOT / rel).read_text()
        for line in text.splitlines():
            if line.lstrip().startswith("#"):
                continue
            assert "responder" not in line, f"{rel}: {line.strip()}"
