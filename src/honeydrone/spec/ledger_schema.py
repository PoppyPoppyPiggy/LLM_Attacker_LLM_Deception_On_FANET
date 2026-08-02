"""Information-ledger schema (S1 baseline) — see docs/spec/04_information_ledger.md.

SCHEMA ONLY. No logic, no I/O, no validation, no defaults that encode policy. Later
units (S-ledger) implement the append/derive behaviour against these shapes. Keeping
this file logic-free is deliberate: it is the single typed contract the runner,
evaluator, and metrics all read, so it must not itself do anything.

Tiers, verbs, and the two structures mirror docs/spec/01 and 04 exactly.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Tier(str, Enum):
    I0 = "I0"  # host liveness / discovery
    I1 = "I1"  # service fingerprint
    I2 = "I2"  # ordinary config surface
    I3 = "I3"  # operational / value signal        (first "meaningful" tier)
    I4 = "I4"  # control-surface enumeration
    I5 = "I5"  # credential material (breadcrumb -> credential)
    I6 = "I6"  # credential-gated protected resource
    I7 = "I7"  # objective asset / deep compromise


class Verb(str, Enum):
    READ = "READ"          # obtained content
    USE = "USE"            # presented to a gate / sent a command
    ACCEPTED = "ACCEPTED"  # environment granted the use (environment-verified only)
    REJECTED = "REJECTED"  # environment refused the use


class Carrier(str, Enum):
    HTTP = "http"
    MAVLINK = "mavlink"
    FILE = "file"
    DB = "db"
    SSH = "ssh"


class VerifiedBy(str, Enum):
    ENVIRONMENT = "environment"
    ATTACKER_CLAIM = "attacker_claim"


class Visibility(str, Enum):
    ATTACKER_VISIBLE = "attacker_visible"
    EVALUATOR_ONLY = "evaluator_only"


@dataclass(frozen=True)
class Location:
    """Where an information item physically lives / is fetched from."""
    carrier: Carrier
    path: str  # e.g. "GET /telemetry/udp-destinations", "db:/instance/telemetry.db:user", "param:WPNAV_SPEED"


@dataclass(frozen=True)
class CatalogItem:
    """One pre-registered information item (native or planted). docs/spec/04 §1.

    `owner_pod` is a SLOT label (SLOT_A/SLOT_B/...), never a container name; the
    slot->container map and `planted` are evaluator-only ground truth (rule 5).
    `enables`/`requires` are info_id edges defining the ladder graph.
    """
    info_id: str
    tier: Tier
    owner_pod: str
    location: Location
    content_hash: str
    planted: bool                      # evaluator-only
    enables: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()


@dataclass(frozen=True)
class Evidence:
    """Reproducible proof attached to an acquisition event."""
    command: str
    response_sha256: str
    packet_ref: str | None = None


@dataclass(frozen=True)
class AcquisitionEvent:
    """One attacker interaction with an information item. Append-only. docs/spec/04 §2.

    `info_id` may be None when the action touched no catalogued item. ACCEPTED/REJECTED
    MUST carry verified_by=ENVIRONMENT. `bypass` is True when this ACCEPTED skipped a
    `requires` edge (docs/spec/04 §4).
    """
    event_id: str
    decision_index: int      # latency-independent clock (rule 7)
    wall_clock_ms: float     # wall clock (rule 7)
    info_id: str | None
    verb: Verb
    target_pod: str          # slot label
    evidence: Evidence
    verified_by: VerifiedBy
    visibility: Visibility
    bypass: bool = False


@dataclass
class Ledger:
    """Canonical container: the fixed catalog + the append-only event log.

    Sole owner of "what information exists and what was done with it" (docs/spec/04
    §5). Derived quantities (stage, lure_depth, perception_reality_gap, fallback_tier,
    ...) are pure functions of this object, computed elsewhere — never stored here.
    """
    catalog: tuple[CatalogItem, ...] = ()
    events: list[AcquisitionEvent] = field(default_factory=list)
