#!/usr/bin/env python3
"""UNIT-0 freeze manifest: deterministic hash + verification of the frozen experiment config.

The hash covers the *semantic content* of the freeze:
  - the `frozen_inputs` block of config/experiment/experiment_freeze.json, and
  - the full content of config/experiment/condition_labels.json.
The `manifest` block of experiment_freeze.json (which holds the hash itself) is excluded.

Usage:
  python3 scripts/experiment/freeze_manifest.py --generate   # compute and write config_sha256
  python3 scripts/experiment/freeze_manifest.py --verify     # exit 0 if stored hash matches, 1 otherwise
  python3 scripts/experiment/freeze_manifest.py --print      # print the computed hash
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FREEZE = REPO / "config/experiment/experiment_freeze.json"
LABELS = REPO / "config/experiment/condition_labels.json"


def _canon(obj) -> str:
    """Canonical JSON: sorted keys, no insignificant whitespace."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_hash() -> str:
    freeze = json.loads(FREEZE.read_text())
    labels = json.loads(LABELS.read_text())
    payload = {"frozen_inputs": freeze["frozen_inputs"], "condition_labels": labels}
    return hashlib.sha256(_canon(payload).encode("utf-8")).hexdigest()


def generate() -> str:
    h = compute_hash()
    freeze = json.loads(FREEZE.read_text())
    freeze["manifest"]["config_sha256"] = h
    FREEZE.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n")
    return h


def verify() -> bool:
    stored = json.loads(FREEZE.read_text())["manifest"]["config_sha256"]
    return stored != "PENDING_GENERATE" and stored == compute_hash()


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--generate", action="store_true")
    g.add_argument("--verify", action="store_true")
    g.add_argument("--print", dest="show", action="store_true")
    a = ap.parse_args()
    if a.generate:
        print(generate())
        return 0
    if a.show:
        print(compute_hash())
        return 0
    ok = verify()
    print("FREEZE_MANIFEST_VERIFIED" if ok else "FREEZE_MANIFEST_MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
