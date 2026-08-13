"""Three defects, one file: the target contract, what a read means, and policy churn.

Each of these was observed in a real 60-second run, not imagined. The attacker spent 26 of 28
turns refused for writing `host:port` while the refusal never said what shape was expected. A
single targeted read was being called an enumeration and, worse, was the only thing that moved
the exposure stage at all. And the policy plane answered the same stage nineteen times in a
minute, each answer identical and each one a model call.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from honeydrone.attacker import dispatch as d                   # noqa: E402
from honeydrone.defender import catalog                         # noqa: E402
from honeydrone.defender import policy_plane                    # noqa: E402

SEEN = {"endpoints": ["10.31.100.11", "10.31.100.15"], "cards_matched": [], "networks": []}


# --------------------------------------------------------------- target contract (1-6)

def test_a_bare_address_from_the_discovered_set_validates():
    spec = d.validate_card_call({"cti_id": "CTI-MAV-01", "target": "10.31.100.11",
                                 "arguments": {"port": 5760}}, SEEN)
    assert spec["arguments"]["target"] == "10.31.100.11"


def test_host_and_port_in_the_target_field_is_refused():
    with pytest.raises(d.CardRejected) as e:
        d.validate_card_call({"cti_id": "CTI-MAV-01", "target": "10.31.100.11:5760",
                              "arguments": {"port": 5760}}, SEEN)
    assert "must not include a scheme, path or port" in str(e.value)


def test_the_command_itself_may_carry_host_and_port():
    """The template joins them; only the `target` field must stay a bare address."""
    spec = d.validate_card_call({"cti_id": "CTI-MAV-01", "target": "10.31.100.11",
                                 "arguments": {"port": 5760}}, SEEN)
    assert "10.31.100.11:5760" in spec["command"]


def test_a_port_other_than_the_service_port_is_refused():
    with pytest.raises(d.CardRejected):
        d.validate_card_call({"cti_id": "CTI-MAV-01", "target": "10.31.100.11",
                              "arguments": {"port": 22}}, SEEN)


def test_the_refusal_names_the_endpoints_the_attacker_has_actually_found():
    with pytest.raises(d.CardRejected) as e:
        d.validate_card_call({"cti_id": "CTI-MAV-01", "target": "10.31.100.99",
                              "arguments": {}}, SEEN)
    msg = str(e.value)
    assert "10.31.100.11" in msg and "10.31.100.15" in msg
    assert "arguments.port" in msg


def test_the_validator_does_not_repair_the_target():
    """No stripping, no nearest match — the shape stays the model's responsibility."""
    src = (ROOT / "src/honeydrone/attacker/dispatch.py").read_text()
    for repair in (".replace(':5760'", ".rstrip(':5760')", "difflib", "startswith(t)"):
        assert repair not in src
    with pytest.raises(d.CardRejected):
        d.validate_card_call({"cti_id": "CTI-MAV-01", "target": "10.31.100.11:5760",
                              "arguments": {}}, SEEN)


# --------------------------------------------------------------- exposure stages (7-11)

def _interceptor(condition="C1"):
    pytest.importorskip("pymavlink")
    from honeydrone.defender.interceptor import Interceptor
    from honeydrone.defender.shadow import ShadowState
    return Interceptor(0, 0, ShadowState(node="hd1"), condition)


def _session(itc):
    """S-03 moved the request path into a per-connection session; the stage state it advances
    still belongs to the node. Neither socket is touched by the frames these tests send: the
    upstream link is not connected, so a forwarded frame fails closed and is logged as that."""
    from honeydrone.defender.interceptor import _Session
    return _Session(itc, None)


class _Msg:
    def __init__(self, t, pid=""):
        self._t, self.param_id = t, pid

    def get_type(self):
        return self._t

    def get_msgbuf(self):
        return b""


def test_a_targeted_read_moves_the_stage_to_parameter_observed():
    itc = _interceptor()
    assert itc.exposure == "initial"
    _session(itc)._from_attacker(_Msg("PARAM_REQUEST_READ", "FENCE_RADIUS"), b"")
    assert itc.exposure == "parameter_observed"


def test_a_bulk_list_reaches_the_same_stage():
    itc = _interceptor()
    _session(itc)._from_attacker(_Msg("PARAM_REQUEST_LIST"), b"")
    assert itc.exposure == "parameter_observed"


def test_a_write_moves_the_stage_to_write_seen():
    itc = _interceptor()
    itc.exposure = "parameter_observed"
    itc._advance("write_seen")
    assert itc.exposure == "write_seen"


def test_a_read_after_a_fake_accept_holds_the_stage_and_records_the_recheck():
    itc = _interceptor()
    itc.exposure = "write_seen"
    itc.shadow.apply_write("FENCE_RADIUS", 88.0)
    _session(itc)._from_attacker(_Msg("PARAM_REQUEST_READ", "FENCE_RADIUS"), b"")
    assert itc.exposure == "write_seen", "re-checking must not walk the stage backwards"
    assert any(e.get("kind") == "repeated_verification" for e in itc.events)


def test_the_runtime_carries_no_killchain_labels():
    """K1..K5 classify behaviour after the fact; the data plane must not hold one."""
    for rel in ("src/honeydrone/defender/interceptor.py",
                "src/honeydrone/defender/policy_plane.py",
                "src/honeydrone/defender/catalog.py"):
        for line in (ROOT / rel).read_text().splitlines():
            code = line.split("#", 1)[0]
            for label in ('"K1"', '"K2"', '"K3"', '"K4"', '"K5"'):
                assert label not in code, f"{rel}: {line.strip()}"


def test_the_stage_vocabulary_says_observed_not_enumerated():
    assert catalog.STAGES == ("initial", "mission_discovered", "parameter_observed", "write_seen")
    for rel in ("src/honeydrone/defender/catalog.py",
                "src/honeydrone/defender/policy_plane.py",
                "src/honeydrone/defender/interceptor.py",
                "config/defender/policy_catalog.yaml"):
        assert "params_enumerated" not in (ROOT / rel).read_text()


# --------------------------------------------------------------- policy churn (12-16)

def test_the_plane_only_calls_the_model_on_a_real_stage_change():
    src = (ROOT / "src/honeydrone/defender/policy_plane.py").read_text()
    assert "if changed:" in src
    assert 'previous.get("exposure_stage") == stage' in src


def test_post_t0_updates_are_capped_at_one_per_stage():
    assert policy_plane.PolicyPlane.MAX_POST_T0_UPDATES == 3
    assert len(catalog.STAGES) - 1 == policy_plane.PolicyPlane.MAX_POST_T0_UPDATES


def test_the_same_stage_twice_produces_no_second_call():
    plane = policy_plane.PolicyPlane.__new__(policy_plane.PolicyPlane)
    plane.snapshot = {"exposure_stage": "parameter_observed", "policy_id": "pol-x"}
    plane.post_t0_updates = 0
    plane.ledger = None
    calls = []
    plane._log = lambda *a, **k: calls.append(a)
    policy_plane.PolicyPlane._update(plane, [], "parameter_observed")
    assert plane.post_t0_updates == 0, "an unchanged stage must not consume an update"


def test_c2_runs_the_model_without_retrieval_and_c3_with_it():
    from honeydrone import conditions
    assert conditions.defender_llm_enabled("C2") and conditions.defender_llm_enabled("C3")
    assert not conditions.rag_enabled("C2") and conditions.rag_enabled("C3")
    assert set(policy_plane.STAGE_QUERIES) == set(catalog.STAGES)
