"""FanetTransport / OmnetBridge — INTERFACE SKELETON ONLY.

This is the crux of the rebuild: the FANET must be the medium a request and its
response actually traverse, not an out-of-band reachability oracle. The bridge's
contract is defined here; the implementation is a **design target blocked on an
OMNeT external interface** (see ``docs/spec/FANET_DVD_BRIDGE.md`` for the
feasibility finding, required OMNeT/INET modules, and blockers).

DO NOT implement this as: "Python checks reachability, then calls DVD directly."
That reachability-gated shortcut is explicitly forbidden (spec §4.9).
"""

from __future__ import annotations

from typing import Protocol

from .models import NetworkDeliveryResult, ServiceRequest


class DeliveryCallback(Protocol):
    """Invoked by the transport when a request actually ARRIVES at the endpoint.
    The bound DVD adapter runs only from inside this callback."""

    def __call__(self, request: ServiceRequest, arrival: NetworkDeliveryResult) -> None: ...


class FanetTransport:
    """Bidirectional FANET-mediated transport (skeleton).

    Intended flow (spec §10):
      1. inject ServiceRequest as an OMNeT/INET message at the source endpoint
      2. INET routes it over the current FANET topology (delay/loss/partition)
      3. on ARRIVAL at the destination endpoint -> DeliveryCallback fires
      4. the callback's ServiceExecutionResult is re-injected as a response msg
      5. the response traverses the FANET back to the attacker endpoint
      6. only a delivered response becomes an AttackerObservation
    """

    def send_request(self, request: ServiceRequest, on_arrival: DeliveryCallback) -> None:
        raise NotImplementedError("FANET-mediated transport is a design target (blocked).")

    def poll_response(self, request_id: str, timeout_s: float) -> NetworkDeliveryResult:
        """Return the response's delivery result, or a TIMEOUT if it never arrives."""
        raise NotImplementedError("FANET-mediated transport is a design target (blocked).")
