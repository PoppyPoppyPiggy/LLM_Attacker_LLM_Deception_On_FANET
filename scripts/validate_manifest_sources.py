#!/usr/bin/env python3
"""validate_manifest_sources.py — manifest source-dependency provenance validator (report-only).

Hardening after the N2-16 defect (a manifest-referenced runner was committed untracked in 2b843e0,
fixed in e53f420). For every MANIFEST SOURCE DEPENDENCY — the canonical `{"module": <repo-path>,
"source_hash": <sha256[:16]>}` pattern used by the N2-15+ manifests — this verifies:

  1. the declared path exists,
  2. it is a regular file,
  3. it is TRACKED by git (git ls-files),          [unless classified generated/external]
  4. its content hash matches the declared source_hash,
  5. duplicate path entries do not disagree on the hash,
  6. the path resolves INSIDE the repository.

Classification: a path under `artifacts/` (or otherwise gitignored/generated) is a GENERATED_ARTIFACT
and is NOT required to be tracked; everything else is a TRACKED_SOURCE. External toolchain metadata is
declared by an explicit `"external": true` sibling and is skipped. Historical manifests without the
`{module, source_hash}` pattern are simply not exercised (no false failures).

Exit 0 if all dependencies validate, non-zero otherwise. Consumed by scripts/validate_repository.sh.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]


def _tracked(rel):
    try:
        out = subprocess.run(["git", "-C", str(REPO), "ls-files", "--error-unmatch", rel],
                             capture_output=True, text=True)
        return out.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def _hash16(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def _classify(rel):
    r = rel.replace("\\", "/")
    if r.startswith("artifacts/") or "/generated/" in r or r.startswith("simulators/omnetpp/fanet/generated/"):
        return "generated_artifact"
    return "tracked_source"


def _find_deps(obj, deps):
    """Collect every {module, source_hash} pair (the canonical source-dependency shape)."""
    if isinstance(obj, dict):
        if isinstance(obj.get("module"), str) and isinstance(obj.get("source_hash"), str):
            deps.append((obj["module"], obj["source_hash"], bool(obj.get("external", False))))
        for v in obj.values():
            _find_deps(v, deps)
    elif isinstance(obj, list):
        for v in obj:
            _find_deps(v, deps)


def validate(manifest_paths=None):
    manifest_paths = manifest_paths or sorted((REPO / "experiment").glob("*_manifest.json"))
    issues, checked = [], 0
    seen = {}                                              # module -> declared hash (dup-disagreement check)
    for mp in manifest_paths:
        try:
            doc = json.loads(pathlib.Path(mp).read_text())
        except Exception as e:  # noqa: BLE001
            issues.append("%s: unparseable (%s)" % (mp, e)); continue
        deps = []
        _find_deps(doc, deps)
        for rel, declared, external in deps:
            checked += 1
            name = pathlib.Path(mp).name
            if external:
                continue
            # (6) inside-repo
            try:
                abspath = (REPO / rel).resolve()
                abspath.relative_to(REPO.resolve())
            except Exception:  # noqa: BLE001
                issues.append("%s: path escapes repo: %s" % (name, rel)); continue
            p = REPO / rel
            kind = _classify(rel)
            if not p.exists():
                issues.append("%s: declared source does not exist: %s" % (name, rel)); continue
            if not p.is_file():
                issues.append("%s: declared source is not a regular file: %s" % (name, rel)); continue
            actual = _hash16(p)
            if actual != declared:
                issues.append("%s: hash mismatch for %s (declared %s, actual %s)" % (name, rel, declared, actual))
            if rel in seen and seen[rel] != declared:
                issues.append("%s: duplicate module %s disagrees on hash (%s != %s)" % (name, rel, declared, seen[rel]))
            seen.setdefault(rel, declared)
            if kind == "tracked_source" and not _tracked(rel):
                issues.append("%s: manifest-referenced source is NOT git-tracked: %s" % (name, rel))
    return checked, issues


def main():
    checked, issues = validate()
    if issues:
        print("[manifest-sources] %d dependency issue(s):" % len(issues))
        for i in issues:
            print("  [ISSUE] %s" % i)
        return 1
    print("[manifest-sources] all %d manifest source dependencies exist, are tracked, and match hashes" % checked)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
