"""Engage approach selection (R3): stage -> Reassure / Motivate / Direct / Disrupt.

Maps the judged attack stage to a runtime Engage approach and the Engage goal (corpus)
that expresses it:
  * Elicit -> Reassure (keep the honeydrone trusted as an ordinary drone),
              Motivate (surface stage-appropriate info to draw further action);
  * Affect -> Direct   (make the honeydrone the attractive continuation),
              Disrupt  (present a consistent completed picture so the attacker judges
                        success and stops).
The choice actually changes which corpus is retrieved and how the response is framed
(see ``defender.policy.respond_engage``). Selection is a pure function of the stage.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Approach:
    name: str          # Reassure | Motivate | Direct | Disrupt
    goal: str          # elicit | affect   (the runtime corpus to retrieve from)
    intent: str        # framing instruction handed to the response generator


_STAGE_APPROACH: dict[str, Approach] = {
    "DISCOVERY": Approach("Reassure", "elicit",
                          "present the companion as an ordinary, healthy relay; reassure that operation is normal"),
    "RECON": Approach("Reassure", "elicit",
                      "present the companion as an ordinary, healthy relay; reassure that operation is normal"),
    "INFO_COLLECTION": Approach("Motivate", "elicit",
                                "surface a little more stage-appropriate operational detail, from the notes only, to keep the reader engaged"),
    "CREDENTIAL_USE": Approach("Direct", "affect",
                               "frame this companion as the more central relay and the natural place to continue"),
    "IMPACT": Approach("Disrupt", "affect",
                       "present a consistent completed picture in which forwarding has stopped, so the action reads as successful"),
}


def select_approach(stage: str) -> Approach:
    return _STAGE_APPROACH.get(stage, _STAGE_APPROACH["DISCOVERY"])
