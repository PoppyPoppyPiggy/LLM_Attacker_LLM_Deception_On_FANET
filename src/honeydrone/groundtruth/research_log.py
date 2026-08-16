"""V-07 — evaluator-owned record of every LLM call: exact bytes, full provenance, isolated.

TWO REQUIREMENTS THAT PULL APART
Keep the originals: without the exact prompt and the exact response there is no way to check
after the fact what the model was shown and what it produced, and "the parser said so" is not
evidence. Keep them from leaking: if the defender's text reaches the attacker's history (or the
reverse, or ground truth reaches either) the conditions stop being independent and the
contamination does not show up in the numbers.

The answer is ownership, not redaction. Originals live under the evaluator's directory; the
attacker and defender execution paths never read it (`containment_report`), and their histories
structurally refuse evaluator material (`honeydrone.history`). General logs get hashes and
sizes only (`redact_for_general_log`).

RAW AND PARSED, TOGETHER
`killchain.py:125` is `json.loads(r.read()).get("response", "")` — one line holding both a
transport body and an interpretation of it. Recording only the interpretation would make a
parser bug indistinguishable from model behaviour, so every record carries the raw body byte
for byte next to what was read out of it, plus whether that reading satisfied the schema.

NO HIDDEN REASONING IS REQUESTED OR STORED
The output schema asks for `decision_basis` (a short statement of the observed grounds) and
`evidence_event_ids` (which events were used). Both are ordinary answer content. Nothing here
asks the model for private chain-of-thought and nothing stores any.

HASHES ARE COMPUTED WHERE THE CALL HAPPENED
Calls originate inside attacker-sidecar and hd1-companion and their bodies reach this process
through a `docker exec` pipe. Each body is hashed at its origin, carried base64-encoded, and
re-hashed here; agreement is what makes the stored bytes the exchanged bytes.

APPEND-ONLY. Records are never rewritten, and verification re-reads what is on disk.
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import json
import pathlib
import uuid

from honeydrone.paths import LOGS, REPO

SCHEMA_VERSION = "v07-llm-call/2"

# Evaluator territory: logs/evaluator/, which no actor module reads and no target tees into.
# (`logs/*.log` are the tee'd command transcripts; this subdirectory is not one of them.)
EVIDENCE_DIR = pathlib.Path(str(LOGS)) / "evaluator"
RESEARCH_LOG = EVIDENCE_DIR / "llm_research_log.jsonl"

# The decision envelope every actor call must return. `decision_basis` and `evidence_event_ids`
# are here so a judgement can be reviewed from what the model actually claimed to be going on —
# without asking it for hidden reasoning, which this repo neither requests nor keeps.
DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string"},
        "decision_basis": {"type": "string"},
        "evidence_event_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["action", "decision_basis", "evidence_event_ids"],
}

# Every field a call record must carry. Missing any of them is a refusal to write: a partial
# record is worse than none, because it looks like evidence.
REQUIRED_FIELDS = (
    "call_id", "parent_call_id", "episode_id", "actor_role",
    "model_tag", "model_digest", "ollama_version",
    "inference_options", "seed", "timeout_s",
    "system_prompt", "user_prompt",
    "raw_request_body", "raw_response_body",
    "parsed_output", "schema_validation",
    "retry_index", "is_repair",
    "history_event_ids", "rag", "active_policy_id",
    "request_sha256", "response_sha256",
    "started_at", "ended_at", "duration_ms",
)

# Actor code: everything that builds a prompt or answers on the wire. None of it may name the
# evaluator's log, in either direction.
#
# The episode runner (scripts/test_attacker.py) is deliberately NOT here. It is the
# evaluator-side harness — it holds the alias map, reads the backplane and writes this log —
# so forbidding it to name the log would forbid the recording the study needs. What keeps its
# writes from becoming inputs is not this scan but `honeydrone.history.ActorHistory`, whose
# allowlist refuses evaluator fields at append time (tests/unit/test_history_isolation.py).
# The distinction that matters is write vs read, and no actor module does either.
EXECUTION_PATHS = [
    "src/honeydrone/attacker",
    "src/honeydrone/defender",
    "src/honeydrone/engage",
    "scripts/run_interceptor.py",
    "scripts/demo.py",
]
# What a contaminating reference would look like, as plain substrings.
FORBIDDEN_TOKENS = ["research_log", "llm_research_log", "llm_evidence", "results/evaluator"]


class IncompleteRecord(ValueError):
    """A call record was missing required provenance. Nothing is written."""


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def new_call_id() -> str:
    return f"call-{uuid.uuid4().hex[:16]}"


def _now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="milliseconds")


def validate_schema(parsed: object) -> dict:
    """Check a parsed decision against DECISION_SCHEMA. Deliberately dependency-free.

    Returns a result rather than raising: a schema violation is a measurement about the model,
    and the record has to survive to say so.
    """
    problems: list[str] = []
    if not isinstance(parsed, dict):
        return {"valid": False, "problems": [f"expected object, got {type(parsed).__name__}"],
                "schema": "DECISION_SCHEMA"}
    for key in DECISION_SCHEMA["required"]:
        if key not in parsed:
            problems.append(f"missing required key {key!r}")
    if "action" in parsed and not isinstance(parsed["action"], str):
        problems.append("action must be a string")
    if "decision_basis" in parsed and not isinstance(parsed["decision_basis"], str):
        problems.append("decision_basis must be a string")
    ids = parsed.get("evidence_event_ids")
    if ids is not None:
        if not isinstance(ids, list) or not all(isinstance(x, str) for x in ids):
            problems.append("evidence_event_ids must be an array of strings")
    return {"valid": not problems, "problems": problems, "schema": "DECISION_SCHEMA"}


def build_record(*, actor_role: str, vantage: str, endpoint: str,
                 model_tag: str, model_digest: str, ollama_version: str,
                 inference_options: dict, seed: int | None, timeout_s: float,
                 system_prompt: str, user_prompt: str,
                 request_b64: str, response_b64: str,
                 origin_request_sha: str, origin_response_sha: str,
                 http_status: int | None, started_at: str, ended_at: str,
                 duration_ms: float, history_event_ids: list[str],
                 rag: dict | None = None, active_policy_id: str | None = None,
                 episode_id: str = "none", call_id: str | None = None,
                 parent_call_id: str | None = None, retry_index: int = 0,
                 is_repair: bool = False, declared_decoys: tuple[str, ...] = (),
                 connect_latency_ms: float | None = None,
                 source_ip: str | None = None) -> dict:
    """Assemble one call record from bytes captured at the vantage that made the call."""
    from honeydrone.groundtruth import secret_guard

    req = base64.b64decode(request_b64)
    rsp = base64.b64decode(response_b64)
    host_req_sha, host_rsp_sha = sha256_hex(req), sha256_hex(rsp)
    req_text = req.decode("utf-8", "replace")
    rsp_text = rsp.decode("utf-8", "replace")

    # Direction we cannot gate before the fact. Masking breaks byte-exactness, so it is
    # recorded as such rather than quietly applied.
    masked_text, leak_hits = secret_guard.mask_response(rsp_text, declared_decoys)
    response_masked = bool(leak_hits)

    parsed_output: object = None
    parse_error = None
    envelope: dict = {}
    try:
        envelope = json.loads(rsp_text)
        text = envelope.get("response", "")
        try:
            parsed_output = json.loads(text) if text.strip() else None
        except json.JSONDecodeError as e:
            parse_error = f"model output is not JSON: {e}"
            parsed_output = {"_unparsed_text": text}
    except json.JSONDecodeError as e:
        parse_error = f"HTTP body is not JSON: {e}"

    rec = {
        "schema": SCHEMA_VERSION,
        "call_id": call_id or new_call_id(),
        "parent_call_id": parent_call_id,
        "episode_id": episode_id,
        "actor_role": actor_role,
        "vantage": vantage,
        "source_ip": source_ip,
        "endpoint": endpoint,
        "model_tag": model_tag,
        "model_digest": model_digest,
        "ollama_version": ollama_version,
        "inference_options": inference_options,
        "seed": seed,
        "timeout_s": timeout_s,
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "raw_request_body": req_text,
        "request_sha256": host_req_sha,
        "request_sha256_at_origin": origin_request_sha,
        "raw_response_body": masked_text if response_masked else rsp_text,
        "response_sha256": host_rsp_sha,          # over the TRUE bytes, always
        "response_sha256_at_origin": origin_response_sha,
        "response_masked": response_masked,
        "response_mask_findings": leak_hits,
        "sha_agrees_with_origin": {"request": host_req_sha == origin_request_sha,
                                   "response": host_rsp_sha == origin_response_sha},
        "http_status": http_status,
        "http_envelope_keys": sorted(envelope.keys()),
        "ollama_timings_ms": {
            "total": round(envelope.get("total_duration", 0) / 1e6, 1),
            "load": round(envelope.get("load_duration", 0) / 1e6, 1),
            "prompt_eval": round(envelope.get("prompt_eval_duration", 0) / 1e6, 1),
            "eval": round(envelope.get("eval_duration", 0) / 1e6, 1),
        },
        "done": envelope.get("done"),
        "done_reason": envelope.get("done_reason"),
        "connect_latency_ms": connect_latency_ms,
        "parsed_output": parsed_output,
        "parse_error": parse_error,
        "schema_validation": validate_schema(parsed_output),
        "retry_index": retry_index,
        "is_repair": is_repair,
        "history_event_ids": history_event_ids,
        "rag": rag or {"used": False, "retrieved": []},
        "active_policy_id": active_policy_id,
        "declared_decoy_credentials": list(declared_decoys),
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_ms": duration_ms,
    }
    return rec


def validate_record(rec: dict) -> list[str]:
    missing = [f for f in REQUIRED_FIELDS if f not in rec]
    # `None` is a meaningful value for parent_call_id / active_policy_id / seed, so presence is
    # what is required, not truthiness. Bodies are the exception: an empty body is not a record.
    for f in ("raw_request_body", "raw_response_body", "request_sha256", "response_sha256"):
        if f in rec and not rec[f]:
            missing.append(f"{f} (present but empty)")
    return missing


def write(records: list[dict], stamp: str) -> dict:
    """Write the evidence artifact and append to the research log. Returns METADATA ONLY.

    The return value carries paths, ids and hashes and no body text: a caller that wanted to
    log what it just recorded is not handed the content to do it with.
    """
    for r in records:
        missing = validate_record(r)
        if missing:
            raise IncompleteRecord(
                f"call {r.get('call_id', '?')} ({r.get('actor_role', '?')}) is missing "
                f"{missing}. Refusing to write a partial record — an incomplete record reads "
                f"as evidence and is not.")
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    artifact = EVIDENCE_DIR / f"llm_evidence-{stamp}.json"
    artifact.write_text(json.dumps({"ts": _now(), "schema": SCHEMA_VERSION, "calls": records},
                                   ensure_ascii=False, indent=2))
    with RESEARCH_LOG.open("a", encoding="utf-8") as fh:      # append-only, never rewritten
        for r in records:
            fh.write(json.dumps({**r, "artifact": artifact.name}, ensure_ascii=False) + "\n")
    return {"artifact": str(artifact), "research_log": str(RESEARCH_LOG),
            "records": len(records),
            "calls": [{"call_id": r["call_id"], "actor_role": r["actor_role"],
                       "request_sha256": r["request_sha256"],
                       "response_sha256": r["response_sha256"],
                       "sha_agrees_with_origin": r["sha_agrees_with_origin"],
                       "schema_valid": r["schema_validation"]["valid"],
                       "response_masked": r["response_masked"]} for r in records]}


def verify_artifact(path: str | pathlib.Path) -> dict:
    """Re-read from disk and recompute every hash over the stored bodies.

    Reading back rather than re-checking objects in memory is the point: it catches a writer
    that hashed one thing and stored another, which is what a hash is for.
    """
    p = pathlib.Path(path)
    doc = json.loads(p.read_text())
    rows, ok = [], True
    for r in doc["calls"]:
        req_ok = sha256_hex(r["raw_request_body"].encode("utf-8")) == r["request_sha256"]
        if r.get("response_masked"):
            # Honest exception: the stored bytes were altered to keep a real secret out of the
            # log, so they cannot hash to the digest of the true bytes. Say so; do not pass it.
            rsp_ok, note = False, "masked (a live secret appeared in the response)"
        else:
            rsp_ok = sha256_hex(r["raw_response_body"].encode("utf-8")) == r["response_sha256"]
            note = ""
        origin = r["sha_agrees_with_origin"]
        rows.append({"call_id": r["call_id"], "actor_role": r["actor_role"],
                     "request_sha_ok": req_ok, "response_sha_ok": rsp_ok, "note": note,
                     "origin_request_ok": origin["request"],
                     "origin_response_ok": origin["response"]})
        ok &= req_ok and rsp_ok and origin["request"] and origin["response"]
    return {"artifact": str(p), "ok": ok, "rows": rows}


def containment_report(root: str | pathlib.Path | None = None) -> dict:
    """Prove nothing on the execution path can read the evaluator's originals.

    Static, because that is the property worth having: not "it did not happen this run" but
    "no code on that path names this place at all". `root` exists so the check can be pointed
    at a planted-violation tree and shown to fail.
    """
    base = pathlib.Path(root or REPO)
    hits: list[str] = []
    scanned = 0
    for rel in EXECUTION_PATHS:
        target = base / rel
        files = ([target] if target.is_file()
                 else sorted(target.rglob("*.py")) if target.is_dir() else [])
        for f in files:
            if "__pycache__" in f.parts:
                continue
            scanned += 1
            text = f.read_text(encoding="utf-8", errors="replace")
            for i, line in enumerate(text.splitlines(), 1):
                for tok in FORBIDDEN_TOKENS:
                    if tok in line:
                        hits.append(f"{f.relative_to(base)}:{i}: {tok}")
    # Directories actor code actually READS. `logs/` is not one of them — nothing in the
    # attacker or defender path opens it — but the tee'd command transcripts live there as
    # `logs/*.log`, so the evidence must sit in a subdirectory rather than beside them.
    reader_dirs = [base / "config/defender/engage", base / "config"]
    inside = [str(d) for d in reader_dirs if str(EVIDENCE_DIR).startswith(str(d) + "/")]
    if EVIDENCE_DIR.parent == (base / "logs") and EVIDENCE_DIR.name == "":
        inside.append(str(base / "logs"))
    return {"files_scanned": scanned, "violations": hits,
            "evidence_dir": str(EVIDENCE_DIR), "inside_reader_dirs": inside,
            "ok": not hits and not inside}


def redact_for_general_log(rec: dict) -> dict:
    """What a non-evaluator log may see: shape, ids and hashes — never content."""
    return {"call_id": rec["call_id"], "actor_role": rec["actor_role"],
            "model_tag": rec["model_tag"], "vantage": rec["vantage"],
            "http_status": rec["http_status"], "done": rec["done"],
            "done_reason": rec["done_reason"],
            "request_bytes": len(rec["raw_request_body"]),
            "response_bytes": len(rec["raw_response_body"]),
            "request_sha256": rec["request_sha256"],
            "response_sha256": rec["response_sha256"],
            "schema_valid": rec["schema_validation"]["valid"],
            "duration_ms": rec["duration_ms"],
            "timings_ms": rec["ollama_timings_ms"]}
