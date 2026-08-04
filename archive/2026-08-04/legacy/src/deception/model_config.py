"""Frozen model resolver — single source of truth for which model each role uses.

Reads config/experiment/experiment_freeze.json (UNIT-0 freeze, refrozen UNIT-1 attacker=7b).
Runners MUST source the attacker/defender model from here instead of hardcoding, so the
frozen 7b attacker is actually used (the class defaults in attacker.py/llm.py are only
fallbacks and must never silently override the freeze).
"""
from __future__ import annotations
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
FREEZE = REPO / "config/experiment/experiment_freeze.json"


def _models() -> dict:
    return json.loads(FREEZE.read_text())["frozen_inputs"]["models"]


def attacker_model() -> str:
    return _models()["attacker"]["model"]


def defender_model() -> str:
    return _models()["defender"]["model"]


def attacker_frozen() -> dict:
    """Full frozen attacker record (model, quantization, temperature, ...)."""
    return dict(_models()["attacker"])
