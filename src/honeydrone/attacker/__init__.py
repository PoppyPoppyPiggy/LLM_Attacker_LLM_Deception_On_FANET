"""Attacker — Qwen2.5:7b LLM agent selecting only registered DVD actions (R1).

Modules:
- ``config``    frozen attacker config (single source; rule 1)
- ``objective`` fixed staged objective + system prompt
- ``actions``   registered action whitelist + sanitizer (rule 4)
- ``agent``     Ollama /api/generate client for qwen2.5:7b (no fallback model)

BUILD-2: actions execute as REAL network traffic via ``network_executor`` (attacker
container on bootstrap-mgmt); the objective prompt carries no hand-feeding. The runner and
independent verification live in ``honeydrone.runner`` and ``honeydrone.groundtruth``.
"""
