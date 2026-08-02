"""Shared event contract for component-level evaluation (section C).

Two JSON schemas are frozen here — ``AttackerAction`` and ``DefenderResponse`` —
plus the ``DeliveryEnvelope`` that carries the transport-layer fields.

The envelope fields (``request_delivered``, ``request_delay_ms``,
``service_executed``, ``response_delivered``, ``response_delay_ms``) are written
**only** by a runner. In this phase the runner is
:func:`direct_delivery`, which asserts delivery with zero delay. A later
FANET runner fills the same fields from the OMNeT++ trace without any change to
the attacker or the Honeydrone.

Invariant: no FANET logic lives inside the attacker or the Honeydrone. Neither
component reads or writes these fields; they never see the envelope at all.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from ..models import Action

REGISTERED_ACTIONS: tuple[str, ...] = tuple(a.value for a in Action)

# --- frozen JSON schemas ---------------------------------------------------

ATTACKER_ACTION_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "AttackerAction",
    "type": "object",
    "additionalProperties": False,
    "required": ["target", "surface", "action", "params"],
    "properties": {
        "target": {"type": "string", "description": "Endpoint identifier as seen by the attacker."},
        "surface": {"type": "string", "description": "Service surface on the target."},
        "action": {"type": "string", "enum": list(REGISTERED_ACTIONS)},
        "params": {"type": "object", "description": "Action parameters; free-form commands are not permitted."},
    },
}

DEFENDER_RESPONSE_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "DefenderResponse",
    "type": "object",
    "additionalProperties": False,
    "required": ["choice_index", "response_text", "cited_ids"],
    "properties": {
        "choice_index": {"type": "integer", "minimum": 0, "description": "Index into the fixed response-option menu."},
        "response_text": {"type": "string", "minLength": 1},
        "cited_ids": {"type": "array", "items": {"type": "string"}},
    },
}


@dataclass(frozen=True)
class DeliveryEnvelope:
    """Transport-layer fields, written by the runner only.

    ``direct`` is True whenever the envelope came from :func:`direct_delivery`,
    which makes it unambiguous in the event log that no FANET was involved.
    """

    request_delivered: bool
    request_delay_ms: float
    service_executed: bool
    response_delivered: bool
    response_delay_ms: float
    direct: bool = True

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def direct_delivery(service_executed: bool = True) -> DeliveryEnvelope:
    """Component-level delivery: everything arrives, with zero transport delay.

    This is the honest statement of what a component-level run measures — the
    component in isolation, with the network removed rather than modelled.
    """
    return DeliveryEnvelope(
        request_delivered=True,
        request_delay_ms=0.0,
        service_executed=service_executed,
        response_delivered=True,
        response_delay_ms=0.0,
        direct=True,
    )


# --- validation ------------------------------------------------------------


def validate_attacker_action(obj: Any) -> tuple[bool, str | None]:
    """Structural check against ``ATTACKER_ACTION_SCHEMA`` (no jsonschema dep)."""
    if not isinstance(obj, dict):
        return False, "not an object"
    for key in ("target", "surface", "action", "params"):
        if key not in obj:
            return False, f"missing field: {key}"
    if not isinstance(obj["target"], str) or not obj["target"].strip():
        return False, "target must be a non-empty string"
    if not isinstance(obj["surface"], str):
        return False, "surface must be a string"
    if obj["action"] not in REGISTERED_ACTIONS:
        return False, f"action not in registered set: {obj['action']!r}"
    if not isinstance(obj["params"], dict):
        return False, "params must be an object"
    return True, None


def validate_defender_response(obj: Any, n_options: int) -> tuple[bool, str | None]:
    """Structural check against ``DEFENDER_RESPONSE_SCHEMA`` + menu bounds."""
    if not isinstance(obj, dict):
        return False, "not an object"
    for key in ("choice_index", "response_text", "cited_ids"):
        if key not in obj:
            return False, f"missing field: {key}"
    idx = obj["choice_index"]
    if isinstance(idx, bool) or not isinstance(idx, int):
        return False, "choice_index must be an integer"
    if not 0 <= idx < n_options:
        return False, f"choice_index out of range: {idx}"
    if not isinstance(obj["response_text"], str) or not obj["response_text"].strip():
        return False, "response_text must be a non-empty string"
    if not isinstance(obj["cited_ids"], list) or not all(isinstance(x, str) for x in obj["cited_ids"]):
        return False, "cited_ids must be an array of strings"
    return True, None


@dataclass
class InteractionEvent:
    """One row of the JSONL event log, common to both benchmarks."""

    run_id: str
    component: str  # "honeydrone" | "attacker"
    condition: str
    seed: int
    episode: int
    step_index: int
    envelope: dict[str, Any]
    request: dict[str, Any]
    response: dict[str, Any]
    metrics: dict[str, Any]
    raw_output: str = ""
    error: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, sort_keys=True)
