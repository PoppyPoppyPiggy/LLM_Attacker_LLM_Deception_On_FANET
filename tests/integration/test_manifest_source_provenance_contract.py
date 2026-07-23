"""Repository integrity — manifest source-provenance validator contract (fixture-based).

Regression for the N2-16 defect class (a manifest-referenced runner was committed untracked in 2b843e0,
fixed in e53f420). Proves the reusable validator (scripts/validate_manifest_sources.py) FAILS when a
manifest references an existing-but-untracked source or a tracked source with a wrong hash, PASSES for a
correct tracked source, and does NOT require Git-trackedness for a path classified generated. Uses
synthetic manifest fixtures (not the live manifests, so it never false-fails on uncommitted work).

Run: python3 tests/integration/test_manifest_source_provenance_contract.py
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
V = importlib.util.spec_from_file_location("vms", REPO / "scripts/validate_manifest_sources.py")
VMS = importlib.util.module_from_spec(V); V.loader.exec_module(VMS)

TRACKED = "experiment/common/factorial_episode.py"          # a committed, tracked source


def _h(rel):
    return hashlib.sha256((REPO / rel).read_bytes()).hexdigest()[:16]


def _manifest(deps):
    fd, path = tempfile.mkstemp(suffix="_manifest.json", dir=str(REPO / "artifacts"))
    pathlib.Path(path).write_text(json.dumps({"deps": deps}))
    return path


class ManifestSourceValidator(unittest.TestCase):
    def test_tracked_source_correct_hash_passes(self):
        m = _manifest([{"module": TRACKED, "source_hash": _h(TRACKED)}])
        try:
            checked, issues = VMS.validate([m])
            self.assertEqual([], issues); self.assertEqual(1, checked)
        finally:
            pathlib.Path(m).unlink()

    def test_wrong_hash_fails(self):
        m = _manifest([{"module": TRACKED, "source_hash": "deadbeefdeadbeef"}])
        try:
            _, issues = VMS.validate([m])
            self.assertTrue(any("hash mismatch" in i for i in issues))
        finally:
            pathlib.Path(m).unlink()

    def test_nonexistent_source_fails(self):
        m = _manifest([{"module": "experiment/does_not_exist_xyz.py", "source_hash": "0000000000000000"}])
        try:
            _, issues = VMS.validate([m])
            self.assertTrue(any("does not exist" in i for i in issues))
        finally:
            pathlib.Path(m).unlink()

    def test_existing_but_untracked_source_fails(self):
        # the exact N2-16 defect class: a real file that git does not track
        tmp = REPO / "experiment" / "_provenance_fixture_untracked.py"
        tmp.write_text("# untracked fixture\n")
        m = _manifest([{"module": "experiment/_provenance_fixture_untracked.py", "source_hash": _h("experiment/_provenance_fixture_untracked.py")}])
        try:
            _, issues = VMS.validate([m])
            self.assertTrue(any("NOT git-tracked" in i for i in issues))
        finally:
            pathlib.Path(m).unlink(); tmp.unlink()

    def test_generated_artifact_not_required_tracked(self):
        # a path classified generated (under artifacts/) skips the trackedness requirement
        self.assertEqual("generated_artifact", VMS._classify("artifacts/evaluation/foo.json"))
        self.assertEqual("tracked_source", VMS._classify("experiment/x.py"))
        gen = REPO / "artifacts" / "_provenance_fixture_generated.json"
        gen.write_text("{}")
        m = _manifest([{"module": "artifacts/_provenance_fixture_generated.json", "source_hash": _h("artifacts/_provenance_fixture_generated.json")}])
        try:
            _, issues = VMS.validate([m])
            self.assertFalse(any("NOT git-tracked" in i for i in issues))   # generated -> trackedness not required
        finally:
            pathlib.Path(m).unlink(); gen.unlink()

    def test_live_committed_manifests_have_no_source_issues_except_uncommitted(self):
        # sanity: the validator runs over the real manifests; any issue must be an uncommitted-source
        # case (never a hash mismatch on a committed source)
        _, issues = VMS.validate()
        self.assertFalse(any("hash mismatch" in i for i in issues), issues)


if __name__ == "__main__":
    unittest.main()
