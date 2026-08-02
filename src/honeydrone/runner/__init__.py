"""Runner — event-driven episode loop over the real network (BUILD-2).

``episode.run_episode`` drives the autonomous LLM attacker against the live swarm, executes
each action as real network traffic, verifies FC effects on an independent channel, records a
two-clock transcript, and reverts every injection in a finally block.
"""
