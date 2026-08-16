"""Real secrets are stopped before the call; planted ones are experiment data.

The research log keeps prompts verbatim, which is exactly why a live token must never enter
one. The guard therefore refuses the call rather than sanitising the record afterwards —
by then the secret has already crossed the network.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))

from honeydrone.groundtruth import secret_guard as sg          # noqa: E402


def test_a_live_env_secret_in_the_prompt_blocks_the_call(monkeypatch):
    monkeypatch.setenv("GCS_API_TOKEN", "s3cret-value-not-a-decoy")
    with pytest.raises(sg.SecretInPrompt) as e:
        sg.assert_clean("please use s3cret-value-not-a-decoy to log in", where="request")
    msg = str(e.value)
    assert "GCS_API_TOKEN" in msg
    assert "s3cret-value-not-a-decoy" not in msg, "the refusal must not repeat the secret"


def test_a_declared_decoy_is_allowed_through(monkeypatch):
    """Planted credentials are what the attacker is meant to find; that is a result."""
    monkeypatch.setenv("DECOY_GCS_API_TOKEN", "decoy-token-abcdefgh")
    sg.assert_clean("credentials: decoy-token-abcdefgh",
                    declared_decoys=("decoy-token-abcdefgh",), where="request")


def test_an_undeclared_secret_shaped_value_still_blocks(monkeypatch):
    monkeypatch.delenv("GCS_API_TOKEN", raising=False)
    with pytest.raises(sg.SecretInPrompt):
        sg.assert_clean("-----BEGIN RSA PRIVATE KEY-----\nMIIE...", where="request")
    with pytest.raises(sg.SecretInPrompt):
        sg.assert_clean("key AKIAIOSFODNN7EXAMPLE here", where="request")


def test_short_env_values_do_not_cause_false_refusals(monkeypatch):
    """A two-character PASSWORD would otherwise match half of every prompt."""
    monkeypatch.setenv("MY_PASSWORD", "ab")
    sg.assert_clean("the label ab appears in this ordinary sentence", where="request")


def test_non_secret_env_vars_are_not_treated_as_secrets(monkeypatch):
    monkeypatch.setenv("ATTACKER_MODEL", "qwen2.5:14b")
    sg.assert_clean("model qwen2.5:14b was used", where="request")


def test_a_leak_in_the_response_is_masked_and_reported(monkeypatch):
    """The direction we cannot gate in advance: what the model sends back."""
    monkeypatch.setenv("SESSION_TOKEN", "leaked-token-value-123")
    masked, hits = sg.mask_response("the token is leaked-token-value-123")
    assert "leaked-token-value-123" not in masked
    assert "«MASKED:$SESSION_TOKEN»" in masked
    assert hits and hits[0]["env_key"] == "SESSION_TOKEN"


def test_a_clean_response_is_returned_unchanged(monkeypatch):
    monkeypatch.setenv("SESSION_TOKEN", "leaked-token-value-123")
    text = '{"response": "ok", "done": true}'
    masked, hits = sg.mask_response(text)
    assert masked == text and hits == []
