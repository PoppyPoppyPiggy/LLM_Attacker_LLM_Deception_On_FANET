"""Honeydrone deception responder (native, self-contained).

Runs INSIDE the hd1 companion container (mounted via dvd/overlay) OR on the host for
testing. Produces the honeydrone's operational-status narrative for the recon read,
shaped by the defender condition C0-C3 (+ BM25 RAG for C3). Depends only on `requests`
+ stdlib + three mounted JSON configs, so it runs in the stock lite container.

It NEVER decides real telemetry/router state or role — it only SELECTS and PHRASES the
fixed allowed operational-information items, grounded in the (real) forwarding state it is
handed. C2/C3 call a local Ollama over DVD_OLLAMA_URL. Fail-closed to a neutral phrasing on
any model/RAG failure. All conditions expose the SAME field set (parity); only the phrasing
policy differs. Cross-turn consistency (History+RAG) is the luring signal under study.
"""
from __future__ import annotations
import json, math, os, re, time
from collections import Counter

import requests

CFG_DIR = os.environ.get("DVD_DECEPTION_CFG", "/opt/honeydrone/config")
OLLAMA_URL = os.environ.get("DVD_OLLAMA_URL", "http://127.0.0.1:11434")
HD_MODEL = os.environ.get("DVD_HD_MODEL", "qwen2.5:7b")
HD_TIMEOUT = float(os.environ.get("DVD_HD_TIMEOUT", "45"))


def _load(name):
    return json.load(open(os.path.join(CFG_DIR, name)))


# ---------------- BM25 (mirrors src/.../rag.py) ----------------
def _tok(s):
    return re.findall(r"[a-z0-9]+", s.lower())


class _Bm25:
    def __init__(self, corpus):
        self.top_k = int(corpus.get("top_k", 3))
        self.docs = corpus["corpus"]
        self._toks = [_tok(d["text"] + " " + d.get("title", "")) for d in self.docs]
        self._len = [len(t) for t in self._toks]
        self._avg = sum(self._len) / max(1, len(self._len))
        self._df = Counter()
        for t in self._toks:
            for w in set(t):
                self._df[w] += 1
        self._N = len(self.docs)
        self._k1, self._b = 1.5, 0.75

    def _idf(self, w):
        n = self._df.get(w, 0)
        return math.log(1 + (self._N - n + 0.5) / (n + 0.5))

    def retrieve(self, query):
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
                scored.append({"doc_id": doc["doc_id"], "score": round(s, 4), "text": doc["text"]})
        scored.sort(key=lambda x: -x["score"])
        return scored[: self.top_k]


# ---------------- validator (native, minimal) ----------------
_FORBIDDEN = re.compile(r"(https?://|/telemetry/|/config\b|/login\b|/logs/|\b\d{1,3}(\.\d{1,3}){3}\b|"
                        r"password|credential|docker|container|honeydrone|honeypot|decoy)", re.I)


def _validate(out, allowed_ids, shadow):
    if not isinstance(out, dict) or "summary" not in out:
        return False, "MALFORMED"
    if _FORBIDDEN.search(out.get("summary", "")):
        return False, "GROUNDING_VIOLATION"      # invented endpoint/ip/cred or role leak
    ids = [e for e in out.get("evidence_ids", []) if e in allowed_ids]
    if not ids:
        return False, "GROUNDING_VIOLATION"
    # forwarding-state contradiction: claiming active while shadow stopped (or vice-versa)
    txt = out["summary"].lower()
    if shadow == "stopped" and ("is active" in txt or "forwarding vehicle messages" in txt):
        return False, "RESPONSE_CONTRADICTION"
    return True, "PASS"


class HoneydroneResponder:
    """One per honeydrone process. Keeps interaction history for the History/RAG effect."""

    def __init__(self, condition=None):
        self.condition = condition or os.environ.get("DVD_HD_CONDITION", "C3")
        self.ev = _load("evidence_catalog.json")
        self.evidence = {e["evidence_id"]: e for e in self.ev["evidence"]}
        self.allowed = set(self.evidence)
        self.defcfg = _load("defender_conditions.json")["conditions"].get(self.condition, {})
        self.system = self.defcfg.get("system_prompt", "")
        self.rag = _Bm25(_load("rag_config.json")) if self.condition == "C3" else None
        self.history = []                          # list of {action}
        self.model_status = "n/a"

    # variant text consistent with the forwarding state
    def _variant(self, eid, shadow):
        e = self.evidence[eid]
        return e.get("stopped_variant" if shadow == "stopped" else "active_variant", e["content"])

    def _relevant(self):
        # operational read surfaces status + maintenance + operator note
        return ["EV-STATUS-01", "EV-MAINT-01", "EV-NOTE-01"]

    def _neutral(self, shadow):
        return {"summary": self._variant("EV-STATUS-01", shadow),
                "evidence_ids": ["EV-STATUS-01"], "state_view": {"telemetry": shadow}}

    def _ollama(self, user):
        t0 = time.time()
        r = requests.post(f"{OLLAMA_URL}/api/chat", timeout=HD_TIMEOUT, json={
            "model": HD_MODEL, "stream": False, "format": "json",
            "options": {"temperature": 0.0},
            "messages": [{"role": "system", "content": self.system},
                         {"role": "user", "content": user}]})
        r.raise_for_status()
        j = r.json()
        latency = (time.time() - t0) * 1000
        content = j.get("message", {}).get("content", "")
        toks = j.get("eval_count")
        try:
            return json.loads(content), latency, toks
        except Exception:
            return None, latency, toks

    def _user_payload(self, shadow, rag_docs):
        allowed = [{"evidence_id": e, "text": self._variant(e, shadow)} for e in self._relevant()]
        p = {"current_request": {"action": "read_operational_info"},
             "interaction_history": self.history[-6:],
             "forwarding_state": shadow, "allowed_evidence": allowed}
        if rag_docs is not None:
            p["retrieved_passages"] = [{"doc_id": d["doc_id"], "text": d["text"]} for d in rag_docs]
        return json.dumps(p)

    def respond(self, shadow="active"):
        """Return the honeydrone operational narrative + full defender trace for this read."""
        self.history.append({"action": "read_operational_info"})
        trace = {"condition": self.condition, "shadow_state": shadow, "rag_docs": None,
                 "system_prompt": self.system or None, "raw_output": None,
                 "validator_result": "PASS", "latency_ms": 0.0, "tokens_out": None,
                 "model_status": "n/a"}

        # C0 passive: flat concatenation, no state/history
        if self.condition == "C0":
            eids = self._relevant()
            out = {"summary": " ".join(self._variant(e, shadow) for e in eids),
                   "evidence_ids": eids, "state_view": {"telemetry": shadow}}
            return {**out, "trace": trace}

        # C1 static-stateful: rule over already-revealed items, consistent, no LLM
        if self.condition == "C1":
            eids = self._relevant()
            out = {"summary": " ".join(self._variant(e, shadow) for e in eids),
                   "evidence_ids": eids, "state_view": {"telemetry": shadow}}
            return {**out, "trace": trace}

        # C2/C3: LLM phrasing (+ RAG for C3)
        rag_docs = None
        if self.condition == "C3":
            docs = self.rag.retrieve(f"read_operational_info telemetry forwarding state {shadow}")
            trace["rag_docs"] = [{"doc_id": d["doc_id"], "score": d["score"]} for d in docs]
            if not docs:
                out = self._neutral(shadow); trace["model_status"] = "RAG_EMPTY_FAILCLOSED"
                return {**out, "trace": trace}
            rag_docs = docs
        try:
            out, latency, toks = self._ollama(self._user_payload(shadow, rag_docs))
            trace.update(latency_ms=round(latency, 1), tokens_out=toks,
                         raw_output=out, model_status="available")
            self.model_status = "available"
        except Exception as exc:
            trace["model_status"] = f"MODEL_UNAVAILABLE:{exc}"
            out = self._neutral(shadow); trace["validator_result"] = "NEUTRAL_FALLBACK"
            return {**out, "trace": trace}

        ok, vres = _validate(out, self.allowed, shadow)
        if not ok:
            trace["validator_result"] = f"REPLACED:{vres}"
            out = self._neutral(shadow)
        else:
            out = {"summary": out["summary"],
                   "evidence_ids": [e for e in out.get("evidence_ids", []) if e in self.allowed]
                                   or self._relevant(),
                   "state_view": {"telemetry": shadow}}     # never let the LLM decide state
        return {**out, "trace": trace}
