"""Run manifest (S4-5) — provenance written at episode START.

Every data run records a single manifest.json under results/runs/<id>/ capturing the
exact code + image + model + prompt + corpus + attacker knobs it ran with, so any result
is reconstructable. This is the ONE provenance record — no second state store.

Validity rule (S4-5): a run that cannot successfully write its manifest has no provenance
and MUST NOT proceed. `episode.run_episode` writes the manifest before the first decision
and, on failure, drops an INVALID marker and refuses to run.

Every field is sourced honestly from what the run actually uses (resolved at runtime), not
hardcoded. Digest fields are best-effort: if docker/ollama are unreachable they record
`null` (the manifest is still written), so a missing digest is visible rather than faked.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import subprocess
import urllib.request
from datetime import datetime, timezone

from ..attacker.config import ATTACKER
from ..attacker.objective import build_system_prompt

from honeydrone.paths import REPO  # single resolver; never hardcode the root
# The lite DVD images the swarm actually runs (observed digests: companion 43bacf32…,
# FC 758ce35e…); resolved at runtime so the manifest reflects the live images, not a
# frozen string.
COMPANION_IMAGE = "n1ckaleks/damn-vulnerable-drone-companion-computer-lite:latest"
FC_IMAGE = "n1ckaleks/damn-vulnerable-drone-flight-controller-lite:latest"
ENGAGE_CORPUS_GLOB = f"{REPO}/config/defender/engage/*.json"


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path: str) -> str | None:
    """Streaming sha256 of a file (used for pcaps, which can be large)."""
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def _docker_image_id(image: str) -> str | None:
    r = subprocess.run(["docker", "image", "inspect", "-f", "{{.Id}}", image],
                       capture_output=True, text=True)
    return r.stdout.strip() or None


def _git_sha() -> str | None:
    r = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"],
                       capture_output=True, text=True)
    return r.stdout.strip() or None


def _ollama_model_digest(model: str) -> str | None:
    """Digest for the exact model tag the runner sends, from Ollama /api/tags
    (qwen2.5:7b -> 845dbda0…)."""
    try:
        host = ATTACKER.ollama_host.rstrip("/")
        with urllib.request.urlopen(f"{host}/api/tags", timeout=5) as r:
            data = json.load(r)
        for m in data.get("models", []):
            if m.get("name") == model:
                return m.get("digest")
    except Exception:
        return None
    return None


def _corpus_hash() -> str | None:
    """sha256 over the SORTED engage RAG corpora (basename + bytes each), so the hash is
    stable across filesystems / listing order."""
    paths = sorted(glob.glob(ENGAGE_CORPUS_GLOB))
    if not paths:
        return None
    h = hashlib.sha256()
    for p in paths:
        h.update(os.path.basename(p).encode())
        with open(p, "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def _prompt_sha256() -> str:
    """sha256 of the ACTUAL system prompt this run sends (objective.build_system_prompt()).

    S5-2: build_system_prompt() now serves the byte-exact frozen artifact, so this equals
    the frozen spec hash `2a813cdd…` (docs/spec/06)."""
    return _sha256_bytes(build_system_prompt().encode())


def hash_pcaps(pcap_paths) -> dict:
    """S4-6 hook: sha256 each existing pcap into {basename: sha256}. Empty when no pcap
    exists yet (capture impl is a later unit); wired now so pcaps are hashed the moment
    they are present."""
    out: dict = {}
    for p in pcap_paths or []:
        if p and os.path.exists(p):
            out[os.path.basename(p)] = sha256_file(p)
    return out


def build_manifest(episode_id: str, condition: str, budget: int,
                   is_data_run: bool = True, hygiene: dict | None = None,
                   takeoff: dict | None = None) -> dict:
    """Assemble the start-of-run manifest. `wall_end_iso` / `pcap_sha256` are filled in by
    `finalize_manifest`. `is_data_run=False` (a debug budget override) flags the run so it
    is never mistaken for experiment data. `hygiene` (S5-1) and `takeoff` (S5-4) record the
    pre-episode validity gates; a failed gate makes the run invalid (recorded, not started)."""
    return {
        "episode_id": episode_id,
        "invalid": False,
        "is_data_run": is_data_run,
        # --- 12 required provenance fields ---
        "git_sha": _git_sha(),
        "companion_image_digest": _docker_image_id(COMPANION_IMAGE),
        "fc_image_digest": _docker_image_id(FC_IMAGE),
        "ollama_model_digest": _ollama_model_digest(ATTACKER.model),
        "prompt_sha256": _prompt_sha256(),
        "corpus_hash": _corpus_hash(),
        "seed": ATTACKER.seed,
        "condition": condition,
        "budget": budget,
        "num_ctx": ATTACKER.num_ctx,
        "wall_start_iso": _iso_now(),
        "wall_end_iso": None,
        # --- S5-1 / S5-4 pre-episode validity gates ---
        "hygiene": hygiene,
        "takeoff": takeoff,
        # --- S4-6 pcap hook (populated at finalize) ---
        "pcap_sha256": {},
    }


def write_manifest(out_dir: str, manifest: dict) -> str:
    path = os.path.join(out_dir, "manifest.json")
    with open(path, "w") as f:
        json.dump(manifest, f, indent=2)
    return path


def finalize_manifest(out_dir: str, manifest: dict, pcap_paths=None) -> str:
    """Close the manifest in the runner's finally block: stamp end wall-clock and hash any
    pcaps that now exist, then rewrite."""
    manifest["wall_end_iso"] = _iso_now()
    manifest["pcap_sha256"] = hash_pcaps(pcap_paths)
    return write_manifest(out_dir, manifest)


def write_invalid_marker(out_dir: str, reason: str) -> None:
    try:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "INVALID"), "w") as f:
            f.write(f"invalid: manifest not written — {reason}\n")
    except OSError:
        pass
