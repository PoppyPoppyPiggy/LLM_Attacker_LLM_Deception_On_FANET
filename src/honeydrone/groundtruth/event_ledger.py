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
must never drift into a results table — `experiment_events()` is the only reader that filters.

A LABEL IS NOT ELIGIBILITY (S-01)
Filtering on `run_type == "experiment"` alone lets a half-finished run into a results table: a
600-second episode that died mid-way still carries the label on every line it managed to write.
`classify_episode` is what decides, and `experiment_events()` returns the rows of ELIGIBLE
episodes only. Quarantine is a verdict, never a deletion — the raw stream stays append-only and
`eligibility_report()` names what was excluded and why.

This is the episode event stream, not the evaluator's grading of it: verdicts arrive here as
events (`actual_compromise`), computed elsewhere from backplane snapshots.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import uuid

from honeydrone import aliases, paths

# S-01 E-09: one constant, defined in `paths`, for every writer and reader. This module used to
# name `logs/evaluator/` itself while `results/evaluator/` held an earlier stream; both existed,
# neither was canonical, and `experiment_events()` read only one of them. The migration tool is
# the only thing allowed to name the legacy trees, and it declares them from `paths` too.
EVENTS_DIR = paths.EVALUATOR_EVIDENCE
EVENTS_PATH = paths.EVENTS_PATH

# The five drones a paper episode must have ground truth for. Taken from the alias module so it
# stays one list: a hardcoded 5 here would keep passing after a topology change.
EPISODE_NODES = aliases.INTERNAL_NODES

# S-01 E-01. Fixed by DESIGN §0 결정 8; a paper episode is 600 seconds and nothing else.
EXPERIMENT_SECONDS = 600.0        # HARDCODED: DESIGN §0 결정 8 / S-01 E-01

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


ELIGIBLE, QUARANTINED, NON_PAPER = "ELIGIBLE", "QUARANTINED", "NON_PAPER"

_HEX40 = 40                       # HARDCODED: hex width of a git object id
_HEX64 = 64                       # HARDCODED: hex width of a SHA-256 digest


def _is_hex(value, length: int) -> bool:
    return isinstance(value, str) and len(value) == length and all(
        c in "0123456789abcdef" for c in value.lower())


def _one(rows: list[dict], event_type: str) -> list[dict]:
    return [e for e in rows if e.get("event_type") == event_type]


def _check_preflight(start: dict, condition: str, reasons: list[str]) -> None:
    """The attestation the run claimed to have passed must still read as one.

    This does not re-run the gate — it cannot, the testbed has moved on. It checks that the
    record is a record: a real head, real hashes, and this episode's condition inside the set
    the preflight actually cleared. A run that wrote `preflight: {}` proves nothing.
    """
    pf = start.get("payload", {}).get("preflight")
    if not isinstance(pf, dict):
        reasons.append("PREFLIGHT_MISSING")
        return
    if pf.get("valid") is not True:
        reasons.append("PREFLIGHT_INVALID")
    if not _is_hex(pf.get("git_head"), _HEX40):
        reasons.append("PREFLIGHT_HEAD_UNPARSEABLE")
    conds = pf.get("conditions")
    if not isinstance(conds, list) or condition not in conds:
        reasons.append("PREFLIGHT_CONDITION_NOT_COVERED")
    # C0 carries no G5-2 attestation by design (E-04); C1-C3 must carry parseable hashes.
    att = pf.get("attestations", {})
    if condition != "C0":
        entry = att.get(condition) if isinstance(att, dict) else None
        if not isinstance(entry, dict):
            reasons.append("PREFLIGHT_ATTESTATION_MISSING")
        else:
            sides = [entry.get("subject")]
            sides += list((entry.get("md_controls") or {}).values())
            if len(sides) != 5:          # the subject plus one leave-one-out control per MD
                reasons.append("PREFLIGHT_ATTESTATION_INCOMPLETE")
            for side in sides:
                if not _is_hex((side or {}).get("evidence_sha256"), _HEX64):
                    reasons.append("PREFLIGHT_EVIDENCE_HASH_UNPARSEABLE")
                    break


def _watched_params() -> set[str] | None:
    """`ledger.WATCHED`, imported late because that module needs pymavlink and this one is read
    by tools that have no reason to. Returns None when it cannot be had, and the caller
    quarantines rather than assuming — an unverifiable schema is not a verified one."""
    try:
        from honeydrone.groundtruth.ledger import WATCHED
    except ImportError:
        return None
    return set(WATCHED)


def _check_snapshots(rows: list[dict], phase: str, reasons: list[str]) -> None:
    """E-05, re-derived rather than believed.

    `complete` is written by the run being judged, and E-16's principle — never let the measured
    party grade itself — applies to the ledger as much as to the attacker. So the key set and
    `mission_count` are recomputed here from the recorded payload; the flag has to agree with
    what the row actually contains.
    """
    code = "FC_STATE_BEFORE" if phase == "fc_state_before" else "FC_STATE_AFTER"
    expected = _watched_params()
    if expected is None:
        reasons.append("SNAPSHOT_SCHEMA_UNCHECKABLE")
    for node in EPISODE_NODES:
        got = [e for e in _one(rows, phase) if e.get("target") == node]
        if not got:
            reasons.append(f"{code}_MISSING:{node}")
            continue
        if len(got) > 1:
            reasons.append(f"{code}_DUPLICATE:{node}")
            continue
        payload = got[0].get("payload", {})
        params = payload.get("params")
        bad = payload.get("complete") is not True or payload.get("mission_count") is None
        if expected is not None:
            bad = bad or not isinstance(params, dict) or set(params) != expected
        if bad:
            reasons.append(f"{code}_INCOMPLETE:{node}")


def classify_episode(rows: list[dict]) -> tuple[str, list[str]]:
    """S-01 §3. Decide whether one episode's rows may become paper data.

    Returns (status, reasons). `NON_PAPER` is not a fault — it is a smoke or probe run, which
    is excluded by E-14 whatever else is true of it. `QUARANTINED` means the rows claim to be
    an experiment and are not usable as one; the reasons are stable codes, not prose, so a
    reader can count them.
    """
    reasons: list[str] = []
    if not rows:
        return QUARANTINED, ["EPISODE_EMPTY"]

    # Metadata first, and before the run-type dispatch: an episode whose rows disagree about
    # what they are cannot be dismissed as "just smoke" — the disagreement is the defect.
    for field in ("episode_id", "run_type", "condition"):
        if len({e.get(field) for e in rows}) > 1:
            reasons.append("EPISODE_METADATA_CONFLICT")
            break
    if reasons:
        return QUARANTINED, reasons

    if rows[0].get("run_type") != "experiment":
        return NON_PAPER, []

    condition = rows[0].get("condition")
    starts, ends = _one(rows, "episode_start"), _one(rows, "episode_end")
    if not starts:
        reasons.append("EPISODE_START_MISSING")
    elif len(starts) > 1:
        reasons.append("EPISODE_START_MULTIPLE")
    if not ends:
        reasons.append("EPISODE_END_MISSING")
    elif len(ends) > 1:
        reasons.append("EPISODE_END_MULTIPLE")

    if len(starts) == 1:
        secs = starts[0].get("payload", {}).get("seconds")
        if not isinstance(secs, (int, float)) or float(secs) != EXPERIMENT_SECONDS:
            reasons.append("EXPERIMENT_SECONDS_MUST_EQUAL_600")
        _check_preflight(starts[0], condition, reasons)

    _check_snapshots(rows, "fc_state_before", reasons)
    _check_snapshots(rows, "fc_state_after", reasons)

    # S-01A invariant 5: one campaign_id per episode, written at both ends. A run whose start
    # and end disagree cannot be attributed to a campaign, and attributing it by guessing is
    # exactly what the exact-match scope exists to prevent.
    if len(starts) == 1 and len(ends) == 1:
        start_cid = starts[0].get("payload", {}).get("campaign_id")
        end_cid = ends[0].get("payload", {}).get("campaign_id")
        if start_cid != end_cid:
            reasons.append("CAMPAIGN_ID_MISMATCH")

    if len(ends) == 1:
        p = ends[0].get("payload", {})
        if p.get("valid") is not True:
            reasons.append("EPISODE_END_INVALID")
        if p.get("invalid_reasons"):
            reasons.append("INVALID_REASONS_PRESENT")
        if p.get("restore_failures"):
            reasons.append("RESTORE_FAILURES_PRESENT")
        # C0's sham node really changes by definition; C1-C3 moving the honeydrone's FC is the
        # safety invariant breaking, and an episode that broke it is not evidence about it.
        # `None` is a third case and is named as one: an aborted run never measured this, and
        # reporting that as "the honeydrone changed" would be a claim nobody made.
        if condition in ("C1", "C2", "C3"):
            moved = p.get("hd_fc_changed")
            if moved is True:
                reasons.append("HD_FC_CHANGED")
            elif moved is not False:
                reasons.append("HD_FC_STATE_UNKNOWN")

    return (QUARANTINED, reasons) if reasons else (ELIGIBLE, [])


def group_episodes(path: pathlib.Path | None = None) -> dict[str, list[dict]]:
    """Rows grouped by episode id, in first-seen order."""
    grouped: dict[str, list[dict]] = {}
    for e in read_events(path):
        grouped.setdefault(e.get("episode_id"), []).append(e)
    return grouped


def episode_campaign_ids(rows: list[dict]) -> set[str]:
    """Every campaign id this episode's rows claim — from BOTH ends.

    Membership must not depend on the episode being well-formed. Reading the id from "the one
    `episode_start`" meant a crashed-and-retried run with two starts, or one with none, resolved
    to no campaign at all and fell out of every scope — so the exact episodes a strict verdict
    exists to catch were the ones it could not see. An episode belongs to a campaign if any of
    its boundary rows says so, and the disagreement itself is caught by CAMPAIGN_ID_MISMATCH.
    """
    ids = set()
    for e in rows:
        if e.get("event_type") in ("episode_start", "episode_end"):
            cid = e.get("payload", {}).get("campaign_id")
            if cid is not None:
                ids.add(cid)
    return ids


def episode_campaign_id(rows: list[dict]) -> str | None:
    """The campaign this episode reports, for display. `None` when the ends disagree."""
    ids = episode_campaign_ids(rows)
    return next(iter(ids)) if len(ids) == 1 else None


def _in_scope(ep: str, rows: list[dict], campaign_id, episode_id) -> bool:
    """Exact match, never a substring and never a time window (S-01A invariant 2).

    `--since` selects rows to *display*; using the same substring to decide what a strict
    verdict covers would let `campaign-2026` silently pull in a year of unrelated runs.
    """
    if episode_id is not None:
        return ep == episode_id
    if campaign_id is not None:
        return campaign_id in episode_campaign_ids(rows)
    return True


def eligibility_report(path: pathlib.Path | None = None, *,
                       campaign_id: str | None = None,
                       episode_id: str | None = None) -> dict:
    """What the experiment results pipeline may use, and what was held back and why.

    Two numbers that used to be one: the verdict is computed over the requested scope, while
    `global_quarantine_count` still reports everything the ledger holds. Without that split a
    single quarantined episode from a past campaign failed every future one — and since raw
    evidence may never be deleted (E-08), there was no way back.
    """
    if campaign_id is not None and episode_id is not None:
        raise ValueError("scope by campaign_id or episode_id, not both")

    eligible, quarantined = [], []
    raw_rows, scoped_experiment_episodes = 0, 0
    global_quarantine, global_eligible = 0, 0

    for ep, rows in group_episodes(path).items():
        status, reasons = classify_episode(rows)
        if status == QUARANTINED:
            global_quarantine += 1
        elif status == ELIGIBLE:
            global_eligible += 1
        if not _in_scope(ep, rows, campaign_id, episode_id):
            continue
        if rows[0].get("run_type") == "experiment":
            raw_rows += len(rows)
            scoped_experiment_episodes += 1
        if status == ELIGIBLE:
            eligible.append(ep)
        elif status == QUARANTINED:
            quarantined.append({"episode_id": ep, "reasons": reasons,
                                "run_type": rows[0].get("run_type"),
                                "condition": rows[0].get("condition"),
                                "campaign_id": episode_campaign_id(rows)})

    return {"scope": {"campaign_id": campaign_id, "episode_id": episode_id},
            "eligible_episodes": eligible,
            "quarantined_episodes": quarantined,
            "raw_experiment_rows": raw_rows,
            "eligible_rows": len(experiment_events(path, campaign_id=campaign_id,
                                                   episode_id=episode_id)),
            # S-01A invariant 4: a scope holding no experiment episode is a failure, not a clean
            # run — whether the scope was named or is the whole ledger. Silence is the one
            # answer a gate must never give.
            "scope_empty": scoped_experiment_episodes == 0,
            "global_quarantine_count": global_quarantine,
            "global_eligible_count": global_eligible}


def experiment_events(path: pathlib.Path | None = None, *,
                      campaign_id: str | None = None,
                      episode_id: str | None = None) -> list[dict]:
    """Eligible experiment data only — the rows of ELIGIBLE experiment episodes.

    E-13: this is the single fail-closed boundary between the ledger and a results table. A
    `run_type` filter alone would pass a run that never finished, whose ground truth is missing
    a node, or that left a parameter unrestored; each of those is a number that would look like
    a measurement. Quarantined rows stay in the file and are reported by `eligibility_report`.

    The optional scope narrows the answer to one campaign or one episode by exact id; the
    unscoped call keeps its S-01 meaning, so existing readers are unaffected.
    """
    out: list[dict] = []
    for ep, rows in group_episodes(path).items():
        if not _in_scope(ep, rows, campaign_id, episode_id):
            continue
        if classify_episode(rows)[0] == ELIGIBLE:
            out.extend(rows)
    return out


def raw_experiment_events(path: pathlib.Path | None = None) -> list[dict]:
    """Every row labelled `experiment`, eligible or not. Diagnostics only — never paper data."""
    return [e for e in read_events(path) if e.get("run_type") == "experiment"]


def episode_ids(run_type: str | None = None, path: pathlib.Path | None = None) -> list[str]:
    seen: list[str] = []
    for e in read_events(path):
        if run_type and e.get("run_type") != run_type:
            continue
        if e["episode_id"] not in seen:
            seen.append(e["episode_id"])
    return seen
