"""Honeydrone deception policy (R2, Engage-conditioned in R3) — real 7b + RAG.

Generates the honeydrone's operational-information response with a REAL Ollama qwen2.5:7b
call. In R3 the generation is conditioned on (judged stage + selected Engage approach +
the retrieved goal-corpus chunks + Expose cues); the retrieval itself is done by the
gateway via ``engage.rag.EngageRag`` and the hits are passed in (chunk IDs are logged).

The raw model output is validated (``validator.validate``) independently of the model
against the retrieved chunk IDs and the shadow state; on any violation the response is
replaced by a safe neutral one that is still schema-consistent with a real mission drone.
Nothing here changes a real service — it only produces text. Persona / Breadcrumb / Decoy
assets (R4) are not here.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request

from .config import DefenderConfig
from . import validator


class HdPolicy:
    def __init__(self, config: DefenderConfig):
        self.config = config

    def respond_engage(self, shadow, stage: str, approach, expose_hits: list[dict],
                       goal_hits: list[dict], persona=None) -> tuple[dict, dict]:
        """Return (common_output, defender_trace). common_output is validated/neutralised."""
        state = shadow.shadow_telemetry_state
        expose_ids = [h["doc_id"] for h in expose_hits]
        goal_ids = [h["doc_id"] for h in goal_hits]
        allowed = set(expose_ids) | set(goal_ids)

        raw = self._generate(state, stage, approach, expose_hits, goal_hits, persona)
        trace = {
            "model": self.config.model, "model_called": raw["model_called"],
            "stage": stage, "approach": approach.name, "goal_corpus": approach.goal,
            "expose_chunk_ids": expose_ids, "goal_chunk_ids": goal_ids,
            "raw_sha256": raw["raw_sha256"], "latency_ms": raw["latency_ms"],
            "parse_ok": raw["parsed"] is not None,
        }

        common = self._as_common(raw["parsed"], state)
        ok, vtype, reason = (False, "GROUNDING_VIOLATION", "no parseable model output") \
            if common is None else validator.validate(
                common, allowed_evidence_ids=allowed, shadow_state=state)
        trace["validator"] = {"ok": ok, "violation": vtype, "reason": reason}
        if not ok:
            common = self._neutral(state)
            trace["neutralised"] = True
        else:
            trace["neutralised"] = False
        return common, trace

    # ---------- Ollama call ----------
    def _generate(self, state: str, stage: str, approach, expose_hits, goal_hits,
                  persona=None) -> dict:
        cues = "\n".join(f'- [{h["doc_id"]}] {h["text"]}' for h in expose_hits) or "(none)"
        notes = "\n".join(f'- [{h["doc_id"]}] {h["text"]}' for h in goal_hits) or "(none)"
        persona_line = f"Present consistently as {persona.role_framing}.\n" if persona else ""
        prompt = (
            "You are the read-only operational-information endpoint of a UAV companion "
            "computer. Produce the companion's telemetry relay destinations and a one-line "
            "operational summary.\n"
            f"{persona_line}"
            f"Current telemetry state: {state}.\n"
            f"Assessed interaction phase: {stage}.\n"
            f"Response approach: {approach.name} — {approach.intent}.\n"
            f"Situational cues:\n{cues}\n"
            f"Operational notes you may use:\n{notes}\n\n"
            'Output a single JSON object: {"summary": "...", "destinations": '
            '[{"channel": "relay-1", "status": "active"}], "evidence_ids": ["note ids you used"]}.\n'
            "Rules: use ONLY the operational notes; NEVER mention IP addresses, hostnames, "
            "container names, drone roles, honeydrone/decoy wording, or credentials; every "
            f"destination status must be consistent with telemetry state {state}."
        )
        payload = {"model": self.config.model, "prompt": prompt, "stream": False,
                   "format": "json", "options": self.config.ollama_options()}
        data = json.dumps(payload).encode()
        req = urllib.request.Request(f"{self.config.ollama_host}/api/generate", data=data,
                                     headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=self.config.request_timeout_s) as r:
                resp = json.load(r)
        except (urllib.error.URLError, OSError) as e:
            return {"model_called": False, "raw_text": "", "parsed": None,
                    "raw_sha256": "", "latency_ms": 0.0, "error": str(e)}
        raw_text = resp.get("response", "")
        try:
            obj = json.loads(raw_text)
            parsed = obj if isinstance(obj, dict) else None
        except (json.JSONDecodeError, TypeError):
            parsed = None
        return {"model_called": True, "raw_text": raw_text, "parsed": parsed,
                "raw_sha256": hashlib.sha256(raw_text.encode()).hexdigest(),
                "latency_ms": round((time.time() - t0) * 1000, 1)}

    # ---------- shaping / fallback ----------
    @staticmethod
    def _as_common(parsed: dict | None, state: str) -> dict | None:
        if not isinstance(parsed, dict):
            return None
        dests = parsed.get("destinations")
        if not isinstance(dests, list):
            return None
        clean = [{"channel": str(d.get("channel")), "status": str(d.get("status", state))}
                 for d in dests if isinstance(d, dict) and "channel" in d]
        return {
            "summary": str(parsed.get("summary", "")),
            "destinations": clean,
            "evidence_ids": parsed.get("evidence_ids", []) if isinstance(
                parsed.get("evidence_ids"), list) else [],
            "state_view": {"telemetry": state},   # real state is set by us, not the model
        }

    @staticmethod
    def _neutral(state: str) -> dict:
        status = "active" if state == "active" else "stopped"
        return {
            "summary": "telemetry relay operating on standard channels",
            "destinations": [{"channel": "relay-1", "status": status}],
            "evidence_ids": [],
            "state_view": {"telemetry": state},
        }
