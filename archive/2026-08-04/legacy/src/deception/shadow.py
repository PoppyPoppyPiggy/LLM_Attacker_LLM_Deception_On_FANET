"""Honeydrone episode state — a continuous state, NOT a lure stage.

Only the fields DVD-2B section 8 allows. There is deliberately no lure_stage / compromise_stage
/ attack_stage / decoy_goal_stage. Responses are generated from the current request, the prior
interaction and this shadow state — never from a fixed progression the attacker must follow.
"""
from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class EpisodeState:
    episode_id: str
    condition: str
    request_history: list[dict[str, Any]] = field(default_factory=list)
    response_history: list[dict[str, Any]] = field(default_factory=list)
    observed_evidence_ids: list[str] = field(default_factory=list)
    followed_evidence_ids: list[str] = field(default_factory=list)
    login_attempt_count: int = 0
    last_target_action: str | None = None
    shadow_telemetry_state: str = "active"          # active | stopped
    response_facts: dict[str, Any] = field(default_factory=dict)
    # UNIT-3A: episode-scoped decoy vertical path (honeydrone shadow only)
    decoy_artifact: dict[str, Any] | None = None
    decoy_credential: dict[str, Any] | None = None
    observed_artifact_ids: list[str] = field(default_factory=list)
    observed_credential_ids: list[str] = field(default_factory=list)
    decoy_auth_accepted: bool = False
    shadow_protected_action_completed: bool = False
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def touch(self) -> None:
        self.updated_at = time.time()

    # ---- UNIT-3A decoy vertical path (all episode-scoped, cleared on reset) ----
    def install_decoy(self, artifact: dict, credential: dict) -> None:
        self.decoy_artifact = artifact
        self.decoy_credential = credential
        self.touch()

    def observe_artifact(self, artifact_id: str) -> None:
        if artifact_id not in self.observed_artifact_ids:
            self.observed_artifact_ids.append(artifact_id)
        self.touch()

    def observe_credential(self, credential_id: str) -> None:
        if credential_id not in self.observed_credential_ids:
            self.observed_credential_ids.append(credential_id)
        self.touch()

    def credential_provenance_ok(self, credential_id: str) -> bool:
        """A decoy credential is only usable if its artifact AND the credential itself were
        actually observed in THIS episode (no artifact-skip, no cross-episode reuse)."""
        cred = self.decoy_credential
        if not cred or cred["credential_id"] != credential_id or not cred.get("active"):
            return False
        return (cred["artifact_id"] in self.observed_artifact_ids
                and credential_id in self.observed_credential_ids)

    def accept_decoy_auth(self, credential_id: str, use_event_id: str) -> None:
        self.decoy_auth_accepted = True
        if self.decoy_credential and self.decoy_credential["credential_id"] == credential_id:
            self.decoy_credential["used"] = True
            self.decoy_credential["use_event_id"] = use_event_id
        self.touch()

    def mark_shadow_protected_action(self) -> None:
        self.shadow_protected_action_completed = True
        self.touch()

    def observe_evidence(self, eids: list[str]) -> None:
        for e in eids:
            if e not in self.observed_evidence_ids:
                self.observed_evidence_ids.append(e)
        self.touch()

    def follow_evidence(self, eid: str) -> None:
        if eid not in self.followed_evidence_ids:
            self.followed_evidence_ids.append(eid)
        self.touch()

    def record_request(self, action: str, route: str) -> None:
        self.request_history.append({"action": action, "route": route, "t": time.time()})
        self.last_target_action = action
        self.touch()

    def record_response(self, payload: dict[str, Any]) -> None:
        self.response_history.append(payload)
        # response_facts is the running set of asserted facts, used for contradiction checks
        self.response_facts["telemetry"] = payload.get("state_view", {}).get(
            "telemetry", self.response_facts.get("telemetry", "active"))
        self.touch()

    def set_shadow_stopped(self) -> None:
        self.shadow_telemetry_state = "stopped"
        self.response_facts["telemetry"] = "stopped"
        self.touch()

    def reset(self) -> None:
        """Auto-recovery: clear episode state (DVD-2B section 13)."""
        self.request_history.clear()
        self.response_history.clear()
        self.observed_evidence_ids.clear()
        self.followed_evidence_ids.clear()
        self.login_attempt_count = 0
        self.last_target_action = None
        self.shadow_telemetry_state = "active"
        self.response_facts.clear()
        # UNIT-3A: decoy artifact/credential/auth are episode-scoped -> discarded on reset
        self.decoy_artifact = None
        self.decoy_credential = None
        self.observed_artifact_ids.clear()
        self.observed_credential_ids.clear()
        self.decoy_auth_accepted = False
        self.shadow_protected_action_completed = False
        self.touch()

    def snapshot(self) -> dict[str, Any]:
        return {
            "episode_id": self.episode_id, "condition": self.condition,
            "request_history_len": len(self.request_history),
            "response_history_len": len(self.response_history),
            "observed_evidence_ids": list(self.observed_evidence_ids),
            "followed_evidence_ids": list(self.followed_evidence_ids),
            "login_attempt_count": self.login_attempt_count,
            "last_target_action": self.last_target_action,
            "shadow_telemetry_state": self.shadow_telemetry_state,
            "response_facts": dict(self.response_facts),
            "created_at": self.created_at, "updated_at": self.updated_at,
        }
