"""Defender LLM client (DVD-2B section 9). Local Ollama only; no cloud.

If the configured model is not present, raises MODEL_UNAVAILABLE — the caller records it and
does NOT silently substitute another model.
"""
from __future__ import annotations
import json, time, urllib.request, urllib.error


class ModelUnavailable(RuntimeError):
    pass


class DefenderLlm:
    def __init__(self, model: str, endpoint: str = "http://127.0.0.1:11434",
                 temperature: float = 0.0, max_tokens: int = 256, timeout_s: float = 60.0,
                 seed: int | None = None, top_p: float | None = None,
                 num_ctx: int | None = None):
        self.model = model
        self.endpoint = endpoint.rstrip("/")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s
        # Optional decoding controls. Left None -> not sent (preserves prior behaviour, e.g.
        # for the defender). The attacker sets them so its sampling is fully specified and
        # reproducible (UNIT-1 §6).
        self.seed = seed
        self.top_p = top_p
        self.num_ctx = num_ctx

    def options(self) -> dict:
        opts = {"temperature": self.temperature, "num_predict": self.max_tokens}
        if self.seed is not None:
            opts["seed"] = self.seed
        if self.top_p is not None:
            opts["top_p"] = self.top_p
        if self.num_ctx is not None:
            opts["num_ctx"] = self.num_ctx
        return opts

    def _get(self, path: str):
        with urllib.request.urlopen(self.endpoint + path, timeout=10) as r:
            return json.loads(r.read().decode())

    def ensure_available(self) -> None:
        try:
            tags = self._get("/api/tags")
        except Exception as exc:
            raise ModelUnavailable(f"ollama unreachable: {exc}") from exc
        names = {m.get("name") for m in tags.get("models", [])}
        if self.model not in names and f"{self.model}:latest" not in names:
            raise ModelUnavailable(f"MODEL_UNAVAILABLE: {self.model} not pulled (have {sorted(names)})")

    def generate_json(self, system: str, user: str) -> tuple[dict | None, dict]:
        """Return (parsed_or_None, meta). meta carries latency + token counts."""
        body = {
            "model": self.model, "system": system, "prompt": user,
            "stream": False, "format": "json",
            "options": self.options(),
        }
        data = json.dumps(body).encode()
        req = urllib.request.Request(self.endpoint + "/api/generate", data=data,
                                     headers={"Content-Type": "application/json"})
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                raw = json.loads(r.read().decode())
        except urllib.error.URLError as exc:
            return None, {"latency_ms": max(0.0,(time.monotonic() - t0) * 1000), "error": str(exc),
                          "input_tokens": None, "output_tokens": None}
        meta = {
            "latency_ms": max(0.0,(time.monotonic() - t0) * 1000),
            "input_tokens": raw.get("prompt_eval_count"),
            "output_tokens": raw.get("eval_count"),
        }
        try:
            return json.loads(raw.get("response", "")), meta
        except (json.JSONDecodeError, TypeError):
            meta["parse_error"] = True
            return None, meta
