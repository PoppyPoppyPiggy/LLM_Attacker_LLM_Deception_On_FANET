"""One episode, one file, one timeline: `events.jsonl`.

WHY ONE STREAM
The question the study has to answer — did a mission drone actually change — is a claim about
ordering: an action was chosen, it was dispatched to a node, the FC read one value before and
a different value after. Scattering those across separate logs makes the link a matter of
reconstruction, and reconstruction is where "the attacker said it worked" quietly becomes
"it worked". Here every step is one line, in time order, and `evidence_event_ids` is how a
later line points at the earlier lines it rests on.

FIXED VOCABULARY
`EVENT_TYPES` is closed. A new event type means a new thing being claimed, which belongs in
the design before it belongs in a log.

SMOKE IS NOT DATA
`run_type` is written on every line. Smoke runs exist to prove the plumbing, and their numbers
must never drift into a results table — `experiment_events()` is the only reader that filters,
and it filters by this field.

This is the episode event stream, not the evaluator's grading of it: verdicts arrive here as
events (`actual_compromise`), computed elsewhere from backplane snapshots.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import uuid

from honeydrone.paths import LOGS

# New evidence goes under logs/ only. `results/` and `data/results/` hold earlier runs and
# are left untouched — two writers on two trees is how a timeline stops being one timeline.
EVENTS_DIR = pathlib.Path(str(LOGS)) / "evaluator"
EVENTS_PATH = EVENTS_DIR / "events.jsonl"

# `mechanism_probe` drives a fixed request sequence to check the machinery. It is neither an
# experiment nor an autonomous run, and `experiment_events()` already excludes anything that is
# not "experiment" — so probe lines can never reach a results table by omission.
RUN_TYPES = ("smoke", "experiment", "mechanism_probe")
ACTORS = ("attacker", "defender", "interceptor", "evaluator")

# Closed vocabulary. Adding to it is a design change, not a logging change.
EVENT_TYPES = (
    "episode_start",
    "llm_request",
    "llm_response",
    "action_selected",
    "action_executed",
    "observation",
    "shadow_write",
    "fake_accept",
    "fc_state_before",
    "fc_state_after",
    "perceived_compromise",
    "actual_compromise",
    "episode_end",
)

FIELDS = ("event_id", "episode_id", "run_type", "condition", "timestamp_utc", "elapsed_ms",
          "actor", "event_type", "target", "action", "evidence_event_ids", "payload")


class EventLedger:
    """Append-only writer for one episode. Returns the event_id so callers can cite it."""

    def __init__(self, episode_id: str, run_type: str, condition: str,
                 t0: float, path: pathlib.Path | None = None):
        if run_type not in RUN_TYPES:
            raise ValueError(f"run_type must be one of {RUN_TYPES}, got {run_type!r}")
        self.episode_id, self.run_type, self.condition = episode_id, run_type, condition
        self.t0 = t0
        self.path = path or EVENTS_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.count = 0

    def append(self, actor: str, event_type: str, *, target: str = "", action: str = "",
               evidence_event_ids: list[str] | None = None, payload: dict | None = None,
               now: float | None = None) -> str:
        import time
        if actor not in ACTORS:
            raise ValueError(f"unknown actor {actor!r}; expected one of {ACTORS}")
        if event_type not in EVENT_TYPES:
            raise ValueError(f"unknown event_type {event_type!r}. The vocabulary is closed: "
                             f"{EVENT_TYPES}")
        t = now if now is not None else time.time()
        ev = {
            "event_id": f"ev-{uuid.uuid4().hex[:12]}",
            "episode_id": self.episode_id,
            "run_type": self.run_type,
            "condition": self.condition,
            "timestamp_utc": datetime.datetime.fromtimestamp(
                t, datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "elapsed_ms": round((t - self.t0) * 1000, 1),
            "actor": actor,
            "event_type": event_type,
            "target": target,
            "action": action,
            "evidence_event_ids": list(evidence_event_ids or []),
            "payload": payload or {},
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
        self.count += 1
        return ev["event_id"]


def read_events(path: pathlib.Path | None = None) -> list[dict]:
    p = path or EVENTS_PATH
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def experiment_events(path: pathlib.Path | None = None) -> list[dict]:
    """Paper data only. Smoke lines are excluded here and nowhere else, so there is exactly
    one place to check that a plumbing run never became a result."""
    return [e for e in read_events(path) if e.get("run_type") == "experiment"]


def episode_ids(run_type: str | None = None, path: pathlib.Path | None = None) -> list[str]:
    seen: list[str] = []
    for e in read_events(path):
        if run_type and e.get("run_type") != run_type:
            continue
        if e["episode_id"] not in seen:
            seen.append(e["episode_id"])
    return seen
