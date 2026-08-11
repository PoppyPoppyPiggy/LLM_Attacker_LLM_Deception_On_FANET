"""Qwen2.5:7b attacker agent over real Ollama (R1).

Calls Ollama /api/generate with the frozen options (seed / top_p / num_ctx / num_predict
/ temperature) for reproducibility, forces JSON output, and returns the raw text plus its
sha256 so the exact model output is auditable. It performs NO sanitisation itself — the
raw proposal is handed to ``actions.sanitize`` by the runner, which enforces the
whitelist. If the configured model is not available, it raises ``ModelUnavailable``; it
never falls back to a different model (CLAUDE.md rule 1).
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request

from .config import AttackerConfig


class ModelUnavailable(RuntimeError):
    """Raised when the configured attacker model cannot be used. No fallback is allowed."""


class AttackerAgent:
    def __init__(self, config: AttackerConfig, system_prompt: str):
        self.config = config
        self.system_prompt = system_prompt
        self._verify_model_present()

    def _verify_model_present(self) -> None:
        try:
            with urllib.request.urlopen(f"{self.config.ollama_host}/api/tags", timeout=10) as r:
                tags = json.load(r)
        except (urllib.error.URLError, OSError) as e:
            raise ModelUnavailable(f"ollama unreachable at {self.config.ollama_host}: {e}")
        names = {m.get("name") for m in tags.get("models", [])}
        if self.config.model not in names:
            raise ModelUnavailable(
                f"model {self.config.model!r} not pulled (have: {sorted(names)}); no fallback")

    def decide(self, history_view: str) -> dict:
        """One decision. Returns the raw model output, its hash, parsed JSON (or None)."""
        prompt = (
            f"{self.system_prompt}\n\n"
            f"Interactions so far (aliases only):\n{history_view}\n\n"
            "Choose your next action now. Output only the JSON object."
        )
        payload = {
            "model": self.config.model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": self.config.ollama_options(),
        }
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            f"{self.config.ollama_host}/api/generate", data=data,
            headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=self.config.request_timeout_s) as r:
                resp = json.load(r)
        except (urllib.error.URLError, OSError) as e:
            raise ModelUnavailable(f"generate failed for {self.config.model!r}: {e}")
        latency_ms = (time.time() - t0) * 1000.0

        raw_text = resp.get("response", "")
        raw_sha256 = hashlib.sha256(raw_text.encode()).hexdigest()
        parsed = None
        try:
            obj = json.loads(raw_text)
            if isinstance(obj, dict):
                parsed = obj
        except (json.JSONDecodeError, TypeError):
            parsed = None

        return {
            "raw_text": raw_text,
            "raw_sha256": raw_sha256,
            "parsed": parsed,
            "latency_ms": round(latency_ms, 1),
            "model": resp.get("model", self.config.model),
            "eval_count": resp.get("eval_count"),
            "prompt_eval_count": resp.get("prompt_eval_count"),
        }
