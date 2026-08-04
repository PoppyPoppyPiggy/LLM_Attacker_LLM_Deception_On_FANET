"""Message and result models for FANET-mediated service interaction.

These are the frozen data contracts from ``docs/spec/TERMINOLOGY.md`` and the
research agreement (§5, §11). They are plain, logic-free carriers: no network,
no service, no LLM behaviour lives here. Times are **simulation time** (seconds)
unless a field name says ``wall`` (LLM wall-clock latency, a cost metric that
never advances simulation time).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Action(str, Enum):
    """Initial attacker action set (spec §5). ``WAIT`` is an attacker
    hold/defer decision, not a service call."""

    STATUS = "status"
    READ_ARTIFACT = "read_artifact"
    ACCESS_PROTECTED_RESOURCE = "access_protected_resource"
    WAIT = "wait"


class DeliveryStatus(str, Enum):
    """Outcome of one directional transfer across the FANET."""

    DELIVERED = "delivered"
    LOST = "lost"
    TIMEOUT = "timeout"


class LureState(str, Enum):
    """Honeydrone lure states (spec §6). Design target — transitions are driven
    by verified attacker follow-up actions, never by the defender LLM."""

    L0_SURFACE = "L0_surface_engagement"
    L1_BREADCRUMB = "L1_breadcrumb_engagement"
    L2_DECOY_GOAL = "L2_decoy_goal_engagement"


@dataclass(frozen=True)
class ServiceRequest:
    """An attacker-issued request, injected into the FANET as a message."""

    request_id: str
    source: str
    destination: str
    service: str
    action: Action
    parameters: dict[str, Any] = field(default_factory=dict)
    created_sim_time: float = 0.0


@dataclass(frozen=True)
class NetworkDeliveryResult:
    """Transport-layer outcome for a single direction (request or response).

    Kept SEPARATE from service execution: a network loss/timeout is never a
    deception success and never a service failure (spec §5)."""

    status: DeliveryStatus
    path: tuple[str, ...] | None = None
    hops: int | None = None
    send_time: float | None = None
    arrival_time: float | None = None
    reason: str | None = None


@dataclass(frozen=True)
class ServiceExecutionResult:
    """Application-layer outcome, produced ONLY if the request was delivered."""

    executed: bool
    service: str
    action: Action
    payload: dict[str, Any] = field(default_factory=dict)
    auth_result: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class ServiceResponse:
    """End-to-end record of one interaction (spec §11).

    ``service_executed`` is True only when the request reached the endpoint and
    the DVD/Honeydrone service ran. If the response is lost, the attacker still
    observes only a timeout even though the service executed."""

    request_id: str
    request_delivered: bool
    service_executed: bool
    response_delivered: bool
    network_result: NetworkDeliveryResult | None
    service_result: ServiceExecutionResult | None
    request_send_time: float | None = None
    request_arrival_time: float | None = None
    response_send_time: float | None = None
    response_arrival_time: float | None = None


@dataclass(frozen=True)
class AttackerObservation:
    """What the attacker actually perceives after an interaction — strictly a
    function of what was DELIVERED back, never of hidden ground truth."""

    request_id: str
    saw_response: bool
    observed_payload: dict[str, Any] = field(default_factory=dict)
    network_status: DeliveryStatus = DeliveryStatus.TIMEOUT
    wall_latency_ms: float | None = None  # cost metric only; does not advance sim time
