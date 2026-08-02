"""Deception assets — Persona / Pocket Litter / Breadcrumb / Decoy Credential / Decoy Goal
/ Progressive Disclosure (R4).

Assets that make the honeydrone worth pursuing so the attacker chooses it on its own.
Exposure is gated by the REAL R3 attack stage (progressive_disclosure), never a fixed
step/time ladder. Every consequential effect is SHADOW only — a decoy credential never
authenticates on a real DVD service (proven by a real /login negative control), and
reaching the decoy goal never changes a real service. No asset carries ground truth.

Modules: ``persona``, ``pocket_litter``, ``breadcrumb``, ``decoy_credential``,
``decoy_goal``, ``progressive_disclosure``, ``bundle`` (episode-scoped LureBundle).
"""
