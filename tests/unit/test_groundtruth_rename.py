"""The ground-truth package rename, and the single pinned file that could not follow it.

`honeydrone.evaluator` never held an LLM evaluator; it is the deterministic collector and event
ledger `docs/RESEARCH_CONTRACT.md` §5 keeps. The rename to `honeydrone.groundtruth` is a naming
fix, not a behaviour change — so the tests here are about NAMES and IDENTITY, not about what the
collector computes.

The exception is `scripts/fanet_inventory.py`: one of the 22 files the FANET baseline manifest
pins by SHA-256. Rewriting a pinned file to tidy an import would invalidate the baseline every
live run verifies against, so it keeps its bytes and a deprecation alias keeps it working.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

SUBMODULES = ("event_ledger", "groundtruth", "ledger", "research_log", "secret_guard", "verify")


def _grep(pattern: str, *paths: str) -> list[str]:
    r = subprocess.run(["grep", "-rlE", pattern, *paths, "--include=*.py", "--include=*.sh",
                        "--include=Makefile"], cwd=ROOT, capture_output=True, text=True)
    return [f for f in r.stdout.split() if "__pycache__" not in f
            and not f.startswith("archive/")]


# ------------------------------------------------------------------- 1. the package moved
def test_1_the_groundtruth_package_is_the_real_one():
    from honeydrone import groundtruth
    p = pathlib.Path(groundtruth.__file__).parent
    assert p.name == "groundtruth"
    for m in SUBMODULES:
        assert (p / f"{m}.py").exists(), m


def test_1b_no_llm_evaluator_code_exists_under_it():
    from honeydrone import groundtruth
    src = " ".join((pathlib.Path(groundtruth.__file__).parent / f"{m}.py").read_text()
                   for m in SUBMODULES)
    for forbidden in ("posterior", "belief_score", "llm_judge", "generate_exact"):
        assert forbidden not in src, f"{forbidden} in the ground-truth collector"


# --------------------------------------------------- 2. the alias is an alias, not a copy
def test_2_the_alias_resolves_to_the_same_module_objects():
    import honeydrone.evaluator as alias
    from honeydrone import groundtruth
    for m in SUBMODULES:
        assert getattr(alias, m) is getattr(groundtruth, m), m


@pytest.mark.parametrize("m", SUBMODULES)
def test_2b_submodule_imports_resolve_to_one_object(m):
    a = __import__(f"honeydrone.evaluator.{m}", fromlist=[m])
    b = __import__(f"honeydrone.groundtruth.{m}", fromlist=[m])
    assert a is b, f"two module objects for {m}: state would diverge"


# ------------------------------------------------- 3. exactly one thing may use the alias
def test_3_only_the_pinned_file_imports_the_deprecated_name():
    users = _grep(r"honeydrone\.evaluator|from \.\.?evaluator", "src", "scripts", "tests")
    users = [u for u in users if u != "src/honeydrone/evaluator/__init__.py"
             and u != "tests/unit/test_groundtruth_rename.py"]
    assert users == ["scripts/fanet_inventory.py"], (
        f"the deprecated alias gained importers: {users}")


def test_3b_the_pinned_file_still_matches_the_baseline_manifest():
    bl = json.loads((ROOT / "FANET_BASELINE_MANIFEST.json").read_text())
    import hashlib
    for rel, want in bl["core_files"].items():
        got = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        assert got == want, f"baseline core file changed: {rel}"


def test_3c_every_other_runtime_import_uses_the_new_name():
    users = _grep(r"honeydrone\.groundtruth", "src", "scripts")
    assert len(users) >= 8, f"the rename did not reach the runtime: {users}"
    assert "scripts/d1_live.py" not in _grep(r"honeydrone\.evaluator", "scripts")


# ------------------------------------------------------ 4. the old log paths are untouched
def test_4_historical_evidence_paths_are_not_renamed():
    """`logs/evaluator/**` is past evidence. Its name is wrong and it stays."""
    assert (ROOT / "logs/evaluator").exists(), "historical evidence tree was moved"
    from honeydrone import paths
    assert paths.EVALUATOR_EVIDENCE.name == "evaluator"
    assert any(p.name == "evaluator" for p in paths.LEGACY_EVENTS_PATHS[0].parents)


def test_4b_no_manifest_was_rewritten_to_match_the_new_name():
    for m in ROOT.glob("*.json"):
        body = m.read_text()
        assert "honeydrone/groundtruth" not in body, (
            f"{m.name} was rewritten; historical manifests record what ran, not what is")
