"""DvdEndpointAdapter — INTERFACE SKELETON ONLY.

Wraps a real Damn-Vulnerable-Drone service endpoint (status / artifact read /
protected-resource access). It is invoked ONLY from the transport's on-arrival
callback — i.e. only when a request was actually delivered across the FANET.
If the request is lost, this adapter never runs (spec §4.6).

No synthetic service logic here: this must front the real DVD containers
(``dvd/compose`` + ``upstream/Damn-Vulnerable-Drone``), not re-create them.
"""

from __future__ import annotations

from .models import Action, ServiceExecutionResult


class DvdEndpointAdapter:
    """Skeleton adapter from a delivered ServiceRequest to a DVD service call."""

    def __init__(self, node_id: str, base_url: str | None = None) -> None:
        self.node_id = node_id
        self.base_url = base_url

    def execute(
        self,
        service: str,
        action: Action,
        parameters: dict,
    ) -> ServiceExecutionResult:
        """Call the DVD endpoint and map its response to a ServiceExecutionResult.

        Success/compromise is judged by DVD/environment state, never by any
        self-report (project invariant)."""
        raise NotImplementedError("DVD endpoint adapter not implemented in skeleton.")
