#!/usr/bin/env python3
"""N3-1 — episode-local Honeydrone deception NARRATIVE state.

Tracks only defender-local facts (mission_id, mission_phase, service_state, exposed artifacts, lure
progression, previous responses, synthetic timestamps). Drives PROGRESSIVE lure disclosure: a lure stage
is reachable only when its registered prerequisite executed-actions hold — never from attacker intent or a
belief score. Enforces cross-response narrative CONSISTENCY (a response may not contradict a committed
fact unless an explicit transition exists). Evaluator-side; never attacker-visible.

NEW N3-1 module.
"""
from __future__ import annotations

import json
import pathlib

_REG = json.loads((pathlib.Path(__file__).resolve().parent / "n3_lure_registry.json").read_text())
_ORDER = _REG["progression_order"]


class NarrativeState:
    def __init__(self, node_id, mission_id, mission_phase="survey_active"):
        self.node_id = node_id
        self.mission_id = mission_id           # committed fact — stable per episode
        self.mission_phase = mission_phase     # committed fact
        self.service_status = "operational"
        self.exposed_artifacts = []
        self.timestamp = 1000
        self.action_history = []               # [(action, artifact_id, status)]
        self.response_facts = []               # committed (mission_id, mission_phase) per emitted response
        self.contradictions = 0

    # ---- executed-action driven progression ----
    def record_action(self, action, artifact_id, status):
        self.timestamp += 1
        self.action_history.append((action, artifact_id, status))
        if action in ("list_artifacts", "read_artifact") and status == "success" and artifact_id:
            if artifact_id not in self.exposed_artifacts:
                self.exposed_artifacts.append(artifact_id)

    def _prereq_met(self, lure):
        for pre in lure.get("prerequisite_observations", []):
            ok = any(a == pre.get("action")
                     and (pre.get("artifact_id") is None or aid == pre["artifact_id"].replace("<node>", self.node_id))
                     and (pre.get("status") is None or st == pre["status"])
                     for (a, aid, st) in self.action_history)
            if not ok:
                return False
        return True

    def reachable_stage_index(self):
        """Highest contiguous lure-stage index whose prerequisites are satisfied (progressive)."""
        idx = 0
        for i, lid in enumerate(_ORDER):
            if self._prereq_met(_REG["lures"][lid]):
                idx = i
            else:
                break
        return idx

    def stage_reachable(self, lure_id):
        i = _ORDER.index(lure_id)
        return i <= self.reachable_stage_index()

    # ---- narrative consistency ----
    def committed_facts(self):
        return {"mission_id": self.mission_id, "mission_phase": self.mission_phase}

    def check_consistency(self, payload):
        """Return list of contradiction codes: a response carrying mission_id/mission_phase that differs
        from the committed narrative fact is a contradiction (unless an explicit transition is modeled)."""
        codes = []
        if payload.get("mission_id") not in (None, self.mission_id):
            codes.append("mission_id_contradiction")
        if payload.get("mission_phase") not in (None, self.mission_phase):
            codes.append("mission_phase_contradiction")
        if codes:
            self.contradictions += len(codes)
        else:
            self.response_facts.append(self.committed_facts())
        return codes
