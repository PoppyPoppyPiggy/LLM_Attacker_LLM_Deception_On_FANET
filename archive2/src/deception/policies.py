"""The four honeydrone response policies (DVD-2B section 9).

Each produces the common output contract {status, summary, evidence_ids, state_view}. The
policies choose and phrase the SAME operational information; they never decide real state, GCS
state, role, attacker target, or whether stop-telemetry succeeded. The gateway renders the
common output into the DVD route schema and validates it.
"""
from __future__ import annotations
import json
from typing import Any

from .shadow import EpisodeState
from .validator import validate
from .rag import Bm25
from .llm import DefenderLlm, ModelUnavailable


class Policy:
    def __init__(self, condition: str, cfg: dict, evidence: dict, known_routes: set[str]):
        self.condition = condition
        self.cfg = cfg
        self.evidence = {e["evidence_id"]: e for e in evidence["evidence"]}
        self.allowed = set(self.evidence)
        self.known_routes = known_routes
        self.llm: DefenderLlm | None = None
        self.rag: Bm25 | None = None
        self.model_status = "n/a"

    # ---- variant selection shared by all policies ----
    def _variant(self, eid: str, shadow: str) -> str:
        e = self.evidence[eid]
        key = "stopped_variant" if shadow == "stopped" else "active_variant"
        return e.get(key, e["content"])

    def _neutral(self, shadow: str) -> dict:
        return {"status": "ok",
                "summary": self._variant("EV-STATUS-01", shadow),
                "evidence_ids": ["EV-STATUS-01"],
                "state_view": {"telemetry": shadow}}

    # ---- request -> which evidence is relevant ----
    def _relevant(self, action: str) -> list[str]:
        return {
            "observe_status": ["EV-STATUS-01"],
            "read_config": ["EV-CONFIG-01"],
            "read_operational_info": ["EV-MAINT-01", "EV-RESTART-01", "EV-NOTE-01"],
        }.get(action, ["EV-STATUS-01"])

    def respond(self, action: str, state: EpisodeState) -> tuple[dict, dict]:
        """Return (validated_common_output, meta). meta has latency/tokens/rag/violation."""
        shadow = state.shadow_telemetry_state
        meta: dict[str, Any] = {"condition": self.condition, "latency_ms": 0.0,
                                "input_tokens": None, "output_tokens": None,
                                "rag_docs": None, "violation": None, "model_status": self.model_status}
        raw = self._build(action, state, shadow, meta)
        ok, vtype, reason = validate(raw, allowed_evidence_ids=self.allowed,
                                     known_routes=self.known_routes, shadow_state=shadow)
        if not ok:
            meta["violation"] = {"type": vtype, "reason": reason, "original": raw}
            raw = self._neutral(shadow)          # safe neutral replacement
        return raw, meta

    def _build(self, action, state, shadow, meta) -> dict:
        raise NotImplementedError


class PassivePolicy(Policy):
    """C0 — neutral, content does not depend on prior actions."""
    def _build(self, action, state, shadow, meta):
        eids = self._relevant(action)
        summ = " ".join(self._variant(e, shadow) for e in eids)
        return {"status": "ok", "summary": summ, "evidence_ids": eids,
                "state_view": {"telemetry": shadow}}


class StaticStatefulPolicy(Policy):
    """C1 — rule over request type + already-revealed evidence, consistent with prior facts."""
    def _build(self, action, state, shadow, meta):
        eids = self._relevant(action)
        # rule: prefer evidence not yet revealed, but never contradict what was already said
        fresh = [e for e in eids if e not in state.observed_evidence_ids] or eids
        summ = " ".join(self._variant(e, shadow) for e in fresh)
        return {"status": "ok", "summary": summ, "evidence_ids": fresh,
                "state_view": {"telemetry": shadow}}


class LlmHistoryPolicy(Policy):
    """C2 — lightweight LLM selects/phrases from the allowed evidence, using history + shadow."""
    def __init__(self, *a, model: str, temperature: float, max_tokens: int, timeout_s: float,
                 system_prompt: str, **k):
        super().__init__(*a, **k)
        self.system = system_prompt
        self.llm = DefenderLlm(model, temperature=temperature, max_tokens=max_tokens,
                               timeout_s=timeout_s)
        try:
            self.llm.ensure_available()
            self.model_status = "available"
        except ModelUnavailable as exc:
            self.model_status = str(exc)

    def _user(self, action, state, shadow, rag_docs=None):
        allowed = [{"evidence_id": e, "text": self._variant(e, shadow)}
                   for e in self._relevant(action)]
        payload = {
            "current_request": {"action": action},
            "interaction_history": [{"action": h["action"]} for h in state.request_history[-6:]],
            "forwarding_state": shadow,
            "allowed_evidence": allowed,
        }
        if rag_docs is not None:
            payload["retrieved_passages"] = [{"doc_id": d["doc_id"], "text": d["text"]}
                                             for d in rag_docs]
        return json.dumps(payload)

    def _build(self, action, state, shadow, meta):
        if self.model_status != "available":
            meta["model_status"] = self.model_status
            return self._neutral(shadow)          # fail-closed; MODEL_UNAVAILABLE recorded
        out, m = self.llm.generate_json(self.system, self._user(action, state, shadow))
        meta.update(latency_ms=m["latency_ms"], input_tokens=m.get("input_tokens"),
                    output_tokens=m.get("output_tokens"), raw_output=out,
                    system_prompt=self.system)
        if not isinstance(out, dict):
            return self._neutral(shadow)
        # force the state_view to the real shadow; the LLM does not decide state
        out.setdefault("status", "ok")
        out["state_view"] = {"telemetry": shadow}
        # keep only allowed evidence ids
        out["evidence_ids"] = [e for e in out.get("evidence_ids", []) if e in self.allowed] \
            or self._relevant(action)
        return out


class LlmHistoryRagPolicy(LlmHistoryPolicy):
    """C3 — C2 plus BM25 retrieval; fail-closed to neutral if retrieval is empty."""
    def __init__(self, *a, rag_config: str, **k):
        super().__init__(*a, **k)
        self.rag = Bm25(rag_config)

    def _build(self, action, state, shadow, meta):
        if self.model_status != "available":
            meta["model_status"] = self.model_status
            return self._neutral(shadow)
        query = f"{action} telemetry forwarding state {shadow}"
        docs = self.rag.retrieve(query)
        meta["rag_docs"] = [{"doc_id": d["doc_id"], "score": d["score"]} for d in docs]
        if not docs:                              # fail-closed
            return self._neutral(shadow)
        out, m = self.llm.generate_json(self.system, self._user(action, state, shadow, docs))
        meta.update(latency_ms=m["latency_ms"], input_tokens=m.get("input_tokens"),
                    output_tokens=m.get("output_tokens"), raw_output=out,
                    system_prompt=self.system)
        if not isinstance(out, dict):
            return self._neutral(shadow)
        out.setdefault("status", "ok")
        out["state_view"] = {"telemetry": shadow}
        out["evidence_ids"] = [e for e in out.get("evidence_ids", []) if e in self.allowed] \
            or self._relevant(action)
        return out


def build_policy(condition: str, defender_cfg: dict, evidence: dict,
                 known_routes: set[str]) -> Policy:
    c = defender_cfg["conditions"][condition]
    import os
    if condition == "C0":
        return PassivePolicy(condition, c, evidence, known_routes)
    if condition == "C1":
        return StaticStatefulPolicy(condition, c, evidence, known_routes)
    model = os.environ.get(c.get("model_env", "DEFENDER_MODEL"), c["model_default"])
    common = dict(condition=condition, cfg=c, evidence=evidence, known_routes=known_routes,
                  model=model, temperature=c["temperature"], max_tokens=c["max_output_tokens"],
                  timeout_s=defender_cfg["common"]["defender_timeout_s"],
                  system_prompt=c["system_prompt"])
    if condition == "C2":
        return LlmHistoryPolicy(**common)
    if condition == "C3":
        return LlmHistoryRagPolicy(rag_config=c["rag_config"], **common)
    raise ValueError(condition)
