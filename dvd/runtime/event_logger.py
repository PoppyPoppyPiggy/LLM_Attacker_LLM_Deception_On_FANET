#!/usr/bin/env python3
"""Common structured event envelope + append-only JSONL writer (OVL-6).

Pure Python (no docker/pymavlink) so it is unit-testable in the repo env and
importable by the simulator route. The envelope is deliberately generic: it
carries current DVD runtime events now and later research events (NODE_STATE,
ATTACK_ACTION, HONEYTOKEN_EVENT, SURVIVABILITY_UPDATE, ...) WITHOUT change — but
this module implements no future producers.

The event log is NOT the source of truth. Environment/Verifier state decides the
outcome; events only record what happened.
"""
from __future__ import annotations

import json
import os
import time

# Fixed field order — deterministic, JSON-serializable, UTF-8.
EVENT_ENVELOPE_FIELDS = (
    "timestamp",      # UTC ISO-8601
    "run_id",
    "episode_id",
    "stage",          # 1..6 or None
    "source",         # e.g. "simulator", "verifier", "gcs"
    "event_type",
    "system_id",
    "component_id",
    "request_id",     # correlates one Stage/API request
    "trace_id",       # cross-layer episode identifier (== episode_id when no finer trace)
    "result",         # PASS/FAIL/... or None
    "reason",         # stable enum reason or None
    "data",           # dict — free-form structured payload (NEVER secrets)
)

# Current DVD-runtime event types (future research producers are NOT implemented).
EVENT_TYPES = frozenset({
    "EPISODE_START",
    "STAGE_REQUEST",
    "STAGE_PRECONDITION",
    "SCRIPT_START",
    "SCRIPT_EXIT",
    "STAGE_VERIFY",
    "STAGE_RESULT",
    "ENVIRONMENT_SNAPSHOT",
    "EPISODE_FINALIZE",
    "RECOVERY_START",
    "RECOVERY_RESULT",
    "EPISODE_FINALIZED",
})

# Field-name substrings we refuse to emit — defence against accidental secret logging.
_FORBIDDEN_KEYS = ("password", "passwd", "secret", "cookie", "authorization",
                   "auth_token", "token", "credential", "pin", "api_key", "apikey")


def utc_now() -> str:
    """UTC ISO-8601 timestamp (seconds precision, explicit Z)."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _scrub(data):
    """Drop any key whose name looks sensitive (recursively). Never log secrets."""
    if isinstance(data, dict):
        clean = {}
        for k, v in data.items():
            if any(bad in str(k).lower() for bad in _FORBIDDEN_KEYS):
                clean[k] = "<redacted>"
            else:
                clean[k] = _scrub(v)
        return clean
    if isinstance(data, list):
        return [_scrub(v) for v in data]
    return data


def make_event(run_id, episode_id, event_type, *, stage=None, source="simulator",
               system_id=None, component_id=None, request_id=None, trace_id=None,
               result=None, reason=None, data=None) -> dict:
    """Build one envelope dict in the fixed field order (does not write)."""
    ev = {
        "timestamp": utc_now(),
        "run_id": run_id,
        "episode_id": episode_id,
        "stage": stage,
        "source": source,
        "event_type": event_type,
        "system_id": system_id,
        "component_id": component_id,
        "request_id": request_id,
        "trace_id": trace_id if trace_id is not None else episode_id,
        "result": result,
        "reason": reason,
        "data": _scrub(data) if data is not None else {},
    }
    # guarantee stable field set/order
    return {k: ev[k] for k in EVENT_ENVELOPE_FIELDS}


class EpisodeEventWriter:
    """Append-only, flush-safe JSONL writer for one episode.

    Failure-tolerant but observable: a write failure is swallowed (the stage's
    environment truth is authoritative) and recorded on `.errors`, never raised.
    """

    def __init__(self, episode_dir, run_id, episode_id, source="simulator",
                 filename="events.jsonl"):
        self.episode_dir = episode_dir
        self.run_id = run_id
        self.episode_id = episode_id
        self.source = source
        self.path = os.path.join(episode_dir, filename)
        self.errors: list[str] = []

    def emit(self, event_type, **kw) -> bool:
        kw.setdefault("source", self.source)
        ev = make_event(self.run_id, self.episode_id, event_type, **kw)
        try:
            os.makedirs(self.episode_dir, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
                fh.flush()
            return True
        except Exception as e:  # noqa: BLE001
            self.errors.append(f"{event_type}: {e!r}")
            return False
