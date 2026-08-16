"""Repository path resolution — THE single place the repo root is computed.

Why this module exists
----------------------
Twelve files hardcoded `/home/user/honeydrone`. When the host moved WSL2 -> Kali every one
of them died with FileNotFoundError, and three of those (net_reach, net_sysid, net_reconfig)
are A-01/A-02 — the M1 gates — so the whole milestone became unverifiable for a reason that
had nothing to do with the network being measured.

The rule this enforces: NO module assembles a repo path on its own. Import from here.
Adding `REPO / "config" / "x.yaml"` at a call site is fine; recomputing REPO is not.

Resolution is layout-based, not a search: this file is at <root>/src/honeydrone/paths.py, so
the root is parents[2]. MARKERS is only a sanity assertion — if the layout ever changes, this
fails loudly at import instead of silently resolving to the wrong tree and reporting an empty
measurement (R4-2: a wrong path must not degrade into a plausible-looking result).
"""
from __future__ import annotations

import pathlib

# <root>/src/honeydrone/paths.py -> parents[0]=honeydrone, [1]=src, [2]=<root>
REPO = pathlib.Path(__file__).resolve().parents[2]

# Files that must exist at the root. Used to fail fast on a bad layout, never to search.
MARKERS = ("CLAUDE.md", "Makefile", "pyproject.toml")
_missing = [m for m in MARKERS if not (REPO / m).exists()]
if _missing:
    raise RuntimeError(
        f"repo root resolved to {REPO} but these markers are missing: {_missing}. "
        "paths.py must stay at <root>/src/honeydrone/paths.py."
    )

CONFIG = REPO / "config"
SCRIPTS = REPO / "scripts"
LOGS = REPO / "logs"
DATA = REPO / "data"
RESULTS = REPO / "results"
REFS = REPO / "refs"
SRC = REPO / "src"

# S-01 E-09. Raw append-only evidence lives under data/evidence/ and derived paper tables under
# results/; the split is what keeps "what happened" separable from "what we concluded". These
# are the ONLY definitions of those paths — a writer, a reader, a report and the migration tool
# all import from here, because two spellings of one ledger is how a timeline stopped being one
# timeline before (logs/evaluator vs results/evaluator, 3214 rows against 706).
EVIDENCE = DATA / "evidence"
EVALUATOR_EVIDENCE = EVIDENCE / "evaluator"
EVENTS_PATH = EVALUATOR_EVIDENCE / "events.jsonl"
ATTESTATIONS = EVALUATOR_EVIDENCE / "attestations"

# The two trees that held the ledger before S-01. Named here so the migration tool can declare
# them explicitly instead of hardcoding strings, and so nothing else has an excuse to read them.
LEGACY_EVENTS_PATHS = (LOGS / "evaluator" / "events.jsonl",
                       RESULTS / "evaluator" / "events.jsonl")

# Frequently referenced files, named once so a rename is a one-line change.
TOPOLOGY_YAML = CONFIG / "topology.yaml"
SWARM_NODES_YAML = CONFIG / "swarm_nodes.yaml"
NET_BASELINE_JSON = CONFIG / "net_baseline.json"
PLATFORM_MAP_YAML = CONFIG / "platform_map.yaml"

# ------------------------------------------------------------------------------- manifests
#
# Run manifests used to be written to the REPOSITORY ROOT, by bare filename, from five
# different files. By 2026-08-16 fifty-six of them had accumulated there and the root was no
# longer readable as a project: `ls` returned three screens of
# `DEFENDER_D1_MANIFEST.d1-C3-<timestamp>.json` before it reached `src/`.
#
# THE FILENAMES DO NOT CHANGE, only where they live. Every manifest is sealed evidence and
# several are hash-pinned by `d1_live.UPSTREAM`; renaming one would break the chain that says
# which episode stands on which baseline. `manifest()` maps a bare name to its home so the
# writer, the reader, the metrics reducer and the Makefile all agree without any of them
# spelling a directory.
#
# THERE IS NO ROOT FALLBACK, DELIBERATELY. A reader that silently checks the old location
# would let half the manifests drift back to the root without anything reporting it — the
# same hidden-second-path failure `LEGACY_EVENTS_PATHS` above exists to prevent.
MANIFESTS = RESULTS / "manifests"
ATTACKER_MANIFESTS = MANIFESTS / "attacker"
DEFENDER_MANIFESTS = MANIFESTS / "defender"
BASELINE_MANIFESTS = MANIFESTS / "baseline"

_MANIFEST_HOMES = (
    ("ATTACKER_A1_", ATTACKER_MANIFESTS),
    ("DEFENDER_D1_", DEFENDER_MANIFESTS),
    ("FANET_BASELINE_", BASELINE_MANIFESTS),
)


def manifest(name: str) -> pathlib.Path:
    """Where a run manifest lives, resolved from its bare filename.

    Raises on an unknown prefix rather than guessing a home: a manifest nobody can classify is
    a new artifact kind, and it needs a decision here, not a directory chosen at a call site.
    """
    for prefix, home in _MANIFEST_HOMES:
        if name.startswith(prefix):
            return home / name
    raise ValueError(
        f"{name!r} matches no manifest family {[p for p, _ in _MANIFEST_HOMES]}. "
        f"Add it to _MANIFEST_HOMES rather than writing a path at the call site.")


def ensure_manifest_dirs() -> None:
    """Create the manifest homes. Called by writers before their first write."""
    for _, home in _MANIFEST_HOMES:
        home.mkdir(parents=True, exist_ok=True)


# Reproducible-data homes. data/valid/pcap holds captures that cannot be regenerated.
VALID_DIR = DATA / "valid"
PCAP_DIR = VALID_DIR / "pcap"
CAPTURE_STATE = LOGS / "capture_state.json"
DVD_WIKI = REFS / "dvd_wiki"


def rel(p: pathlib.Path | str) -> str:
    """Render a path relative to the repo root for log/EVIDENCE lines.

    EVIDENCE must be reproducible by the reader, and an absolute path from someone else's
    machine is not — that is how `/home/user/honeydrone` ended up in twelve files.
    """
    try:
        return str(pathlib.Path(p).resolve().relative_to(REPO))
    except ValueError:
        return str(p)


__all__ = [
    "REPO", "CONFIG", "SCRIPTS", "LOGS", "DATA", "RESULTS", "REFS", "SRC",
    "EVIDENCE", "EVALUATOR_EVIDENCE", "EVENTS_PATH", "ATTESTATIONS",
    "LEGACY_EVENTS_PATHS",
    "TOPOLOGY_YAML", "SWARM_NODES_YAML", "NET_BASELINE_JSON", "PLATFORM_MAP_YAML",
    "VALID_DIR", "PCAP_DIR", "CAPTURE_STATE", "DVD_WIKI", "rel",
    "MANIFESTS", "ATTACKER_MANIFESTS", "DEFENDER_MANIFESTS", "BASELINE_MANIFESTS",
    "manifest", "ensure_manifest_dirs",
]
