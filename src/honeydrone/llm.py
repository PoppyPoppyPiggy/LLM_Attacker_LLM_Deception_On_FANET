"""Where inference lives, and which model each role uses. Single source for both.

WHY THIS MODULE EXISTS
Inference is off-board: Ollama runs on the Windows host, and the Kali VM and every container
reach it over the VMware adapter. `127.0.0.1:11434` means something different in each of those
places and is never the right answer in any of them, so the address cannot be a code default.
It came from the environment (or `.env`) or it is not set — and if it is not set, callers fail
closed rather than guessing.

The model tags live here for the same reason they must not be repeated: DESIGN §4 fixes the
attacker at 14B and the defender at 7B, and a tag duplicated across config.py, a script default
and an .env would let those drift apart silently. Callers ask this module.

NO SUBSTITUTION, EVER. There is no fallback model and no cloud fallback. If the configured tag
is absent from the endpoint, that is a failed run, not a smaller model (attacker/config.py and
DESIGN §4 both say so).

PRECEDENCE, most specific first:
    ATTACKER_OLLAMA_BASE_URL / DEFENDER_OLLAMA_BASE_URL   role-specific
    OLLAMA_BASE_URL                                       both roles
    OLLAMA_HOST                                           legacy name, still honoured
Values come from the process environment first and from <repo>/.env second, so an operator can
override a run without editing a file. `.env` is gitignored; `.env.example` carries placeholders.
"""
from __future__ import annotations

import os
import pathlib

from honeydrone.paths import REPO

# DESIGN §4. These two strings are the whole vocabulary of "which model" in this repo.
MODEL_TAGS = {"attacker": "qwen2.5:14b", "defender": "qwen2.5:7b"}

# Establishing a TCP connection and waiting for a 14B model to think are different failures and
# deserve different bounds. The inference timeout stays in each role's frozen config, because it
# is an experiment parameter; this one is plumbing.
CONNECT_TIMEOUT_S = 5.0

_ENV_KEYS = {
    "attacker": ("ATTACKER_OLLAMA_BASE_URL", "OLLAMA_BASE_URL", "OLLAMA_HOST"),
    "defender": ("DEFENDER_OLLAMA_BASE_URL", "OLLAMA_BASE_URL", "OLLAMA_HOST"),
}
_MODEL_KEYS = {"attacker": "ATTACKER_MODEL", "defender": "DEFENDER_MODEL"}


class EndpointUnset(RuntimeError):
    """No inference endpoint configured. Raised instead of falling back to a guess."""


def _dotenv() -> dict[str, str]:
    """Parse <repo>/.env. Deliberately tiny: no dependency, no interpolation, no export."""
    path = pathlib.Path(REPO) / ".env"
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _lookup(keys: tuple[str, ...]) -> str:
    env_file = _dotenv()
    for k in keys:
        v = os.environ.get(k) or env_file.get(k)
        if v:
            return v.rstrip("/")
    return ""


def base_url(role: str) -> str:
    """Configured endpoint for this role, or "" if none is configured."""
    if role not in _ENV_KEYS:
        raise ValueError(f"unknown role {role!r}; expected one of {sorted(_ENV_KEYS)}")
    return _lookup(_ENV_KEYS[role])


def require_base_url(role: str) -> str:
    url = base_url(role)
    if not url:
        raise EndpointUnset(
            f"no inference endpoint for role {role!r}. Set one of "
            f"{', '.join(_ENV_KEYS[role])} in the environment or in <repo>/.env "
            f"(see .env.example). There is no default: 127.0.0.1 is not the Windows host "
            f"from the VM, and is not the VM from a container.")
    return url


def model(role: str) -> str:
    """Model tag for this role. The env override exists for provenance experiments only —
    it never fires implicitly, and nothing in this repo substitutes a model on failure."""
    if role not in MODEL_TAGS:
        raise ValueError(f"unknown role {role!r}; expected one of {sorted(MODEL_TAGS)}")
    return os.environ.get(_MODEL_KEYS[role]) or _dotenv().get(_MODEL_KEYS[role]) \
        or MODEL_TAGS[role]


# --------------------------------------------------------------------------- the one call site

def generate_exact(base_url: str, model: str, prompt: str, *, system: str = "",
                   options: dict | None = None, timeout: float = 120.0,
                   fmt: dict | None = None, keep_alive: str = "15m") -> dict:
    """One non-streaming /api/generate, returning the EXACT bytes in both directions.

    Both actors call inference through here so the research log can hold what was really sent
    and really received rather than a re-serialisation of it. Returning the bodies (instead of
    just the parsed answer) is the whole point: `json.loads(...).get("response")` is an
    interpretation, and an interpretation cannot be the evidence for itself.

    Fails closed. No fallback model, no retry onto a different endpoint, no cloud.
    """
    import hashlib
    import json
    import time
    import urllib.error
    import urllib.request

    from honeydrone.groundtruth import secret_guard

    payload = {"model": model, "prompt": prompt, "stream": False,
               "options": options or {}, "keep_alive": keep_alive}
    if system:
        payload["system"] = system
    if fmt:
        payload["format"] = fmt
    body = json.dumps(payload).encode("utf-8")
    # Before it leaves this process — a live secret must not reach the model or the log.
    secret_guard.assert_clean(body.decode("utf-8"), (), where=f"{model} request body")

    req = urllib.request.Request(f"{base_url}/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        raw, status = e.read(), e.code
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"FAILED: inference endpoint unreachable at {base_url}: {e}") from e
    ended = time.time()

    envelope = {}
    try:
        envelope = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError:
        pass
    return {"request_body": body, "response_body": raw, "http_status": status,
            "request_sha256": hashlib.sha256(body).hexdigest(),
            "response_sha256": hashlib.sha256(raw).hexdigest(),
            "envelope": envelope, "text": envelope.get("response", ""),
            "usage": usage(envelope),
            "started_at": started, "ended_at": ended,
            "duration_ms": round((ended - started) * 1000, 1)}


# ------------------------------------------------------------------------------ what it cost

# Ollama reports these on every non-streaming /api/generate. Counts are tokens; durations are
# NANOSECONDS. Nothing here is derived, estimated or tokenised locally: a field the server did
# not send stays None, because a token count invented from string length is not a measurement.
_USAGE_COUNTS = ("prompt_eval_count", "eval_count")
_USAGE_NS = ("prompt_eval_duration", "eval_duration", "total_duration", "load_duration")


def usage(envelope: dict | None) -> dict:
    """The server's own accounting of one call, or nulls with the reason it is missing.

    WHY THIS IS HERE AND NOT AT EACH CALL SITE. Both actors were keeping `duration_ms` — a
    locally measured wall clock — and discarding the envelope, so E1's token metrics were
    NOT_MEASURED while the numbers were sitting in a response body the adapter already
    returned. Extracting them in two places would be two chances to disagree about units.
    """
    e = envelope or {}
    out: dict = {"measured": False, "not_measured_reason": None}
    for k in _USAGE_COUNTS:
        v = e.get(k)
        out[k] = int(v) if isinstance(v, (int, float)) else None
    for k in _USAGE_NS:
        v = e.get(k)
        # ns -> ms at the boundary, so no consumer has to know the server's unit.
        out[k.replace("duration", "ms")] = round(v / 1e6, 3) \
            if isinstance(v, (int, float)) else None
    out["measured"] = all(out[k] is not None for k in _USAGE_COUNTS)
    if not out["measured"]:
        out["not_measured_reason"] = (
            "no response envelope" if not e else
            "endpoint returned no token counts for this call")
    return out
