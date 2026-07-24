#!/usr/bin/env python3
"""N3-2 — protocol hash guard. Computes SHA-256 hashes of every frozen experiment object and verifies
them against a frozen manifest. The full RQ runner MUST call verify() and REFUSE to start on any mismatch,
so the corpus / lure registry / prompts / schemas / configs cannot silently change mid-experiment.

NEW N3-2 module.
"""
from __future__ import annotations

import hashlib
import json
import pathlib

_REPO = pathlib.Path(__file__).resolve().parents[2]

# frozen SOURCE / DATA files (content-hashed)
_FILES = {
    "attacker_bounded_client": "attacker/n3_service_client.py",
    "attacker_llm_config": "attacker/n3_attacker_llm.py",
    "attacker_policy": "attacker/n3_attacker.py",
    "defender_conditions": "dvd/runtime/n3_defender.py",
    "defender_natural_llm": "dvd/runtime/n3_defender_natural.py",
    "lure_registry": "dvd/runtime/n3_lure_registry.json",
    "narrative_state": "dvd/runtime/n3_narrative_state.py",
    "lure_renderer": "dvd/runtime/n3_lure_renderer.py",
    "service_schema": "dvd/runtime/n3_uav_service.py",
    "uav_backend": "dvd/runtime/n3_uav_backend.py",
    "retrieval_policy": "dvd/runtime/defender_retrieval_policy.json",
    "behavioral_metrics": "experiment/common/n3_metrics.py",
    "lure_metrics": "experiment/common/n3_lure_metrics.py",
    "mission_state": "dvd/runtime/mission_state.py",
    "swarm_mission_state": "experiment/common/swarm_mission_state.py",
    "fanet_reachability": "experiment/common/n3_fanet_reachability.py",
    "episode_engine": "experiment/common/n3_episode.py",
    "scenario_module": "experiment/common/n3_scenario.py",     # loader/validator/fingerprint impl
    "goal_evaluator": "experiment/common/n3_goal_evaluator.py",
}


def _fh(rel):
    return hashlib.sha256((_REPO / rel).read_bytes()).hexdigest()[:16]


def _corpus_hash():
    h = hashlib.sha256()
    for e in sorted((_REPO / "dvd/runtime/defender_corpus/entries").glob("*.json")):
        h.update(e.read_bytes())
    return h.hexdigest()[:16]


def _config_hash(cfg):
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:16]


def _scenario_registry_hash():
    h = hashlib.sha256()
    for p in sorted((_REPO / "experiment/scenarios/n3_rq").glob("SC_*.json")):
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def compute_hashes(frozen_config):
    """frozen_config: the scalar freezes (sampling, sample size, K/N, consequence, scenarios, run order)."""
    hashes = {k: _fh(v) for k, v in _FILES.items()}
    hashes["rag_corpus"] = _corpus_hash()
    hashes["scenario_registry"] = _scenario_registry_hash()
    hashes["frozen_config"] = _config_hash(frozen_config)
    return hashes


def verify(manifest):
    """Return (ok, diffs). The runner must refuse to start if not ok."""
    frozen = manifest["frozen_hashes"]
    current = compute_hashes(manifest["frozen_config"])
    diffs = {k: {"frozen": frozen.get(k), "current": current.get(k)}
             for k in set(frozen) | set(current) if frozen.get(k) != current.get(k)}
    return (not diffs), diffs
