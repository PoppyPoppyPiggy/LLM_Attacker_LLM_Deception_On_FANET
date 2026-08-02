"""Engage 5-corpus retrieval (R3) — RUNTIME loads only Expose / Affect / Elicit.

Five separate corpora exist (Prepare, Expose, Affect, Elicit, Understand), but only the
three RUNTIME goals are ever loaded or retrieved here. The two OFFLINE corpora (Prepare,
Understand) hold ground truth and are deliberately NOT loaded; a runtime retrieve() of
them raises, so honeydrone Prepare/Understand ground truth cannot reach an attacker-visible
response through retrieval (the validator is the second backstop). Every retrieve() tags
each hit with its corpus so the log records corpus name + chunk id + score.
"""
from __future__ import annotations

import os

from ..defender.rag import Bm25

RUNTIME_GOALS = ("expose", "affect", "elicit")
OFFLINE_GOALS = ("prepare", "understand")


class EngageRag:
    def __init__(self, corpus_dir: str):
        self._dir = corpus_dir
        self._bm: dict[str, Bm25] = {
            g: Bm25(os.path.join(corpus_dir, f"{g}_corpus.json")) for g in RUNTIME_GOALS}

    def retrieve(self, goal: str, query: str) -> list[dict]:
        if goal in OFFLINE_GOALS:
            raise ValueError(f"offline corpus '{goal}' must never be retrieved at runtime")
        if goal not in self._bm:
            raise ValueError(f"unknown engage goal '{goal}'")
        hits = self._bm[goal].retrieve(query)
        for h in hits:
            h["corpus"] = goal
        return hits

    def loaded_goals(self) -> set[str]:
        return set(self._bm)

    def offline_corpus_files(self) -> list[str]:
        return [os.path.join(self._dir, f"{g}_corpus.json") for g in OFFLINE_GOALS]
