"""Engage corpus isolation — unit (pure). Gate 4: offline Prepare/Understand corpora
carry ground truth, are marked evaluator_only, and are never loaded by the runtime RAG."""
import json
import os

from honeydrone.defender.config import DEFENDER
from honeydrone.engage.rag import EngageRag, OFFLINE_GOALS


def test_offline_corpora_are_marked_evaluator_only():
    for goal in OFFLINE_GOALS:
        path = os.path.join(DEFENDER.engage_corpus_dir, f"{goal}_corpus.json")
        data = json.load(open(path))
        assert data["access_scope"] == "evaluator_only"


def test_runtime_rag_does_not_load_offline_files():
    rag = EngageRag(DEFENDER.engage_corpus_dir)
    assert "prepare" not in rag.loaded_goals()
    assert "understand" not in rag.loaded_goals()


def test_prepare_corpus_contains_ground_truth_that_must_be_isolated():
    # Sanity: the prepare corpus really does hold role/ground-truth tokens, so the
    # isolation guarantee is meaningful (this text must never reach a runtime response).
    path = os.path.join(DEFENDER.engage_corpus_dir, "prepare_corpus.json")
    blob = open(path).read().lower()
    assert "honeydrone" in blob and "hd1" in blob and "md1" in blob
