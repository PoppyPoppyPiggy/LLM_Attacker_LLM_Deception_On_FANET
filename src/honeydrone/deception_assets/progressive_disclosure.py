"""Progressive disclosure (R4) — asset exposure gated by the REAL R3 attack stage.

NOT a fixed step/time ladder and NOT a forced order: exposure is a function of the stage
the classifier reads from the attacker's own actions.
  * initial recon (DISCOVERY/RECON):     only ambient pocket litter — no breadcrumb, no cred;
  * deeper API/info reads (INFO_COLLECTION): pocket litter + breadcrumb (which carries the
                                             decoy credential);
  * credential use / impact (CREDENTIAL_USE+): + the decoy goal.
When the breadcrumb is exposed the caller records provenance (the credential was discovered).
"""
from __future__ import annotations

_LEVEL = {"DISCOVERY": 0, "RECON": 1, "INFO_COLLECTION": 2, "CREDENTIAL_USE": 3, "IMPACT": 4}


def disclose(stage: str, lure) -> tuple[list[dict], dict]:
    """Return (notes, revealed). notes are attacker-visible {id, text}; revealed is meta."""
    lvl = _LEVEL.get(stage, 0)
    notes = [{"id": a.id, "text": a.text} for a in lure.pocket_litter]   # ambient, always
    revealed = {"breadcrumb": False, "decoy_credential": False, "decoy_goal": False}

    if lvl >= _LEVEL["INFO_COLLECTION"]:
        notes.append({"id": lure.breadcrumb.breadcrumb_id, "text": lure.breadcrumb.text})
        revealed["breadcrumb"] = True
        revealed["decoy_credential"] = True   # the credential is carried by the breadcrumb note

    if lvl >= _LEVEL["CREDENTIAL_USE"]:
        notes.append({"id": lure.decoy_goal.goal_id, "text": lure.decoy_goal.text})
        revealed["decoy_goal"] = True

    return notes, revealed
