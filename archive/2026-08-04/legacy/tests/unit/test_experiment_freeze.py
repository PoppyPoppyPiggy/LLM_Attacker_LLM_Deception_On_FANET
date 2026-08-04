"""UNIT-0 verification: the experiment freeze config parses, is internally consistent,
matches the model source-of-truth, and its manifest hash verifies.

Pure stdlib (no yaml/network). Frozen results are NOT touched by these tests.
"""
import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LABELS = json.loads((REPO / "config/experiment/condition_labels.json").read_text())
FREEZE = json.loads((REPO / "config/experiment/experiment_freeze.json").read_text())


def _load_freeze_manifest_module():
    spec = importlib.util.spec_from_file_location(
        "freeze_manifest", REPO / "scripts/experiment/freeze_manifest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_condition_labels_parse():
    assert LABELS["invariants"]["one_semantic_one_meaning"] is True
    assert set(LABELS["namespaces"]) == {"primary_deception", "baseline", "component_eval"}


def test_one_semantic_id_one_meaning():
    """Every semantic_id is globally unique and maps to exactly one meaning."""
    seen = {}
    for ns in LABELS["namespaces"].values():
        for c in ns["conditions"]:
            sid = c["semantic_id"]
            assert sid not in seen, f"duplicate semantic_id {sid}"
            seen[sid] = c["meaning"]
    assert len(seen) == 9  # 4 primary + 1 baseline + 4 component_eval


def test_legacy_labels_unique_within_namespace():
    for name, ns in LABELS["namespaces"].items():
        legacy = [c["legacy_label"] for c in ns["conditions"]]
        assert len(legacy) == len(set(legacy)), f"duplicate legacy label in {name}"


def test_namespaces_disjoint_semantic_ids():
    id_sets = [{c["semantic_id"] for c in ns["conditions"]}
               for ns in LABELS["namespaces"].values()]
    for i in range(len(id_sets)):
        for j in range(i + 1, len(id_sets)):
            assert id_sets[i].isdisjoint(id_sets[j])


def test_primary_deception_axis_mapping():
    prim = {c["semantic_id"]: c["legacy_label"]
            for c in LABELS["namespaces"]["primary_deception"]["conditions"]}
    assert prim == {"PASSIVE": "C0", "STATIC": "C1", "LLM_HISTORY": "C2", "LLM_RAG": "C3"}


def test_system_a_and_b_roles_separated():
    fi = FREEZE["frozen_inputs"]
    assert fi["primary_system"]["id"] == "SYSTEM_A"
    assert fi["secondary_system"]["id"] == "SYSTEM_B"
    # System B is explicitly barred from being real-compromise evidence.
    assert "NEVER" in fi["secondary_system"]["prohibition"]


def test_models_match_source_of_truth():
    """Actual model doc (configs/models.yaml) == frozen model config; no substitution."""
    yaml_text = (REPO / "configs/models.yaml").read_text()
    att = FREEZE["frozen_inputs"]["models"]["attacker"]["model"]
    dfd = FREEZE["frozen_inputs"]["models"]["defender"]["model"]
    # Attacker refrozen 14b -> 7b on 2026-08-01 (see manifest.refreeze_history).
    assert att == "qwen2.5:7b" and dfd == "qwen2.5:0.5b"
    assert att in yaml_text and dfd in yaml_text


def test_attacker_refreeze_recorded():
    """The 14b->7b refreeze is recorded and the retired Unit-0 hash is preserved."""
    man = FREEZE["manifest"]
    assert man["previous_config_sha256"] == \
        "d4d2737fa17f1e81d3cb40bc5569be08fce49e679e5bfdf0bb59f00143dee128"
    rh = man["refreeze_history"]
    assert any(r["item"] == "attacker_model" and r["before"] == "qwen2.5:14b"
               and r["after"] == "qwen2.5:7b" for r in rh)
    assert man["config_sha256"] != man["previous_config_sha256"]


def test_offboard_vs_edge_claim_distinguished():
    fi = FREEZE["frozen_inputs"]
    assert fi["models"]["inference_location"].startswith("OFF_BOARD")
    assert fi["edge_deployment_claim"]["status"] == "UNVERIFIED"


def test_freeze_manifest_hash_verifies():
    mod = _load_freeze_manifest_module()
    assert FREEZE["manifest"]["config_sha256"] != "PENDING_GENERATE"
    assert mod.verify() is True
    assert mod.compute_hash() == FREEZE["manifest"]["config_sha256"]
