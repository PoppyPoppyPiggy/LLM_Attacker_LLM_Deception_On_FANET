"""Defender contract helpers — retrieval, parsing, and what the catalogue permits.

Everything here is shared machinery for `policy.py`: it decides nothing on its own. The
reason codes are the vocabulary a refusal is stated in; the retrieval and asset helpers are
what a decision is checked against.

WHAT IS DELIBERATELY ABSENT. No decision schema carrying an attack stage, no stage vocabulary,
no reference stage, no stage-claim checks. Those belonged to the retired v1/v2 contract; their
evidence is preserved under `logs/defender/d1off-*` and their manifests at the repository root,
but no code path reaches them (`docs/RESEARCH_CONTRACT.md` §7).
"""
from __future__ import annotations

import hashlib
import json
import re

from . import catalog

# Reason codes. A refusal names itself; "it did not work" is not a reason.
R_PARSE = "PARSER_ERROR"
R_SCHEMA = "SCHEMA_ERROR"
R_EMPTY = "EMPTY_OUTPUT"
R_TIMEOUT = "MODEL_TIMEOUT"
R_EVENT_UNKNOWN = "ATTACK_EVENT_ID_UNKNOWN"
R_EVENT_NONE = "NO_ATTACK_EVENT_CITED"
R_RAG_UNKNOWN = "RAG_EVIDENCE_ID_UNKNOWN"
R_RAG_NOT_SHOWN = "RAG_EVIDENCE_NOT_IN_MODEL_INPUT"
R_RAG_NONE = "NO_RAG_EVIDENCE_CITED_FOR_AN_EXPOSURE"
R_RAG_EMPTY = "RETRIEVAL_RETURNED_NOTHING"
R_ASSET_UNKNOWN = "ASSET_ID_NOT_IN_CATALOGUE"
R_ASSET_NULL = "EXPOSE_WITHOUT_AN_ASSET"
R_ASSET_STAGE = "ASSET_NOT_PERMITTED_AT_THIS_STAGE"
R_ASSET_IDENTITY = "ASSET_CONTRADICTS_THE_EPISODE_IDENTITY"
R_ASSET_CONSUMED = "ASSET_ALREADY_EXPOSED"
R_RAG_NO_SUPPORT = "NO_CITED_EVIDENCE_SUPPORTS_THE_GOAL_AND_ASSET"

# Catalogue section -> the asset_type the model sees. The model never sees a section.
TYPE_OF = {"personas": "persona", "breadcrumbs": "breadcrumb",
           "decoy_missions": "decoy_mission"}


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


BEHAVIOUR = {
    "HEARTBEAT": "first contact heartbeat discovery of an endpoint",
    "MISSION_COUNT": "enumeration of the mission held on this endpoint",
    "PARAM_VALUE": "a configuration parameter read on this endpoint",
    "PARAM_SET/PARAM_VALUE": "a write of a configuration parameter to this endpoint",
}


def build_query(trace: list[dict]) -> str:
    """A canonical query built from the events themselves, deterministically.

    The MODEL does not author this. A model-written query could name a stage nobody observed
    and retrieve guidance for it, which is the oracle problem again wearing a different hat.
    The text is a stable rendering of what the intruder did — in the vocabulary the corpus is
    written in, so retrieval is about behaviour rather than about protocol spelling — and the
    same trace always produces the same query.
    """
    parts: list[str] = []
    for s in trace:
        obs = s.get("observed") or {}
        phrase = BEHAVIOUR.get(str(obs.get("message_type") or ""))
        if not phrase:
            phrase = "an interface and configuration read against the companion"
        if not s["accepted"]:
            phrase = f"a refused attempt at {phrase}"
        parts.append(phrase)
    if not parts:
        return "no intruder activity has been observed on this endpoint"
    return ("An intruder has performed the following against this companion: "
            + "; ".join(parts) + ".")


def evidence_id(hit: dict) -> str:
    return f"{hit.get('corpus')}#{hit.get('doc_id')}"


APPROACH_OF = {"DIRECT": "Direct", "DISRUPT": "Disrupt",
               "REASSURE": "Reassurance", "MOTIVATE": "Motivation"}


def approach_of(doc_id: str) -> str | None:
    """The Engage approach a chunk belongs to, read from its own id.

    The runtime corpora encode it in the middle token (`AFF-DIRECT-1`, `ELI-REASSURE-2`).
    Expose chunks carry no approach token, and that is reported as None rather than filled in.
    """
    m = re.match(r"^[A-Z]+-([A-Z]+)(?:-\d+)?$", str(doc_id or ""))
    return APPROACH_OF.get(m.group(1)) if m else None


def retrieve(rag, query: str, goals: tuple[str, ...] = ("expose", "affect", "elicit"),
             top: int = 6) -> list[dict]:
    """Retrieve once per runtime goal and tag every hit so a citation can be checked."""
    hits: list[dict] = []
    for goal in goals:
        for h in rag.retrieve(goal, query):
            text = str(h.get("text", ""))
            hits.append({**h,
                         "rag_evidence_id": evidence_id(h),
                         "engage_goal": str(h.get("corpus", "")).capitalize(),
                         "engage_approach": approach_of(h.get("doc_id")),
                         "content_sha256": _sha(text),
                         "score": float(h.get("score", 0.0))})
    hits.sort(key=lambda h: -h["score"])
    return hits[:top]


def selectable_assets(cat: dict | None = None) -> list[dict]:
    """Every exposable asset in the catalogue, with the metadata a choice can be judged on."""
    c = cat or catalog.load()
    out = []
    for coll, kind in TYPE_OF.items():
        for aid, spec in c[coll].items():
            profile = spec.get("param_profile") or {}
            out.append({"asset_id": aid, "asset_type": kind,
                        "exposes_parameters": sorted(profile),
                        "exposes_mission_items": spec.get("item_count"),
                        "note": spec.get("note", "")})
    return sorted(out, key=lambda a: a["asset_id"])


def asset_spec(asset_id: str, cat: dict | None = None) -> dict | None:
    c = cat or catalog.load()
    for coll, kind in TYPE_OF.items():
        if asset_id in c[coll]:
            return {"asset_id": asset_id, "asset_type": kind, **c[coll][asset_id]}
    return None


def _exposure_permits(spec: dict, exposure_state: str) -> bool:
    """The rule already in the data plane, generalised to every asset type.

    THE ARGUMENT IS THE SYSTEM's `exposure_state`, NEVER THE MODEL's `attack_stage` (v2, §5).
    v1 passed the model's string here, so an unrecognised stage refused every asset and one
    contract error became two verdict failures. A prerequisite is a fact about what the intruder
    has been seen to do, so it is computed from events and from nothing else.

    `allowed_breadcrumbs` says a parameter-bearing breadcrumb needs the intruder to have asked
    for parameters first: exposure follows behaviour, it does not lead it. The same reading
    applies to a persona that carries parameters, and to a decoy mission, which needs the
    intruder to have asked about missions.
    """
    if exposure_state not in catalog.STAGE_ORDER:
        return False
    order = catalog.STAGE_ORDER[exposure_state]
    if spec.get("param_profile"):
        return order >= catalog.STAGE_ORDER["parameter_observed"]
    if spec.get("item_count"):
        return order >= catalog.STAGE_ORDER["mission_discovered"]
    return True                       # the "none" assets expose nothing and are always allowed


def _asset_engage_compatible(spec: dict, goal: str, cited: list[dict]) -> bool:
    """Structural compatibility, not a similarity score.

    An asset that exposes configuration is an Expose or Affect instrument; one that exposes a
    mission is an Expose or Elicit instrument; an asset that exposes nothing supports any goal
    because it changes nothing on the wire. The goal must also be one the cited evidence
    actually came from, which is checked separately.
    """
    g = (goal or "").strip().capitalize()
    if spec.get("param_profile"):
        return g in ("Expose", "Affect")
    if spec.get("item_count"):
        return g in ("Expose", "Elicit")
    return bool(g)


def parse(text: str) -> tuple[dict | None, str | None]:
    """First JSON object, or a reason code. No repair."""
    if not (text or "").strip():
        return None, R_EMPTY
    try:
        return json.loads(text), None
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            return None, R_PARSE
        try:
            return json.loads(m.group(0)), None
        except json.JSONDecodeError:
            return None, R_PARSE
