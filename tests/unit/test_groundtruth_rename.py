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
from honeydrone import paths as hpaths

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


# EVERY core file must be present and hash exactly. There is no exception list, deliberately.
#
# On 2026-08-16 the cleanup deleted `ALGORITHMS.md` as a historical document and this test was
# briefly given a declared-retirement escape hatch so the suite would stay green. That was the
# wrong instinct twice over. `ALGORITHMS.md` is not a document the baseline happens to mention,
# it is one of the 22 artifacts `FANET_BASELINE_MANIFEST.json` HASHES, and `d1_live.precheck`
# re-hashes all 22 and asserts the count — so deleting it did not weaken a test, it BLOCKED the
# live experiment path (episode d1-C3-20260816T114953, `BLOCKED: FileNotFoundError`). The file
# was restored byte-for-byte from git and the escape hatch removed with it.
#
# THE RULE THIS ENCODES: a file the baseline pins is evidence, not prose, whatever its
# extension. Retiring one means taking a NEW baseline and re-pinning `d1_live.UPSTREAM` — a
# decision about what the paper's results stand on, never a line added to a test to make red
# go green.
def test_3b_the_pinned_file_still_matches_the_baseline_manifest():
    bl = json.loads(hpaths.manifest("FANET_BASELINE_MANIFEST.json").read_text())
    import hashlib
    missing = [rel for rel in bl["core_files"] if not (ROOT / rel).exists()]
    assert not missing, (
        f"baseline core files are gone: {missing}. d1_live.precheck re-hashes all "
        f"{len(bl['core_files'])} of these and will refuse to start an episode.")
    drifted = [rel for rel, want in bl["core_files"].items()
               if hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() != want]
    assert not drifted, f"baseline core files changed: {drifted}"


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
    # results/manifests/**, not ROOT/*.json. The manifests moved out of the root on
    # 2026-08-16 and this glob silently became empty — a guard that scans nothing passes.
    manifests = sorted(hpaths.MANIFESTS.rglob("*.json"))
    assert len(manifests) >= 50, f"only {len(manifests)} manifests found; the glob is wrong"
    for m in manifests:
        body = m.read_text()
        assert "honeydrone/groundtruth" not in body, (
            f"{m.name} was rewritten; historical manifests record what ran, not what is")
