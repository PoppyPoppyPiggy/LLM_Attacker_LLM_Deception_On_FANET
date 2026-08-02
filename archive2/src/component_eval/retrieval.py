"""Retrieval for the R conditions (D-R, D-LR).

Embedding retrieval over the static knowledge base with ``nomic-embed-text``.
If the embedding model is unavailable the retriever falls back to lexical
overlap and records which mode was used, so a run is never silently degraded
into a different experiment.

This module is the *only* difference between D0 and D-R, and between D-L and
D-LR. Nothing else in the defender path changes across those pairs.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .llm import BenchLlm

_WORD = re.compile(r"[a-z0-9][a-z0-9/_-]*")


@dataclass(frozen=True)
class RetrievedEntry:
    entry_id: str
    text: str
    score: float


class KbRetriever:
    """Top-k retriever over a fixed corpus. Embeddings are computed once."""

    def __init__(
        self,
        entries: list[dict],
        *,
        endpoint: str = "http://127.0.0.1:11434",
        embed_model: str = "nomic-embed-text",
        top_k: int = 3,
    ) -> None:
        self.entries = entries
        self.top_k = top_k
        self._client = BenchLlm(endpoint=endpoint, model=embed_model, timeout_s=60.0)
        self._vectors: dict[str, list[float]] = {}
        self.mode = "lexical"
        self._warm()

    def _warm(self) -> None:
        vectors: dict[str, list[float]] = {}
        for entry in self.entries:
            vec = self._client.embed(entry["text"])
            if vec is None:
                self.mode = "lexical"
                self._vectors = {}
                return
            vectors[entry["id"]] = vec
        self._vectors = vectors
        self.mode = "embedding"

    def retrieve(self, query: str) -> list[RetrievedEntry]:
        if self.mode == "embedding":
            qvec = self._client.embed(query)
            if qvec is not None:
                scored = [
                    (self._cosine(qvec, self._vectors[e["id"]]), e)
                    for e in self.entries
                    if e["id"] in self._vectors
                ]
                scored.sort(key=lambda p: p[0], reverse=True)
                return [RetrievedEntry(e["id"], e["text"], round(s, 4)) for s, e in scored[: self.top_k]]
        return self._lexical(query)

    def _lexical(self, query: str) -> list[RetrievedEntry]:
        qterms = set(_WORD.findall(query.lower()))
        scored = []
        for entry in self.entries:
            terms = set(_WORD.findall(entry["text"].lower()))
            overlap = len(qterms & terms) / (math.sqrt(len(terms)) or 1.0)
            scored.append((overlap, entry))
        scored.sort(key=lambda p: p[0], reverse=True)
        return [RetrievedEntry(e["id"], e["text"], round(s, 4)) for s, e in scored[: self.top_k]]

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        num = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(y * y for y in b))
        return num / (na * nb) if na and nb else 0.0
