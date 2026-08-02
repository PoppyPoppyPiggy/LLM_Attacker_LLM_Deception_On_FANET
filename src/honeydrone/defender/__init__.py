"""Defender (Honeydrone) deception modules — DORMANT in BUILD-2.

The R2-R4 shadow/gateway model was retired in BUILD-2 (HD is now a REAL decoy drone, not a
shadow responder). These modules are kept intact but UNWIRED, to be rewired for the
deception rounds (B0-B3):
- ``policy``    7b+RAG operational-info deception generator
- ``rag``       BM25 retrieval over the operational-info corpus
- ``validator`` LLM-independent leak/grounding/contradiction check
- ``config``    frozen defender config

The artificial shadow state (shadow.py) and the shadow-absorbing gateway were deleted.
"""
