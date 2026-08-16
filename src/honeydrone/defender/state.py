"""Canonical interaction state — what the intruder has actually been observed to do.

WHAT THIS IS
A RULE over observed events, not a classification. It carries interaction context and gates
the catalogue's asset prerequisites, and it is never scored as a prediction. The attack-stage
classifier, the six-stage enum, the reference stage and the stage-claim checks that used to sit
beside it are RETIRED and are not reachable from any runtime path
(`docs/RESEARCH_CONTRACT.md` §7).

TWO EVENT ADAPTERS, ONE SHAPE
`d1_event` reduces a LIVE interceptor observation; `sanitize_event` reduces a RECORDED attacker
ledger entry. Both produce the same defender-visible shape, and both omit the same things: any
role, any infrastructure identity, the deception ground truth, and anything the honeydrone did
not itself observe.
"""
from __future__ import annotations

from typing import Iterable

from .. import observation as _obs

from . import catalog

D1_EXCHANGE_OF = {
    "HEARTBEAT": "HEARTBEAT",
    "MISSION_REQUEST_LIST": "MISSION_COUNT",
    "PARAM_REQUEST_LIST": "PARAM_VALUE",
    "PARAM_REQUEST_READ": "PARAM_VALUE",
    "PARAM_SET": "PARAM_SET/PARAM_VALUE",
}


def d1_event(observation: dict, seq: int) -> dict | None:
    """One interceptor observation as the defender may see it — the LIVE analogue of
    `d1_contract.sanitize_event`, which reads recorded A1 ledger entries.

    Same output shape, same omissions: no role, no infrastructure id, no evaluator ground
    truth, and nothing the honeydrone did not itself observe on the wire. An unmapped msgid is
    dropped rather than guessed at, so a message the data plane has no rule for cannot move the
    interaction state.
    """
    if str(observation.get("kind")) != "attacker_msg":
        return None
    exchange = D1_EXCHANGE_OF.get(str(observation.get("type") or ""))
    if not exchange:
        return None
    return {
        "event_id": f"itc-{seq:04d}",
        "accepted": True,                 # it reached the honeydrone's own MAVLink parser
        "action_id": None,                # the attacker's card id is not visible to the HD
        "arguments": {},
        "refusal_reason": None,
        "observed": {"observation_type": "protocol_exchange", "message_type": exchange},
        "elapsed_s": observation.get("elapsed_s"),
    }


def sanitize_event(ev: dict) -> dict | None:
    """One attacker ledger event as the defender may see it.

    Only what the honeydrone could have observed of the intruder's behaviour: which action, at
    what time, with which arguments, and what the endpoint answered. The attacker's own
    reasoning is not included — a defender that could read the attacker's mind is not the
    system being tested — and neither is any role, infrastructure id or evaluator ground truth.
    """
    if ev.get("event_type") != "observation":
        return None
    fields = ((ev.get("observation") or {}).get("observation") or {})
    accepted = bool((ev.get("validator") or {}).get("accepted"))
    return {
        "event_id": ev["event_id"],
        "accepted": accepted,
        "action_id": ev.get("cti_id"),
        "arguments": {k: v for k, v in (ev.get("arguments") or {}).items() if k != "target"},
        "refusal_reason": None if accepted else (ev.get("validator") or {}).get("reason"),
        # `observed_value` is derived rather than copied: a verification readback reports
        # through `observed_values` + `consistent`, so copying the singular field showed the
        # defender nothing at all for every readback the intruder performed.
        "observed": {**{k: fields.get(k) for k in
                        ("observation_type", "message_type", "param_id", "requested_value",
                         "mission_count", "consistent")
                        if fields.get(k) is not None},
                     **({"observed_value": _obs.scalar_value(fields)}
                        if _obs.scalar_value(fields) is not None else {})},
        "elapsed_s": ev.get("elapsed_s"),
    }


def sanitize_trace(events: Iterable[dict]) -> list[dict]:
    return [s for s in (sanitize_event(e) for e in events) if s]


def exposure_state(trace: list[dict]) -> str:
    """The catalogue's internal prerequisite state (§2B). Computed from events only.

    Same values and same monotonic rule the data plane already uses: behaviour advances it and
    nothing moves it back. Not a model field, not in the model input, not in the query.
    """
    state = "initial"
    for s in trace:
        if not s.get("accepted"):
            continue
        msg = str((s.get("observed") or {}).get("message_type") or "")
        cand = state
        if msg.startswith("PARAM_SET"):
            cand = "write_seen"
        elif msg == "PARAM_VALUE":
            cand = "parameter_observed"
        elif msg == "MISSION_COUNT":
            cand = "mission_discovered"
        if catalog.STAGE_ORDER[cand] > catalog.STAGE_ORDER[state]:
            state = cand
    return state


def intruder_state(trace: list[dict]) -> dict:
    """The intruder's behaviour as CURRENT STATE, for the model input only.

    WHY THIS EXISTS. `build_model_input` handed the model the whole sanitised trace, so the
    defender's prompt grew with the intruder's activity. Measured 2026-08-16 on episode
    d1-C3-20260816T084349: once the attacker managed 67 decisions instead of 22, the defender's
    input went from ~2.2k to ~4.3k tokens per call, its answers grew to match, and 22 of 43
    decisions ran into `num_predict=512` MID-JSON — the truncation landed inside the
    `evidence_event_ids` array, which the model had been filling with dozens of ids because
    dozens were in front of it. Half the defender's decisions were lost to PARSER_ERROR.

    The same rule the attacker's own state uses: one entry per distinct fact, the current value
    rather than the history, a count instead of a repetition, and every entry carrying the
    event id needed to cite it. The full trace stays in `self.trace()` and in the ledger; only
    what is shown to the model is reduced.
    """
    params: dict[str, dict] = {}
    actions: dict[str, dict] = {}
    mission = None
    refusals: dict[str, dict] = {}
    for s_ in trace:
        o = s_.get("observed") or {}
        eid = s_.get("event_id")
        if not s_.get("accepted"):
            r = refusals.setdefault(str(s_.get("refusal_reason"))[:120],
                                    {"reason": str(s_.get("refusal_reason"))[:120],
                                     "count": 0, "last_event_id": None})
            r["count"] += 1
            r["last_event_id"] = eid
            continue
        a = actions.setdefault(str(s_.get("action_id")),
                               {"action_id": s_.get("action_id"), "count": 0,
                                "last_event_id": None, "last_arguments": None})
        a["count"] += 1
        a["last_event_id"] = eid
        a["last_arguments"] = s_.get("arguments")
        name = o.get("param_id")
        if name is not None:
            p_ = params.setdefault(str(name),
                                   {"param_id": name, "current_value": None,
                                    "previous_value": None, "change_count": 0,
                                    "times_touched": 0, "last_event_id": None,
                                    "first_event_id": eid, "last_requested_value": None,
                                    "written_by_intruder": False})
            p_["times_touched"] += 1
            v = o.get("observed_value")
            if v is not None:
                if p_["current_value"] is None or p_["current_value"] != v:
                    if p_["current_value"] is not None:
                        p_["previous_value"] = p_["current_value"]
                    p_["change_count"] += 1
                p_["current_value"] = v
            if o.get("requested_value") is not None:
                p_["last_requested_value"] = o["requested_value"]
                p_["written_by_intruder"] = True
            p_["last_event_id"] = eid
        if o.get("mission_count") is not None:
            mission = {"mission_count": o["mission_count"], "last_event_id": eid}
    return {"parameters_touched": list(params.values()),
            "actions_seen": list(actions.values()),
            "mission_enumerated": mission,
            "refusals": list(refusals.values()),
            "events_total": len(trace),
            # Ids only, bounded by the number of distinct facts, so a citation the validator
            # will accept is always constructible.
            "citable_event_ids": sorted(
                {p_["first_event_id"] for p_ in params.values()}
                | {p_["last_event_id"] for p_ in params.values() if p_["last_event_id"]}
                | {a["last_event_id"] for a in actions.values() if a["last_event_id"]}
                | ({mission["last_event_id"]} if mission else set())
                | {r["last_event_id"] for r in refusals.values() if r["last_event_id"]})}
