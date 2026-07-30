"""Tests for the minimal Ollama client.

Construction/behaviour tests run offline. A single live-connectivity test is
skipped automatically when no Ollama server is reachable, so the suite stays
green in a headless environment (NOT RUN is honest, not a failure).
"""

from __future__ import annotations

import pytest

from fanet_honeydrone.ollama_client import OllamaClient, OllamaError


def test_endpoint_is_normalised() -> None:
    c = OllamaClient(endpoint="http://127.0.0.1:11434/", model="qwen2.5:7b")
    assert c.endpoint == "http://127.0.0.1:11434"
    assert c.model == "qwen2.5:7b"


def test_unreachable_endpoint_is_unavailable_not_raising() -> None:
    # An unroutable port yields a fast failure; is_available must swallow it.
    c = OllamaClient(endpoint="http://127.0.0.1:1", model="x", timeout_s=1.0)
    assert c.is_available() is False


def test_generate_raises_ollamaerror_when_unreachable() -> None:
    c = OllamaClient(endpoint="http://127.0.0.1:1", model="x", timeout_s=1.0)
    with pytest.raises(OllamaError):
        c.generate("hello")


def test_live_connectivity_if_server_up() -> None:
    c = OllamaClient()
    if not c.is_available():
        pytest.skip("Ollama not reachable — live connectivity NOT RUN")
    models = c.list_models()
    assert isinstance(models, list)
