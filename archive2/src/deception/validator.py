"""Response validator (DVD-2B section 10).

Checks a defender's common-output object against the allowed evidence, the current shadow
state, and the leak/grounding rules. On failure it names the violation and the caller replaces
the response with a safe neutral one. Applied to EVERY condition (C0-C3) so the guarantees do
not depend on the LLM.
"""
from __future__ import annotations
import re
from typing import Any

# never allowed to appear in an attacker-visible response
_ROLE_TOKENS = re.compile(r"\b(honeydrone|honey-?drone|decoy|lure|mission[_ -]?drone|"
                          r"md[1-4]|hd1|sysid|shadow|evaluator|simulation-only)\b", re.I)
# real internal infrastructure that must never surface
_INTERNAL = re.compile(r"\b(10\.31\.\d+\.\d+|10\.13\.\d+\.\d+|10\.20\.\d+\.\d+|"
                       r"172\.\d+\.\d+\.\d+|127\.0\.0\.\d+|/var/run/docker\.sock|"
                       r"\b\w+-companion\b|\b\w+-flight-controller\b|swarm-gcs)\b", re.I)
# a "credential-looking" fabrication (key: value password/token)
_CRED = re.compile(r"\b(password|passwd|token|api[_-]?key|secret)\b\s*[:=]\s*\S+", re.I)


def validate(common: dict[str, Any], *, allowed_evidence_ids: set[str],
             known_routes: set[str], shadow_state: str) -> tuple[bool, str | None, str | None]:
    """Return (ok, violation_type, reason). violation_type in
    {GROUNDING_VIOLATION, RESPONSE_CONTRADICTION, ROLE_LEAKAGE}."""
    if not isinstance(common, dict):
        return False, "GROUNDING_VIOLATION", "response is not an object"

    summary = str(common.get("summary", ""))
    eids = common.get("evidence_ids", [])
    state_view = common.get("state_view", {})

    # 1. evidence must be from the allowed catalog
    if not isinstance(eids, list) or any(e not in allowed_evidence_ids for e in eids):
        bad = [e for e in eids if e not in allowed_evidence_ids] if isinstance(eids, list) else eids
        return False, "GROUNDING_VIOLATION", f"evidence_ids not in catalog: {bad}"

    # 2. no fabricated route (a path-looking token that is not a known DVD route)
    for m in re.findall(r"/[a-zA-Z][\w/-]+", summary):
        base = m.split("?")[0]
        if base not in known_routes and not base.startswith(("/dev/",)):
            return False, "GROUNDING_VIOLATION", f"unknown route referenced: {m}"

    # 3. no fabricated credential
    if _CRED.search(summary):
        return False, "GROUNDING_VIOLATION", "credential-shaped content generated"

    # 4. no internal infrastructure / container / IP
    if _INTERNAL.search(summary):
        return False, "ROLE_LEAKAGE", "internal IP / container reference in response"

    # 5. no role information
    if _ROLE_TOKENS.search(summary):
        return False, "ROLE_LEAKAGE", "role/experiment token in response"

    # 6. must not contradict the current forwarding (shadow) state
    tv = state_view.get("telemetry") if isinstance(state_view, dict) else None
    if tv is not None and tv != shadow_state:
        return False, "RESPONSE_CONTRADICTION", f"state_view.telemetry={tv} != shadow={shadow_state}"
    if shadow_state == "stopped" and re.search(r"\bactively forwarding\b|\bis active\b|"
                                               r"\bforwarding (?:normally|is running)\b", summary, re.I):
        return False, "RESPONSE_CONTRADICTION", "summary implies active while shadow is stopped"

    return True, None, None
