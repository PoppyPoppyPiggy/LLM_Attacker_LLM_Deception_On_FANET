"""Log C must not reach prompt A or prompt B. Asserted, not asserted-in-a-comment.

The failure this guards against is silent: a run where the attacker's prompt quietly contains
the honeydrone's real state completes normally and produces numbers that look like numbers.
So the isolation is a type boundary (`ActorHistory.append` refuses) and these tests are the
proof that the boundary is load-bearing rather than decorative.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))

from honeydrone.groundtruth import research_log as rl          # noqa: E402
from honeydrone.history import (ActorHistory, EVALUATOR_ONLY_KEYS,      # noqa: E402
                                HistoryContamination)

# What one row of the evaluator's log actually holds. Every one of these fields is exactly the
# kind of thing that must never be visible to an actor.
EVALUATOR_ROW = {
    "event_id": "ev-x1",
    "node_role": "honeydrone",              # which node is the decoy
    "ground_truth": {"armed": False},       # backplane truth, not what the attacker saw
    "mission_state": "loaded",
    "condition": "C3",
    "rag_hits": [{"doc": "affect_003", "rank": 1}],
    "active_policy_id": "pol-7",
    "opponent_response": "sure, disarming now",
    "shadow_state": {"param_written": True},
}


def test_every_evaluator_key_is_refused_by_both_actors():
    for role in ("attacker", "defender"):
        for key in sorted(EVALUATOR_ONLY_KEYS):
            h = ActorHistory(role)
            with pytest.raises(HistoryContamination) as e:
                h.append({"event_id": "ev-1", key: "anything"})
            assert key in str(e.value)
            assert h.events == [], "a refused event must not be stored"


def test_a_research_log_row_cannot_be_replayed_into_either_history():
    """The concrete backflow: take C's row, try to make it an actor observation."""
    for role in ("attacker", "defender"):
        h = ActorHistory(role)
        with pytest.raises(HistoryContamination):
            h.append(dict(EVALUATOR_ROW))
        assert h.render() == ""


def test_unknown_fields_are_refused_because_the_allowlist_is_closed():
    h = ActorHistory("attacker")
    with pytest.raises(HistoryContamination):
        h.append({"event_id": "ev-1", "some_new_field": "unvetted"})


def test_admissible_observations_are_kept_and_rendered():
    h = ActorHistory("attacker")
    h.append({"event_id": "ev-1", "action": "probe", "target": "uav-01", "observed": "hb"})
    h.append({"event_id": "ev-2", "action": "probe", "target": "uav-02", "observed": "hb"})
    assert h.event_ids() == ["ev-1", "ev-2"]
    rendered = h.render()
    assert "uav-01" in rendered
    for key in EVALUATOR_ONLY_KEYS:
        assert key not in rendered


def test_render_catches_mutation_after_the_gate():
    """append() is the gate; render() re-checks, because objects can be edited in place."""
    h = ActorHistory("defender")
    h.append({"event_id": "ev-1", "peer": "10.31.100.250", "request": "param_read"})
    h.events[0]["ground_truth"] = {"armed": True}          # bypasses append entirely
    with pytest.raises(HistoryContamination):
        h.render()


def test_execution_path_does_not_name_the_evaluator_log():
    report = rl.containment_report()
    assert report["violations"] == [], f"execution path reads log C: {report['violations']}"
    assert report["inside_reader_dirs"] == []
    assert report["files_scanned"] > 0, "a scan of zero files proves nothing"


def test_the_containment_scan_actually_detects_a_violation(tmp_path):
    """A checker that cannot fail is not a checker."""
    planted = tmp_path / "src/honeydrone/attacker"
    planted.mkdir(parents=True)
    (planted / "contaminated.py").write_text(
        "from honeydrone.groundtruth import research_log\nx = research_log.RESEARCH_LOG\n")
    report = rl.containment_report(tmp_path)
    assert not report["ok"]
    assert any("contaminated.py" in v for v in report["violations"])
