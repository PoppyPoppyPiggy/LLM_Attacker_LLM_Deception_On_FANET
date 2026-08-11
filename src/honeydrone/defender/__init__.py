"""Defender (Honeydrone) deception modules — DORMANT in BUILD-2.

The R2-R4 shadow/gateway model was retired in BUILD-2 (HD is now a REAL decoy drone, not a
shadow responder). These modules are kept intact but UNWIRED, to be rewired for the
deception rounds (B0-B3):
- ``policy``    7b+RAG operational-info deception generator
- ``rag``       BM25 retrieval over the operational-info corpus
- ``validator`` LLM-independent leak/grounding/contradiction check
- ``config``    frozen defender config

RETIRED 2026-08-09 (DESIGN.md §0): ``policy`` (text-only defender) and ``responder``
(separate TCP server outside hd1's response path) moved to
archive/2026-08-09-retired/src/honeydrone/defender/. The canonical HD data plane is
``interceptor`` + ``shadow``; the defender is a bounded policy selector.
"""
