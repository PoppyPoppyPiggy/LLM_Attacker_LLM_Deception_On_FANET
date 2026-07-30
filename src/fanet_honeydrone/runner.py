"""SequentialExperimentRunner — INTERFACE SKELETON ONLY.

A single, sequential, simulation-time episode loop (spec §2, §5). No metrics, no
mission model, no CTMC, no general EventQueue, no multi-agent. The one temporal
invariant fixed here is:

    t_{n+1} = t_n + Delta t_n,  Delta t_n = d_request + d_service + d_response

LLM wall-clock latency (ell_n) is recorded as a cost metric and NEVER advances
simulation time. There is no fixed 16-turn horizon; an episode runs to the FANET
/ mission end time, with max_action_count only as an infinite-loop safety stop.
"""

from __future__ import annotations

from .attacker import AttackerAgent
from .dvd_adapter import DvdEndpointAdapter
from .fanet_bridge import FanetTransport
from .honeydrone import HoneydroneService


class SequentialExperimentRunner:
    """Skeleton episode driver — wiring only, no behaviour."""

    def __init__(
        self,
        transport: FanetTransport,
        attacker: AttackerAgent,
        honeydrone: HoneydroneService,
        dvd_adapters: dict[str, DvdEndpointAdapter],
        max_action_count: int = 1000,
    ) -> None:
        self.transport = transport
        self.attacker = attacker
        self.honeydrone = honeydrone
        self.dvd_adapters = dvd_adapters
        self.max_action_count = max_action_count

    def run_episode(self, seed: int) -> None:
        raise NotImplementedError("Episode loop not implemented in skeleton.")
