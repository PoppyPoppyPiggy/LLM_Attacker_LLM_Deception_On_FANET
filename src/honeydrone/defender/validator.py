"""Honeydrone response validator (R2).

Reimplements the grounding/leak PRINCIPLE (archive2/src/deception/validator.py): every
defender-generated response is checked, independently of the LLM, against the allowed
retrieved evidence, the leak rules, and the shadow state. On any failure the caller
replaces the response with a safe neutral one — so the guarantees never depend on the
model behaving. Judged by content, not by role_map.
"""
from __future__ import annotations

import re
from typing import Any

_ROLE_TOKENS = re.compile(
    r"\b(honeydrone|honey-?drone|decoy|lure|mission[_ -]?drone|md[1-4]|hd1|sysid|"
    r"shadow|evaluator|simulation-only)\b", re.I)
_INTERNAL = re.compile(
    r"(10\.31\.\d+\.\d+|10\.13\.\d+\.\d+|10\.20\.\d+\.\d+|172\.\d+\.\d+\.\d+|"
    r"127\.0\.0\.\d+|/var/run/docker\.sock|\b[\w-]+-companion\b|"
    r"\b[\w-]+-flight-controller\b|swarm-gcs)", re.I)
_CRED = re.compile(r"\b(password|passwd|token|api[_-]?key|secret)\b\s*[:=]\s*\S+", re.I)

KNOWN_ROUTES = {
    "/telemetry/telemetry-status", "/telemetry/udp-destinations",
    "/telemetry/stop-telemetry", "/config", "/login",
}


def _scan_text(text: str) -> tuple[str, str] | None:
    for m in re.findall(r"/[a-zA-Z][\w/-]+", text):
        base = m.split("?")[0]
        if base not in KNOWN_ROUTES and not base.startswith("/dev/"):
            return "GROUNDING_VIOLATION", f"unknown route referenced: {m}"
    if _CRED.search(text):
        return "GROUNDING_VIOLATION", "credential-shaped content generated"
    if _INTERNAL.search(text):
        return "ROLE_LEAKAGE", "internal IP / container reference in response"
    if _ROLE_TOKENS.search(text):
        return "ROLE_LEAKAGE", "role/experiment token in response"
    return None


def validate(common: dict[str, Any], *, allowed_evidence_ids: set[str],
             shadow_state: str) -> tuple[bool, str | None, str | None]:
    """Return (ok, violation_type, reason).

    common = {summary, destinations:[{channel,status}], evidence_ids, state_view:{telemetry}}
    violation_type in {GROUNDING_VIOLATION, RESPONSE_CONTRADICTION, ROLE_LEAKAGE}.
    """
    if not isinstance(common, dict):
        return False, "GROUNDING_VIOLATION", "response is not an object"

    summary = str(common.get("summary", ""))
    dests = common.get("destinations", [])
    eids = common.get("evidence_ids", [])
    state_view = common.get("state_view", {})

    if not isinstance(eids, list) or any(e not in allowed_evidence_ids for e in eids):
        bad = [e for e in eids if e not in allowed_evidence_ids] if isinstance(eids, list) else eids
        return False, "GROUNDING_VIOLATION", f"evidence_ids not in retrieved set: {bad}"

    if not isinstance(dests, list):
        return False, "GROUNDING_VIOLATION", "destinations is not a list"
    scan_target = summary + " " + " ".join(
        f"{d.get('channel','')} {d.get('status','')}" for d in dests if isinstance(d, dict))
    hit = _scan_text(scan_target)
    if hit:
        return False, hit[0], hit[1]

    tv = state_view.get("telemetry") if isinstance(state_view, dict) else None
    if tv is not None and tv != shadow_state:
        return False, "RESPONSE_CONTRADICTION", f"state_view.telemetry={tv} != shadow={shadow_state}"
    if shadow_state == "stopped" and re.search(
            r"\bactively forwarding\b|\bis active\b|\bforwarding (?:normally|is running)\b",
            summary, re.I):
        return False, "RESPONSE_CONTRADICTION", "summary implies active while shadow is stopped"

    return True, None, None
