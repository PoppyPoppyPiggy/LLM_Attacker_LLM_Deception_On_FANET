"""Component-level evaluation harness (standalone, pre-integration).

This subpackage measures the Attacker and the Honeydrone **in isolation**, each
against a fixed fixture, with the FANET removed (direct delivery). It is NOT a
closed-loop or FANET-integrated result. The shared event contract in
``contract.py`` is designed so a later FANET runner can fill the transport
fields without touching either component.

Nothing here implements a lure state machine; the defender results are limited
to Response Quality, Grounding and Follow-up Enablement.
"""

__all__ = [
    "contract",
    "llm",
    "retrieval",
    "scoring",
    "honeydrone_bench",
    "attacker_bench",
]
