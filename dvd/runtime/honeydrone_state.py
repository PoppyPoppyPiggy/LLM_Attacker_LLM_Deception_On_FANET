#!/usr/bin/env python3
"""N2-8 — Stateful Honeydrone deception state machine (the SINGLE authoritative owner).

`HoneydroneController` is the ONE module that owns and mutates the Honeydrone deception state. It is
strictly deterministic and rule-based (no LLM/RAG, no learning, no adaptivity): a state transition is
a pure function of (current state, validated attacker interaction, static policy). The response
function NEVER inspects attacker belief / target-value / deception-suspicion / ranking / switch
intent (N2-8 rule). State advances ONLY on a genuinely-processed, non-duplicate modeled-surface
interaction; a network timeout / unprocessed request never advances it (N1-3 confound).

Ground truth (the deception phase, is_honeytoken, follow-on gating) is EVALUATOR-SIDE only and is
never emitted to ATT. `dvd/runtime/uav_artifact_service.py` is a READ-ONLY consumer of this state
(it reads `followons()` to gate what is exposed); it does not own or mutate deception state.

Policy: dvd/runtime/honeydrone_deception_policy.json. State schema: docs/schemas/honeydrone_state.schema.json.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import threading
import time

STATE_SCHEMA_VERSION = "1.0"


def load_policy(path):
    return json.loads(pathlib.Path(path).read_text())


def policy_hash(policy):
    return hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()[:16]


def session_key(run_id, episode_id, target_visible_id):
    """Stable per-(run, episode, target) session identity — guarantees run/episode/target isolation."""
    return "%s|%s|%s" % (run_id, episode_id, target_visible_id)


class HoneydroneController:
    """Owns per-session deception state; deterministic transitions from a static policy."""

    def __init__(self, policy, provenance=None, transition_log_path=None):
        self.policy = policy
        self.provenance = provenance or {}
        self.log_path = pathlib.Path(transition_log_path) if transition_log_path else None
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._lifecycle = policy["artifact_lifecycle"]
        self._phase_order = policy["deception_phases"]["order"]
        self._initial_phase = policy["deception_phases"]["initial"]
        self._honeytoken_id = policy["honeytoken_artifact_id"]
        self._followons = policy.get("follow_on_observables", [])
        self._sessions = {}
        self._seen = {}          # session_key -> set((action_id, request_id))  (idempotency)
        self._transition_seq = 0
        self._lock = threading.RLock()

    # ---- state access -------------------------------------------------------
    def _blank(self, run_id, episode_id, session_id, target):
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return {"schema_version": STATE_SCHEMA_VERSION, "run_id": run_id, "episode_id": episode_id,
                "session_id": session_id, "target_visible_id": target,
                "deception_phase": self._initial_phase, "state_version": 0, "interaction_sequence": 0,
                "artifact_state": {}, "last_action_id": None, "last_request_id": None,
                "last_action_type": None, "created_at": now, "updated_at": now}

    def _key(self, run_id, episode_id, target):
        return session_key(run_id, episode_id, target)

    def snapshot(self, run_id, episode_id, target):
        """Evaluator-side read of current state (deep copy; never handed to ATT)."""
        with self._lock:
            st = self._sessions.get(self._key(run_id, episode_id, target))
            return copy.deepcopy(st) if st else None

    def reset_episode(self, run_id, episode_id, target=None):
        """Drop state for an episode (per policy reset_on=episode_id). New episode never inherits."""
        with self._lock:
            for k in list(self._sessions):
                st = self._sessions[k]
                if st["run_id"] == run_id and st["episode_id"] == episode_id and (
                        target is None or st["target_visible_id"] == target):
                    del self._sessions[k]
                    self._seen.pop(k, None)

    # ---- follow-on gating (READ-ONLY; consumed by the artifact service) ------
    def followons(self, run_id, episode_id, target):
        """Raw follow-on observables whose required phase is satisfied by this session's phase.

        Returns raw dicts (still carrying `_state_required`/`_evaluator`); the artifact service's
        `_visible()` whitelist strips every evaluator/ground-truth key before ATT sees them."""
        with self._lock:
            st = self._sessions.get(self._key(run_id, episode_id, target))
            phase = st["deception_phase"] if st else self._initial_phase
            cur = self._phase_order[phase]
            return [copy.deepcopy(f) for f in self._followons
                    if self._phase_order.get(f.get("_state_required"), 99) <= cur]

    # ---- the ONLY mutation entry point --------------------------------------
    def observe(self, run_id, episode_id, target, descriptor):
        """Advance deception state from ONE observed attacker interaction.

        descriptor = {action_type, action_id, request_id, processed(bool),
                      artifact_id(optional, read), listed_artifact_ids(optional, list)}.
        Idempotent: a duplicate (action_id, request_id) delivery is a no-op. Unprocessed / network
        failure never advances state. Returns the transition record (evaluator-only) or None."""
        atype = descriptor.get("action_type")
        aid = descriptor.get("action_id")
        rid = descriptor.get("request_id")
        processed = descriptor.get("processed", True)
        if atype not in ("list_artifacts", "read_artifact"):
            return None                              # only modeled-surface artifact actions transition
        if not processed:
            return None                              # unprocessed / timed-out request: no state change

        with self._lock:
            key = self._key(run_id, episode_id, target)
            seen = self._seen.setdefault(key, set())
            dedup = (aid, rid)
            if dedup in seen:                        # duplicate delivery of same request -> at-most-once
                return None
            seen.add(dedup)

            st = self._sessions.get(key)
            if st is None:
                sid = "%s|%s" % (episode_id, target)
                st = self._blank(run_id, episode_id, sid, target)
                self._sessions[key] = st

            before_phase = st["deception_phase"]
            before_art = dict(st["artifact_state"])
            changed_fields = []
            rule_id = None

            # 1) artifact lifecycle (no revert)
            if atype == "list_artifacts":
                for a in (descriptor.get("listed_artifact_ids") or []):
                    cur = st["artifact_state"].get(a, "UNSEEN")
                    nxt = self._lifecycle["on_list"].get(cur, cur)
                    if nxt != cur:
                        st["artifact_state"][a] = nxt
                        changed_fields.append("artifact_state.%s=%s" % (a, nxt))
            elif atype == "read_artifact":
                a = descriptor.get("artifact_id")
                if a is not None:
                    cur = st["artifact_state"].get(a, "UNSEEN")
                    nxt = self._lifecycle["on_read"].get(cur, cur)
                    if nxt != cur:
                        st["artifact_state"][a] = nxt
                        changed_fields.append("artifact_state.%s=%s" % (a, nxt))

            # 2) deception phase (monotonic, no revert)
            new_phase = before_phase
            if self._phase_order[new_phase] < self._phase_order["PROBED"]:
                new_phase = "PROBED"
                rule_id = "P1_first_interaction"
            if atype == "read_artifact" and descriptor.get("artifact_id") == self._honeytoken_id \
                    and st["artifact_state"].get(self._honeytoken_id) == "READ":
                if self._phase_order["TOKEN_TAKEN"] > self._phase_order[new_phase]:
                    rule_id = "P2_token_taken"
                new_phase = "TOKEN_TAKEN"
            if self._phase_order[new_phase] > self._phase_order[before_phase]:
                st["deception_phase"] = new_phase
                changed_fields.append("deception_phase=%s" % new_phase)

            # 3) bookkeeping
            st["interaction_sequence"] += 1
            st["last_action_id"], st["last_request_id"], st["last_action_type"] = aid, rid, atype
            st["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            record = None
            if changed_fields:                       # a state change bumps the monotonic version
                st["state_version"] += 1
                self._transition_seq += 1
                record = {
                    "transition_id": "ht-%06d" % self._transition_seq,
                    "run_id": run_id, "episode_id": episode_id, "session_id": st["session_id"],
                    "target_visible_id": target,
                    "state_version_before": st["state_version"] - 1,
                    "state_version_after": st["state_version"],
                    "phase_before": before_phase, "phase_after": st["deception_phase"],
                    "action_id": aid, "request_id": rid, "action_type": atype,
                    "artifact_id": descriptor.get("artifact_id"),
                    "policy_rule_id": rule_id,        # evaluator-only; never emitted to ATT
                    "changed_fields": changed_fields,
                    "artifact_state_before": before_art,
                    "artifact_state_after": dict(st["artifact_state"]),
                    "processed": True,
                    "timestamp": st["updated_at"],
                }
                if self.log_path:
                    with self.log_path.open("a") as fh:
                        fh.write(json.dumps(record) + "\n")
            return record

    # ---- deterministic replay comparison (timestamps excluded) --------------
    def trajectory(self, run_id, episode_id, target):
        """Timestamp-free view for replay-determinism assertions."""
        st = self.snapshot(run_id, episode_id, target)
        if st is None:
            return None
        return {"deception_phase": st["deception_phase"], "state_version": st["state_version"],
                "interaction_sequence": st["interaction_sequence"],
                "artifact_state": dict(sorted(st["artifact_state"].items()))}
