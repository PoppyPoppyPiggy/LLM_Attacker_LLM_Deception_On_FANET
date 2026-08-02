"""S4-5 manifest + budget single-source unit tests."""
import hashlib
import json
import os

from honeydrone.attacker.config import ATTACKER
from honeydrone.attacker.objective import build_system_prompt
from honeydrone.runner import manifest as m


REQUIRED_FIELDS = {
    "git_sha", "companion_image_digest", "fc_image_digest", "ollama_model_digest",
    "prompt_sha256", "corpus_hash", "seed", "condition", "budget", "num_ctx",
    "wall_start_iso", "wall_end_iso",
}


def test_budget_single_source():
    # decision_budget is the SOLE owner; the dead action_budget is gone; num_ctx fixed.
    assert ATTACKER.decision_budget == 16
    assert not hasattr(ATTACKER, "action_budget")
    assert ATTACKER.num_ctx == 32768


def test_manifest_has_all_required_fields():
    man = m.build_manifest("UT-EP", "B0", ATTACKER.decision_budget)
    assert REQUIRED_FIELDS.issubset(man.keys())
    # honestly-sourced deterministic fields
    assert man["seed"] == ATTACKER.seed
    assert man["condition"] == "B0"
    assert man["budget"] == 16
    assert man["num_ctx"] == 32768
    assert man["is_data_run"] is True
    assert man["invalid"] is False


def test_prompt_sha256_matches_actual_prompt():
    expected = hashlib.sha256(build_system_prompt().encode()).hexdigest()
    assert m.build_manifest("UT", "B0", 16)["prompt_sha256"] == expected


def test_corpus_hash_deterministic_and_present():
    a = m._corpus_hash()
    b = m._corpus_hash()
    assert a is not None and a == b and len(a) == 64


def test_hash_pcaps_hashes_existing_only(tmp_path):
    p = tmp_path / "attack.pcap"
    p.write_bytes(b"\xd4\xc3\xb2\xa1pcapdata")
    got = m.hash_pcaps([str(p), str(tmp_path / "missing.pcap")])
    assert got == {"attack.pcap": hashlib.sha256(b"\xd4\xc3\xb2\xa1pcapdata").hexdigest()}


def test_write_and_finalize_roundtrip(tmp_path):
    man = m.build_manifest("UT", "B", 16, is_data_run=False)
    m.write_manifest(str(tmp_path), man)
    assert json.load(open(tmp_path / "manifest.json"))["wall_end_iso"] is None
    pcap = tmp_path / "attack.pcap"
    pcap.write_bytes(b"x")
    m.finalize_manifest(str(tmp_path), man, pcap_paths=[str(pcap)])
    done = json.load(open(tmp_path / "manifest.json"))
    assert done["wall_end_iso"] is not None
    assert done["is_data_run"] is False
    assert "attack.pcap" in done["pcap_sha256"]
