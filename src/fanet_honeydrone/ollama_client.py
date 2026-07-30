"""Minimal Ollama client — connectivity + single-shot generation only.

Deliberately tiny and dependency-free (stdlib ``urllib``). It does NOT contain
attacker prompts, Honeydrone policy, RAG, or any agent logic — those are out of
scope for the skeleton (see ``docs/spec/FOUNDATION.md``). Its job is to prove
the off-board inference substrate works and to record wall-clock latency as a
cost metric (never used to advance simulation time).
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class GenerationResult:
    text: str
    wall_latency_ms: float
    model: str


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    """Thin wrapper over the local Ollama HTTP API (management-plane only).

    Parameters mirror ``configs/models.yaml``. No cloud, no external endpoint.
    """

    def __init__(
        self,
        endpoint: str = "http://127.0.0.1:11434",
        model: str = "qwen2.5:7b",
        timeout_s: float = 30.0,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s

    # -- connectivity ------------------------------------------------------
    def list_models(self) -> list[str]:
        """Return available model tags; raise OllamaError if unreachable."""
        raw = self._get("/api/tags")
        try:
            data = json.loads(raw)
            return [m["name"] for m in data.get("models", [])]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:  # pragma: no cover
            raise OllamaError(f"unexpected /api/tags payload: {exc}") from exc

    def is_available(self, model: str | None = None) -> bool:
        """True if the server is reachable and (optionally) has ``model``."""
        try:
            tags = self.list_models()
        except OllamaError:
            return False
        return True if model is None else model in tags

    # -- generation --------------------------------------------------------
    def generate(self, prompt: str, *, json_format: bool = False) -> GenerationResult:
        """Single-shot, non-streaming generation. Records wall latency."""
        body: dict[str, object] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
        }
        if json_format:
            body["format"] = "json"
        started = time.monotonic()
        raw = self._post("/api/generate", body)
        elapsed_ms = (time.monotonic() - started) * 1000.0
        try:
            data = json.loads(raw)
            return GenerationResult(
                text=data.get("response", ""),
                wall_latency_ms=elapsed_ms,
                model=self.model,
            )
        except json.JSONDecodeError as exc:  # pragma: no cover
            raise OllamaError(f"non-JSON /api/generate response: {exc}") from exc

    # -- transport helpers -------------------------------------------------
    def _get(self, path: str) -> str:
        req = urllib.request.Request(self.endpoint + path, method="GET")
        return self._send(req)

    def _post(self, path: str, body: dict[str, object]) -> str:
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            self.endpoint + path,
            data=data,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        return self._send(req)

    def _send(self, req: urllib.request.Request) -> str:
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                return resp.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise OllamaError(f"Ollama request failed: {exc}") from exc
