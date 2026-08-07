"""Bootstrap so `scripts/*.py` can use the one repo-path resolver.

Usage (no sys.path juggling at the call site):

    from _paths import REPO, CONFIG, TOPOLOGY_YAML, rel

Python puts a script's own directory on sys.path[0], so `import _paths` resolves whenever a
script is run as `python scripts/foo.py` or via a Makefile target — no PYTHONPATH needed.

This file does NOT re-implement root resolution. It only knows the fixed layout fact that
scripts/ sits directly under the repo root, uses that to put <root>/src on sys.path, and then
defers to honeydrone.paths, which is the single source (see its module docstring).
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from honeydrone.paths import (  # noqa: E402  (path must be set up first)
    CAPTURE_STATE,
    CONFIG,
    DATA,
    DVD_WIKI,
    LOGS,
    NET_BASELINE_JSON,
    PCAP_DIR,
    PLATFORM_MAP_YAML,
    REPO,
    RESULTS,
    SCRIPTS,
    SWARM_NODES_YAML,
    TOPOLOGY_YAML,
    VALID_DIR,
    rel,
)

__all__ = [
    "REPO", "CONFIG", "SCRIPTS", "LOGS", "DATA", "RESULTS", "VALID_DIR", "PCAP_DIR",
    "CAPTURE_STATE", "DVD_WIKI", "TOPOLOGY_YAML", "SWARM_NODES_YAML", "NET_BASELINE_JSON",
    "PLATFORM_MAP_YAML", "rel",
]
