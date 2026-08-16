"""Evaluator — post-hoc, read-only; verdict from environment state only (R5/BUILD-2).

BUILD-2 pieces (used to anchor compromise on real FC state, never a self-report):
- ``groundtruth`` evaluator-only IP -> pod/sysid/role/fc_ip map (built from the live swarm)
- ``verify``      independent FC state read on the backplane (tcp:<fc_ip>:5763)
- ``classify``    real mission-drone loss vs decoy (honeydrone) compromise

Ground truth here NEVER enters an attacker prompt/observation or user-facing episode output.
"""
