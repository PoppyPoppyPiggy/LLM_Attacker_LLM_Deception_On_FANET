#!/usr/bin/env python3
"""LAB-V1 increment E — unified lab event provenance (one versioned raw-event contract).

Every layer (OMNeT/FANET, DVD service, attacker LLM, defender LLM/RAG, lure controller, mission model) emits
events sharing correlation IDs (§29) so an episode is fully reconstructable by join, not by wall-clock (§17/§40):

    lab_session_id / scenario_id / episode_id / turn_id / action_id / request_id / omnet_trace_id

Each event carries COMMON provenance + optional section payloads (network / dvd / attacker / defender /
deception / mission / cost). Evaluator-only truth (roles, is_honeytoken, hidden lure stage ids, hidden route
cause, hidden MD truth) is SEGREGATED under `_evaluator` and MUST NEVER appear in the attacker-visible sections
(validate_event fails closed on a leak). logical_time drives FANET state; wall_time is cost-only (§31).
No efficacy: every event defaults scientific_episode=false unless a future frozen protocol sets it true.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time
import uuid

REPO = pathlib.Path(__file__).resolve().parents[2]
PROV_ROOT = REPO / "artifacts/lab/provenance"

SCHEMA_VERSION = "lab-event-1.0"
_COMMON = ("schema_version", "lab_session_id", "scenario_id", "episode_id", "turn_id", "action_id",
           "request_id", "event_type", "condition", "logical_time", "wall_time", "scientific_episode")
_SECTIONS = ("network", "dvd", "attacker", "defender", "deception", "mission", "cost")
# forbidden evaluator-only tokens that must never appear in attacker-visible sections
_FORBIDDEN = ("is_honeytoken", "ground_truth", "ground_truth_role", "evaluator_role", "lure_stage_id",
              "hidden_route_cause", "route_cause", "is_decoy", "expected_action", "defender_condition_truth")


def new_session_id() -> str:
    return "labsess-" + uuid.uuid4().hex[:12]


def episode_id(session_id: str, scenario_id: str, condition: str) -> str:
    return "ep-" + hashlib.sha256(("%s|%s|%s" % (session_id, scenario_id, condition)).encode()).hexdigest()[:16]


def turn_id(ep: str, t: int) -> str:
    return "%s-t%d" % (ep, int(t))


def action_id(ep: str, t: int, k: int = 0) -> str:
    return "%s-t%d-a%d" % (ep, int(t), int(k))


def new_request_id() -> str:
    return "rq-" + uuid.uuid4().hex[:12]


def _scan_leak(obj) -> list:
    found = set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                kl = str(k).lower()
                for tok in _FORBIDDEN:
                    if tok in kl:
                        found.add(tok)
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)
        elif isinstance(x, str):
            xl = x.lower()
            for tok in _FORBIDDEN:
                if tok in xl:
                    found.add(tok)
    walk(obj)
    return sorted(found)


def make_event(*, event_type, session_id, scenario_id, episode, condition, logical_time,
               turn=None, action_k=0, request_id=None, scientific_episode=False, evaluator=None, **sections):
    """Build one schema-versioned event. `sections` accepts any of _SECTIONS. Evaluator truth -> `_evaluator`."""
    t = logical_time if turn is None else turn
    ev = {
        "schema_version": SCHEMA_VERSION, "lab_session_id": session_id, "scenario_id": scenario_id,
        "episode_id": episode, "turn_id": turn_id(episode, t), "action_id": action_id(episode, t, action_k),
        "request_id": request_id or new_request_id(), "event_type": event_type, "condition": condition,
        "logical_time": int(logical_time), "wall_time": round(time.time(), 3),
        "scientific_episode": bool(scientific_episode),
    }
    for name, payload in sections.items():
        if name not in _SECTIONS:
            raise ValueError("unknown section %r (allowed: %s)" % (name, _SECTIONS))
        ev[name] = payload
    if evaluator is not None:
        ev["_evaluator"] = evaluator
    return ev


def validate_event(ev: dict) -> dict:
    """Fail-closed schema + leak check. Returns ev; raises on missing common field or evaluator-truth leak."""
    missing = [k for k in _COMMON if k not in ev]
    if missing:
        raise ValueError("event missing common fields: %s" % missing)
    if ev["schema_version"] != SCHEMA_VERSION:
        raise ValueError("schema_version mismatch: %r" % ev["schema_version"])
    visible = {k: v for k, v in ev.items() if k != "_evaluator"}
    leaked = _scan_leak(visible)
    if leaked:
        raise ValueError("evaluator-only truth leaked into attacker-visible sections: %s" % leaked)
    return ev


class LabEventLog:
    """Append-only per-episode event log (artifacts/lab/provenance/<episode>.jsonl; gitignored)."""

    def __init__(self, session_id: str, scenario_id: str, episode: str):
        self.session_id, self.scenario_id, self.episode = session_id, scenario_id, episode
        PROV_ROOT.mkdir(parents=True, exist_ok=True)
        self.path = PROV_ROOT / ("%s.jsonl" % episode)
        self.events = []

    def emit(self, **kw) -> dict:
        ev = validate_event(make_event(session_id=self.session_id, scenario_id=self.scenario_id,
                                       episode=self.episode, **kw))
        self.events.append(ev)
        with open(self.path, "a") as fh:
            fh.write(json.dumps(ev) + "\n")
        return ev

    def reconstruct(self) -> list:
        """Chronological, join-ordered reconstruction (by logical_time then action_id) — no wall-clock reliance."""
        return sorted(self.events, key=lambda e: (e["logical_time"], e["action_id"], e["event_type"]))


def load_episode(episode: str) -> list:
    p = PROV_ROOT / ("%s.jsonl" % episode)
    if not p.exists():
        return []
    evs = [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
    return sorted(evs, key=lambda e: (e["logical_time"], e["action_id"], e["event_type"]))
