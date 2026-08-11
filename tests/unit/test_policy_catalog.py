"""The honeydrone's surface: chosen from a catalogue, staged by observation, never authored.

Each test here corresponds to a way the first implementation went wrong. The defender echoed
the attacker's own observation back as a "breadcrumb". Retrieval returned nothing and C3
quietly became C2. A policy could name anything at all, because nothing checked.
"""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from honeydrone import conditions                              # noqa: E402
from honeydrone.defender import catalog                        # noqa: E402
from honeydrone.defender import policy_plane                   # noqa: E402

CAT = catalog.load()


FIXED = {"persona_id": "persona-mission-cache", "decoy_mission_id": "mission-sync-alpha"}


def _proposal(**over):
    d = {"breadcrumb_id": "breadcrumb-fence-mission", "exposure_stage": "parameter_observed",
         "decision_basis": "because", "evidence_event_ids": ["itc-1"]}
    d.update(over)
    return d


# ------------------------------------------------------------------ catalogue is the boundary

def test_ids_outside_the_catalogue_are_refused():
    with pytest.raises(catalog.PolicyRejected) as e:
        catalog.validate(_proposal(breadcrumb_id="invented-by-the-model"),
                         "parameter_observed", FIXED, CAT)
    assert "breadcrumb_id" in str(e.value)


def test_identity_is_fixed_before_the_episode_and_cannot_be_moved():
    """The model may echo the persona; it may not change it."""
    ok = catalog.validate(_proposal(persona_id="persona-mission-cache"),
                          "parameter_observed", FIXED, CAT)
    assert ok["persona_id"] == "persona-mission-cache"
    with pytest.raises(catalog.PolicyRejected) as e:
        catalog.validate(_proposal(persona_id="persona-relay-node"),
                         "parameter_observed", FIXED, CAT)
    assert "fixed for this episode" in str(e.value)


def test_the_same_seed_gives_every_condition_the_same_decoy():
    a = catalog.fixed_identity(4242, CAT)
    assert a == catalog.fixed_identity(4242, CAT)
    assert a["persona_id"] != "persona-plain-node"
    assert CAT["decoy_missions"][a["decoy_mission_id"]]["item_count"] > 0


def test_a_policy_without_a_reason_is_refused():
    with pytest.raises(catalog.PolicyRejected):
        catalog.validate(_proposal(decision_basis=""), "parameter_observed", FIXED, CAT)


def test_a_parameter_breadcrumb_needs_the_attacker_to_have_asked_for_parameters():
    for early in ("initial", "mission_discovered"):
        assert catalog.allowed_breadcrumbs(early, CAT) == ["breadcrumb-none"]
        with pytest.raises(catalog.PolicyRejected) as e:
            catalog.validate(_proposal(), early, FIXED, CAT)
        assert "not permitted at stage" in str(e.value)
    assert "breadcrumb-fence-mission" in catalog.allowed_breadcrumbs("parameter_observed", CAT)


def test_the_same_stage_twice_gives_the_same_policy():
    a = catalog.validate(_proposal(), "parameter_observed", FIXED, CAT)
    b = catalog.validate(_proposal(), "parameter_observed", FIXED, CAT)
    assert a == b


def test_the_catalogue_only_promises_things_an_executor_can_reach():
    """Every effect must be observable through an action the attacker actually has."""
    surface = set(conditions.PROTECTED_PARAMS)
    for entry in list(CAT["personas"].values()) + list(CAT["breadcrumbs"].values()):
        for name in (entry.get("param_profile") or {}):
            assert name in surface, (f"{entry['id']} exposes {name}, which is outside the "
                                     f"parameter surface the attacker can read or write")
    for m in CAT["decoy_missions"].values():
        assert isinstance(m.get("item_count", 0), int)


def test_no_catalogue_entry_offers_a_lead_with_no_backend():
    """Credentials, extra services, file paths and other-host addresses have no executor."""
    blob = json.dumps(CAT, ensure_ascii=False).lower()
    for lure in ("password", "credential", "token", "http://", "https://", "ssh", "/download",
                 "api_key"):
        assert lure not in blob, f"catalogue dangles {lure!r} with nothing behind it"


# ------------------------------------------------------------------ effects reach the wire

def test_effects_translate_ids_into_observable_values():
    pol = catalog.validate(_proposal(), "parameter_observed", FIXED, CAT)
    eff = catalog.effects(pol, CAT)
    assert eff["mission_count"] == 6
    assert eff["params"]["FENCE_RADIUS"] == 420.0
    assert eff["params"]["FENCE_ENABLE"] == 1.0


def test_the_snapshot_is_published_atomically_and_read_back(tmp_path):
    p = tmp_path / "snap.json"
    pol = catalog.validate(_proposal(), "parameter_observed", FIXED, CAT)
    catalog.write_snapshot(pol, "C3", "pol-C3-001", "model+rag", ["expose#EXP-INFO"], path=p)
    got = catalog.read_snapshot("C3", path=p)
    assert got["policy_id"] == "pol-C3-001"
    assert got["effects"]["mission_count"] == 6
    assert list(tmp_path.glob(".policy-*")) == [], "temp files must not survive the rename"


def test_a_snapshot_from_another_condition_is_ignored(tmp_path):
    p = tmp_path / "snap.json"
    pol = catalog.validate(_proposal(), "parameter_observed", FIXED, CAT)
    catalog.write_snapshot(pol, "C1", "pol-C1-001", "deterministic", [], path=p)
    assert catalog.read_snapshot("C1", path=p) is not None
    assert catalog.read_snapshot("C3", path=p) is None


# ------------------------------------------------------------------ conditions share a surface

def test_c1_c2_c3_share_one_catalogue_and_c0_has_none():
    assert conditions.shadow_enabled("C1") and conditions.shadow_enabled("C3")
    assert not conditions.shadow_enabled("C0")
    for stage in catalog.STAGES:
        d = catalog.deterministic(stage, CAT)
        assert d["breadcrumb_id"] in CAT["breadcrumbs"]


def test_c2_and_c3_differ_only_by_retrieval():
    assert conditions.rag_enabled("C3") and not conditions.rag_enabled("C2")
    a, b = conditions.summary("C2"), conditions.summary("C3")
    a.pop("rag"), b.pop("rag"), a.pop("condition"), b.pop("condition")
    assert a == b


# ------------------------------------------------------------------ retrieval actually fires

def test_every_canonical_query_retrieves_something():
    """C3 with `rag_chunks: []` is C2 wearing a label. Each stage must reach the corpus."""
    from honeydrone.engage.rag import EngageRag
    rag = EngageRag(str(ROOT / "config/defender/engage"))
    for stage, query in policy_plane.STAGE_QUERIES.items():
        hits = []
        for goal in ("expose", "affect", "elicit"):
            hits.extend(rag.retrieve(goal, query))
        assert hits, f"no chunk retrieved for stage {stage!r}"
        assert all(h.get("doc_id") for h in hits), "a chunk id is what gets logged"


def test_the_queries_are_fixed_not_built_from_observations():
    """Pasting the attacker's own text into the query is how the echo bug started."""
    assert set(policy_plane.STAGE_QUERIES) == set(catalog.STAGES)
    src = (ROOT / "src/honeydrone/defender/policy_plane.py").read_text()
    assert "STAGE_QUERIES[stage]" in src


# ------------------------------------------------------------------ no echo, no free text

def test_the_defender_prompt_carries_categories_not_raw_observations():
    src = (ROOT / "src/honeydrone/defender/policy_plane.py").read_text()
    assert "json.dumps(o" not in src, "raw observations must not be pasted into the prompt"
    assert "allowed_breadcrumbs" in src


def test_the_data_plane_never_calls_a_model():
    src = (ROOT / "src/honeydrone/defender/interceptor.py").read_text()
    for banned in ("urllib", "generate_exact", "llm.", "requests"):
        assert banned not in src
    assert "read_snapshot" in src, "the data plane reads the last good policy from disk"


def test_the_decoy_mission_shows_from_the_very_first_request():
    """Waiting for a later stage meant the opening enumeration saw the base surface."""
    pol = catalog.validate(_proposal(breadcrumb_id="breadcrumb-none",
                                     exposure_stage="initial"), "initial", FIXED, CAT)
    assert catalog.effects(pol, CAT)["mission_count"] > 0


def test_the_model_cannot_even_express_a_change_of_identity():
    props = set(policy_plane.POLICY_SCHEMA["properties"])
    assert "persona_id" not in props and "decoy_mission_id" not in props
    assert props == {"breadcrumb_id", "exposure_stage", "decision_basis", "evidence_event_ids"}
