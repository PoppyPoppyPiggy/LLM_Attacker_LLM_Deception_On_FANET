"""Ollama access for the component benchmarks.

Reuses :class:`fanet_honeydrone.ollama_client.OllamaClient` for transport and
adds the two things the benchmarks need and the skeleton client does not
expose: token accounting, and a system prompt / seed / temperature per call.

Wall-clock latency stays what it is in the rest of the project — a cost metric.
It never advances simulation time.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

from ..ollama_client import OllamaClient, OllamaError


@dataclass(frozen=True)
class LlmResult:
    text: str
    wall_latency_ms: float
    input_tokens: int
    output_tokens: int
    model: str
    ok: bool
    error: str | None = None

    def parse_json(self) -> tuple[Any | None, str | None]:
        """Parse ``text`` as JSON, tolerating a fenced or prefixed reply."""
        if not self.ok:
            return None, self.error
        raw = self.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1] if "```" in raw[3:] else raw[3:]
            if raw.lstrip().startswith("json"):
                raw = raw.lstrip()[4:]
        try:
            return json.loads(raw), None
        except json.JSONDecodeError:
            start, end = raw.find("{"), raw.rfind("}")
            if start != -1 and end > start:
                try:
                    return json.loads(raw[start : end + 1]), None
                except json.JSONDecodeError as exc:
                    return None, f"unparseable JSON: {exc}"
            return None, "no JSON object in reply"


class BenchLlm(OllamaClient):
    """Single-shot JSON generation with token counts and a fixed decode config."""

    def generate_json(
        self,
        prompt: str,
        *,
        system: str,
        seed: int,
        temperature: float,
        num_predict: int = 320,
    ) -> LlmResult:
        body: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "system": system,
            "stream": False,
            "format": "json",
            "options": {
                "temperature": temperature,
                "seed": seed,
                "num_predict": num_predict,
                "top_p": 0.9,
            },
        }
        started = time.monotonic()
        try:
            raw = self._post("/api/generate", body)
        except OllamaError as exc:
            return LlmResult("", (time.monotonic() - started) * 1000.0, 0, 0, self.model, False, str(exc))
        elapsed_ms = (time.monotonic() - started) * 1000.0
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            return LlmResult("", elapsed_ms, 0, 0, self.model, False, f"non-JSON envelope: {exc}")
        return LlmResult(
            text=data.get("response", ""),
            wall_latency_ms=elapsed_ms,
            input_tokens=int(data.get("prompt_eval_count", 0) or 0),
            output_tokens=int(data.get("eval_count", 0) or 0),
            model=self.model,
            ok=True,
        )

    def embed(self, text: str) -> list[float] | None:
        try:
            raw = self._post("/api/embeddings", {"model": self.model, "prompt": text})
            return json.loads(raw).get("embedding")
        except (OllamaError, json.JSONDecodeError):
            return None
