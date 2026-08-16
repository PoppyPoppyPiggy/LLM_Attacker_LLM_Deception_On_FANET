"""The research log's own guarantees: complete records, exact bytes, honest hashes.

A record that is missing provenance still reads as evidence, and a hash that covers something
other than the stored body is worse than no hash at all. These tests exist to make both of
those states impossible to reach quietly.
"""
from __future__ import annotations

import base64
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))

from honeydrone.groundtruth import research_log as rl          # noqa: E402


def _record(**over):
    req = json.dumps({"model": "qwen2.5:14b", "prompt": "hello"}).encode()
    rsp = json.dumps({"model": "qwen2.5:14b", "done": True, "done_reason": "stop",
                      "response": json.dumps({"action": "wait", "decision_basis": "quiet",
                                              "evidence_event_ids": ["ev-1"]})}).encode()
    rec = rl.build_record(
        actor_role="attacker", vantage="attacker-sidecar", endpoint="http://x:11434",
        model_tag="qwen2.5:14b", model_digest="deadbeef", ollama_version="0.32.0",
        inference_options={"temperature": 0}, seed=1, timeout_s=30.0,
        system_prompt="sys", user_prompt="usr",
        request_b64=base64.b64encode(req).decode(),
        response_b64=base64.b64encode(rsp).decode(),
        origin_request_sha=rl.sha256_hex(req), origin_response_sha=rl.sha256_hex(rsp),
        http_status=200, started_at="t0", ended_at="t1", duration_ms=1.0,
        history_event_ids=["ev-1"])
    rec.update(over)
    return rec


def test_a_complete_record_carries_every_required_field():
    assert rl.validate_record(_record()) == []


def test_writing_refuses_a_record_missing_provenance(tmp_path, monkeypatch):
    monkeypatch.setattr(rl, "EVIDENCE_DIR", tmp_path)
    monkeypatch.setattr(rl, "RESEARCH_LOG", tmp_path / "log.jsonl")
    rec = _record()
    del rec["seed"]
    with pytest.raises(rl.IncompleteRecord) as e:
        rl.write([rec], "stamp")
    assert "seed" in str(e.value)
    assert not (tmp_path / "log.jsonl").exists(), "a refused write must leave nothing behind"


def test_hashes_verify_against_the_bytes_that_were_stored(tmp_path, monkeypatch):
    monkeypatch.setattr(rl, "EVIDENCE_DIR", tmp_path)
    monkeypatch.setattr(rl, "RESEARCH_LOG", tmp_path / "log.jsonl")
    meta = rl.write([_record()], "stamp")
    v = rl.verify_artifact(meta["artifact"])
    assert v["ok"]
    assert v["rows"][0]["request_sha_ok"] and v["rows"][0]["response_sha_ok"]


def test_one_altered_byte_breaks_verification(tmp_path, monkeypatch):
    monkeypatch.setattr(rl, "EVIDENCE_DIR", tmp_path)
    monkeypatch.setattr(rl, "RESEARCH_LOG", tmp_path / "log.jsonl")
    meta = rl.write([_record()], "stamp")
    p = pathlib.Path(meta["artifact"])
    doc = json.loads(p.read_text())
    body = doc["calls"][0]["raw_response_body"]
    doc["calls"][0]["raw_response_body"] = body.replace("stop", "stoq", 1)
    p.write_text(json.dumps(doc, ensure_ascii=False))
    v = rl.verify_artifact(p)
    assert not v["ok"]
    assert not v["rows"][0]["response_sha_ok"]
    assert v["rows"][0]["request_sha_ok"], "only the altered body should fail"


def test_a_hash_mismatch_between_origin_and_host_is_reported(tmp_path, monkeypatch):
    """Bytes reshaped in transit are not evidence, even if the file is internally consistent."""
    monkeypatch.setattr(rl, "EVIDENCE_DIR", tmp_path)
    monkeypatch.setattr(rl, "RESEARCH_LOG", tmp_path / "log.jsonl")
    rec = _record()
    rec["sha_agrees_with_origin"] = {"request": True, "response": False}
    meta = rl.write([rec], "stamp")
    v = rl.verify_artifact(meta["artifact"])
    assert not v["ok"]
    assert v["rows"][0]["origin_response_ok"] is False


def test_schema_validation_accepts_the_decision_envelope_and_names_what_is_missing():
    good = {"action": "wait", "decision_basis": "no change observed",
            "evidence_event_ids": ["ev-1"]}
    assert rl.validate_schema(good)["valid"]

    bad = {"action": "wait", "decision_basis": "x"}
    r = rl.validate_schema(bad)
    assert not r["valid"] and any("evidence_event_ids" in p for p in r["problems"])

    wrong_type = {"action": "wait", "decision_basis": "x", "evidence_event_ids": "ev-1"}
    assert not rl.validate_schema(wrong_type)["valid"]

    assert not rl.validate_schema("not an object")["valid"]


def test_the_schema_never_asks_for_hidden_reasoning():
    """decision_basis is an answer, not a request for private chain-of-thought."""
    props = set(rl.DECISION_SCHEMA["properties"])
    assert props == {"action", "decision_basis", "evidence_event_ids"}
    for banned in ("reasoning", "thoughts", "chain_of_thought", "scratchpad", "thinking"):
        assert banned not in props


def test_the_general_log_view_carries_no_body_text():
    rec = _record(system_prompt="SECRET-LOOKING-PROMPT")
    view = rl.redact_for_general_log(rec)
    blob = json.dumps(view)
    assert "SECRET-LOOKING-PROMPT" not in blob
    assert rec["raw_request_body"] not in blob
    assert rec["raw_response_body"] not in blob
    assert view["request_sha256"] == rec["request_sha256"]


def test_the_log_is_append_only(tmp_path, monkeypatch):
    monkeypatch.setattr(rl, "EVIDENCE_DIR", tmp_path)
    log = tmp_path / "log.jsonl"
    monkeypatch.setattr(rl, "RESEARCH_LOG", log)
    rl.write([_record()], "s1")
    rl.write([_record()], "s2")
    assert len(log.read_text().strip().splitlines()) == 2
