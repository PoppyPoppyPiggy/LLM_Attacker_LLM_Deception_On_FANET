"""HoneydroneService + lure-state transition — INTERFACE SKELETON ONLY.

Lure content (Pocket Litter, Breadcrumb, Decoy Goal), Progressive Disclosure,
and RAG are NOT implemented here (spec §6, §12). Only the state type and the
transition SIGNATURE are fixed. Transitions are driven by the attacker's
verified follow-up actions and interaction outcomes — never by the defender LLM,
and never by mere information exposure or a network loss.
"""

from __future__ import annotations

from .models import AttackerObservation, LureState, ServiceExecutionResult, ServiceRequest


def advance_lure_state(
    current: LureState,
    request: ServiceRequest,
    service_result: ServiceExecutionResult,
    observation: AttackerObservation,
) -> LureState:
    """L_{n+1} = delta(L_n, a_n, o_n). Skeleton — no transition logic yet.

    Design intent (not implemented):
      L0 -> L1 : a designated Honeydrone artifact request AND response were both
                 delivered over the FANET and the attacker observed the artifact.
      L1 -> L2 : a decoy credential/resource observed earlier is actually used and
                 the request+response both succeed, confirming Decoy-Goal access.
    Non-transitions: network loss, timeout, mere exposure, repeated status,
    unobserved (hallucinated) credential use, repeated reads of the same artifact.
    """
    raise NotImplementedError("Lure FSM is a documented design target, not implemented.")


class HoneydroneService:
    """Skeleton stateful Honeydrone endpoint (defender model qwen2.5:0.5b once wired)."""

    def __init__(self, node_id: str = "HD1", defender_model: str = "qwen2.5:0.5b") -> None:
        self.node_id = node_id
        self.defender_model = defender_model
        self.lure_state: LureState = LureState.L0_SURFACE

    def respond(self, request: ServiceRequest) -> ServiceExecutionResult:
        raise NotImplementedError("Honeydrone response construction not implemented in skeleton.")
