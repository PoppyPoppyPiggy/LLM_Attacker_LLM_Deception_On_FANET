"""fanet_honeydrone — clean-slate FANET–DVD rebuild (2026-07-31).

Scope of THIS package at creation time is a **skeleton only** (see
``docs/spec/FOUNDATION.md``). Attacker prompt logic, Honeydrone lure/RAG,
time-based metrics, and the experiment loop are intentionally NOT implemented
yet — only interfaces and the two concretely-specified pieces (message models,
minimal Ollama client) are present.

This is a fresh start: the prior research implementation was removed from the
repository (an external safety backup exists outside the tree). Nothing here
depends on or resurrects it.
"""

__version__ = "0.0.0"
