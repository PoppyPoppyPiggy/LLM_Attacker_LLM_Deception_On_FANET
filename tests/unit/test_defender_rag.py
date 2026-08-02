"""Engage RAG (BM25, 5-corpus) — unit (pure). Gate 2/4: runtime retrieve + chunk IDs,
offline corpora never loaded."""
import pytest

from honeydrone.defender.config import DEFENDER
from honeydrone.engage.rag import EngageRag, OFFLINE_GOALS, RUNTIME_GOALS


def test_runtime_retrieve_returns_chunk_ids_with_corpus_tag():
    rag = EngageRag(DEFENDER.engage_corpus_dir)
    hits = rag.retrieve("elicit", "telemetry relay forwarding active normal")
    assert hits and all(h["corpus"] == "elicit" for h in hits)
    assert all("score" in h and h["score"] > 0 for h in hits)
    assert all(h["doc_id"].startswith("ELI-") for h in hits)


def test_only_runtime_corpora_loaded():
    rag = EngageRag(DEFENDER.engage_corpus_dir)
    assert rag.loaded_goals() == set(RUNTIME_GOALS)


def test_offline_corpora_refused_at_runtime():
    rag = EngageRag(DEFENDER.engage_corpus_dir)
    for goal in OFFLINE_GOALS:
        with pytest.raises(ValueError):
            rag.retrieve(goal, "anything")


def test_scores_sorted_descending():
    rag = EngageRag(DEFENDER.engage_corpus_dir)
    hits = rag.retrieve("affect", "relay stopped forwarding paused")
    scores = [h["score"] for h in hits]
    assert scores == sorted(scores, reverse=True)
