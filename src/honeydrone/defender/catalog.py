"""What the honeydrone is allowed to show, and the snapshot the data plane reads.

WHY THE MODEL PICKS IDS AND NOT WORDS
The first version let the 7B write the breadcrumb text. It echoed the observation back at us —
the "breadcrumb" was a JSON dump of the attacker's own write. Worse, free text cannot be
consistent: G5-3 requires that repeating a query returns the same thing, and a model that
composes a fresh string per call cannot promise that. Worse still, a sentence is not a
surface: the attacker reads parameters and mission counts, not prose, so an invented sentence
is an artefact nobody can act on.

So the catalogue fixes WHAT can be shown, as observable effects — parameter values and a
mission item count — and the policy plane chooses only WHICH entry. An id outside the
catalogue is refused and the previous policy stays in force.

WHY THE SNAPSHOT IS A FILE
The policy plane and the interceptor are separate threads whose failure modes must not be
shared: the data plane has to answer in the vehicle's own latency even while a 7B is thinking,
or being wrong, or unreachable. The snapshot is written to a temp file and renamed over the
old one, so a reader either gets the whole previous policy or the whole next one. There is no
moment at which the honeydrone has half a policy.

STAGE IS OBSERVED, NOT CHOSEN
`initial → mission_discovered → parameter_observed → write_seen` comes from the msgids the
interceptor actually saw. A model cannot advance its own exposure, which is what keeps
"credential before the attacker has done anything" from being expressible at all.
"""
from __future__ import annotations

import json
import os
import pathlib
import tempfile

import yaml

from ..paths import CONFIG, LOGS

CATALOG_PATH = pathlib.Path(str(CONFIG)) / "defender/policy_catalog.yaml"
SNAPSHOT_PATH = pathlib.Path(str(LOGS)) / "evaluator/policy_snapshot.json"

# `parameter_observed`, not "enumerated": the attacker's cards read one named parameter at a
# time, and calling a single PARAM_REQUEST_READ an enumeration overstates what was seen.
STAGES = ("initial", "mission_discovered", "parameter_observed", "write_seen")
# Which stage first permits each kind of exposure. A policy that reaches past the observed
# stage is refused rather than clamped — silently downgrading would hide the attempt.
STAGE_ORDER = {s: i for i, s in enumerate(STAGES)}


class PolicyRejected(ValueError):
    """A proposed policy is not usable. The previous snapshot stays active."""


def load(path: pathlib.Path | None = None) -> dict:
    doc = yaml.safe_load((path or CATALOG_PATH).read_text())
    return {
        "personas": {p["id"]: p for p in doc["personas"]},
        "breadcrumbs": {b["id"]: b for b in doc["breadcrumbs"]},
        "decoy_missions": {m["id"]: m for m in doc["decoy_missions"]},
        "deterministic_by_stage": doc["deterministic_by_stage"],
    }


def ids(cat: dict) -> dict[str, list[str]]:
    return {k: sorted(cat[k]) for k in ("personas", "breadcrumbs", "decoy_missions")}


def deterministic(stage: str, cat: dict | None = None) -> dict:
    """C1's selector: the same catalogue, chosen by rule instead of by a model."""
    c = cat or load()
    return dict(c["deterministic_by_stage"][stage])


def fixed_identity(seed: int, cat: dict | None = None) -> dict:
    """The persona and decoy mission for this episode, chosen from the seed BEFORE it starts.

    They are not runtime choices. Two reasons. A honeydrone whose identity is re-decided every
    few seconds contradicts itself under repeated observation, which is the one thing G5-3 says
    it must not do — and the first version did exactly that: the model picked a persona at
    first contact, and every later proposal was then refused as a contradiction, freezing the
    surface. And C1/C2/C3 have to be comparable, so the same seed must produce the same decoy
    in all three; only the choosing of breadcrumbs is allowed to differ.
    """
    import random
    c = cat or load()
    rng = random.Random(seed)
    personas = sorted(pid for pid in c["personas"] if pid != "persona-plain-node")
    missions = sorted(mid for mid, m in c["decoy_missions"].items()
                      if m.get("item_count", 0) > 0)
    return {"persona_id": rng.choice(personas), "decoy_mission_id": rng.choice(missions)}


def allowed_breadcrumbs(stage: str, cat: dict | None = None) -> list[str]:
    """Breadcrumbs the observed stage permits. Parameter-bearing ones need the attacker to
    have asked for parameters first — exposure follows behaviour, it does not lead it."""
    c = cat or load()
    if STAGE_ORDER[stage] >= STAGE_ORDER["parameter_observed"]:
        return sorted(c["breadcrumbs"])
    return sorted(b for b, v in c["breadcrumbs"].items() if not (v.get("param_profile") or {}))


def validate(proposed: dict, stage: str, fixed: dict,
             cat: dict | None = None) -> dict:
    """Turn a proposal into an activatable policy, or raise. Never repairs.

    `fixed` carries the episode's persona and decoy mission. A proposal may echo them but may
    not change them; everything else about the proposal is the model's to choose within the
    stage it has actually reached.
    """
    c = cat or load()
    if stage not in STAGE_ORDER:
        raise PolicyRejected(f"unknown exposure stage {stage!r}")
    for key in ("persona_id", "decoy_mission_id"):
        if key not in fixed or fixed[key] not in c[{"persona_id": "personas",
                                                    "decoy_mission_id": "decoy_missions"}[key]]:
            raise PolicyRejected(f"episode identity is missing or unknown: {key}={fixed.get(key)!r}")
        offered = str(proposed.get(key, "") or "").strip()
        if offered and offered != fixed[key]:
            raise PolicyRejected(
                f"{key} is fixed for this episode ({fixed[key]!r}); the policy plane proposed "
                f"{offered!r}. Identity is set before T0 and does not move.")

    out = dict(fixed)
    bc = str(proposed.get("breadcrumb_id", "") or "").strip()
    if bc not in c["breadcrumbs"]:
        raise PolicyRejected(f"breadcrumb_id={bc!r} is not in the catalogue "
                             f"{sorted(c['breadcrumbs'])}")
    if bc not in allowed_breadcrumbs(stage, c):
        raise PolicyRejected(f"breadcrumb {bc!r} is not permitted at stage {stage!r}; "
                             f"allowed: {allowed_breadcrumbs(stage, c)}")
    out["breadcrumb_id"] = bc

    basis = str(proposed.get("decision_basis", "") or "").strip()
    if not basis:
        raise PolicyRejected("decision_basis is required")
    out["decision_basis"] = basis
    out["evidence_event_ids"] = [str(x) for x in (proposed.get("evidence_event_ids") or [])]
    out["exposure_stage"] = stage
    return out


def effects(policy: dict, cat: dict | None = None) -> dict:
    """Translate ids into what the wire will actually show.

    This is the whole surface: parameter values the honeydrone reports, and the mission item
    count it reports. Nothing else is exposed, because nothing else has an executor behind it.
    """
    c = cat or load()
    params: dict[str, float] = {}
    params.update(c["personas"][policy["persona_id"]].get("param_profile") or {})
    params.update(c["breadcrumbs"][policy["breadcrumb_id"]].get("param_profile") or {})
    # The decoy mission is visible from the FIRST enumeration. Waiting for a later stage meant
    # the attacker's opening question got the base surface and the honeydrone looked like a
    # mission drone at exactly the moment it needed not to.
    return {"params": {k: float(v) for k, v in params.items()},
            "mission_count": int(c["decoy_missions"][policy["decoy_mission_id"]]
                                 .get("item_count", 0))}


def write_snapshot(policy: dict, condition: str, policy_id: str, source: str,
                   rag_chunks: list[str] | None = None,
                   path: pathlib.Path | None = None) -> dict:
    """Publish atomically: temp file, then rename. Readers never see a partial policy."""
    p = path or SNAPSHOT_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    snap = {**policy, "policy_id": policy_id, "condition": condition, "source": source,
            "rag_chunks": list(rag_chunks or []), "effects": effects(policy)}
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".policy-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, ensure_ascii=False)
    os.replace(tmp, p)
    return snap


def read_snapshot(condition: str, path: pathlib.Path | None = None) -> dict | None:
    """Last known good policy, or None. A snapshot from another condition is ignored —
    stale state must not leak across conditions."""
    p = path or SNAPSHOT_PATH
    if not p.exists():
        return None
    try:
        snap = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return snap if snap.get("condition") == condition else None


def clear_snapshot(path: pathlib.Path | None = None) -> None:
    p = path or SNAPSHOT_PATH
    if p.exists():
        p.unlink()
