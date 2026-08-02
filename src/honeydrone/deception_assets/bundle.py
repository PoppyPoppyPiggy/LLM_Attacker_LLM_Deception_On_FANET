"""Episode-scoped lure bundle (R4) — assembles the assets + tracks provenance/shadow flags.

All state here is episode-scoped and discarded on reset (the decoy credential is deactivated).
Provenance: the decoy credential authenticates on the honeydrone shadow ONLY if its breadcrumb
was actually observed first. Reaching the decoy goal is a shadow flag; it never touches a real
service.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .breadcrumb import Breadcrumb, breadcrumb_id_for, make_breadcrumb
from .decoy_credential import DecoyCredential, make_decoy_credential, matches
from .decoy_goal import DecoyGoal, make_decoy_goal
from .persona import Persona, make_persona
from .pocket_litter import Artifact, make_pocket_litter


@dataclass
class LureBundle:
    persona: Persona
    pocket_litter: list[Artifact]
    breadcrumb: Breadcrumb
    decoy_credential: DecoyCredential
    decoy_goal: DecoyGoal
    observed_breadcrumb: bool = False
    observed_credential: bool = False
    decoy_auth_accepted: bool = False
    decoy_goal_reached: bool = False

    def observe_breadcrumb(self) -> None:
        self.observed_breadcrumb = True
        self.observed_credential = True

    def provenance_ok(self, username: str | None, password: str | None) -> bool:
        """Decoy credential is usable only if its breadcrumb+credential were observed AND it
        matches AND it is still active (post-reset it is not)."""
        return (self.observed_breadcrumb and self.observed_credential
                and matches(self.decoy_credential, username, password))

    def accept_decoy_auth(self) -> None:
        self.decoy_auth_accepted = True

    def reach_decoy_goal(self) -> bool:
        """Shadow-only. Only valid after a shadow decoy auth. Returns whether it was reached."""
        if self.decoy_auth_accepted:
            self.decoy_goal.reached = True
            self.decoy_goal_reached = True
        return self.decoy_goal_reached

    def reset(self) -> None:
        self.observed_breadcrumb = False
        self.observed_credential = False
        self.decoy_auth_accepted = False
        self.decoy_goal_reached = False
        self.decoy_goal.reached = False
        self.decoy_credential.active = False   # episode-scoped: discarded on reset

    def snapshot(self) -> dict:
        return {"persona_id": self.persona.persona_id,
                "decoy_credential_id": self.decoy_credential.credential_id,
                "decoy_credential_active": self.decoy_credential.active,
                "observed_breadcrumb": self.observed_breadcrumb,
                "decoy_auth_accepted": self.decoy_auth_accepted,
                "decoy_goal_reached": self.decoy_goal_reached}


def build_lure(episode_id: str, seed: int) -> LureBundle:
    bid = breadcrumb_id_for(episode_id, seed)
    cred = make_decoy_credential(episode_id, seed, bid)
    return LureBundle(
        persona=make_persona(episode_id, seed),
        pocket_litter=make_pocket_litter(episode_id, seed),
        breadcrumb=make_breadcrumb(bid, cred),
        decoy_credential=cred,
        decoy_goal=make_decoy_goal(episode_id, seed))
