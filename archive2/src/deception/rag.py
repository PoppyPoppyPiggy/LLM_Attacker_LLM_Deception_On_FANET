"""Small local retrieval for C3 (DVD-2B section 9).

BM25 over the fixed corpus, no vector database. Fixed top_k. Returns doc ids + scores for
logging. If nothing is retrieved above zero the caller fails closed to a neutral response.
"""
from __future__ import annotations
import json, math, re
from collections import Counter


def _tok(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", s.lower())


class Bm25:
    def __init__(self, corpus_path: str):
        cfg = json.load(open(corpus_path))
        self.top_k = int(cfg.get("top_k", 3))
        self.method = "bm25"
        self.docs = cfg["corpus"]
        self._toks = [_tok(d["text"] + " " + d.get("title", "")) for d in self.docs]
        self._len = [len(t) for t in self._toks]
        self._avg = sum(self._len) / max(1, len(self._len))
        self._df = Counter()
        for t in self._toks:
            for w in set(t):
                self._df[w] += 1
        self._N = len(self.docs)
        self._k1, self._b = 1.5, 0.75

    def _idf(self, w: str) -> float:
        n = self._df.get(w, 0)
        return math.log(1 + (self._N - n + 0.5) / (n + 0.5))

    def retrieve(self, query: str) -> list[dict]:
        q = _tok(query)
        scored = []
        for i, doc in enumerate(self.docs):
            tf = Counter(self._toks[i])
            s = 0.0
            for w in q:
                if w not in tf:
                    continue
                f = tf[w]
                denom = f + self._k1 * (1 - self._b + self._b * self._len[i] / self._avg)
                s += self._idf(w) * (f * (self._k1 + 1)) / denom
            if s > 0:
                scored.append({"doc_id": doc["doc_id"], "score": round(s, 4),
                               "text": doc["text"]})
        scored.sort(key=lambda x: -x["score"])
        return scored[: self.top_k]
