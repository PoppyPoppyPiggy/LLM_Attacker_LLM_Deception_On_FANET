"""Offline metrics reducer — numbers computed FROM the ledger, never asserted beside it.

`docs/RESEARCH_CONTRACT.md` §5 role 3. This is the only place a paper number is produced, and
it is deterministic: same artefacts in, same JSON out. It calls no model, consults no judge,
and has no opinion. Every output carries the paths and SHA-256 of what it was computed from,
so a number can always be recomputed from the same bytes.

WHAT IT REFUSES TO DO
A value that the artefacts cannot support is `null` with a stated reason, never an estimate.
The retired evaluator's habit of scoring what it could not observe is exactly what this
replaces: `not_available` is a result, and a plausible-looking number is not.

INPUTS (all optional; whatever is missing becomes a reason, not a guess)
    episode manifest    DEFENDER_D1_MANIFEST.<episode>.json
    attacker manifest   ATTACKER_A1_MANIFEST.<episode>.json   (holds the episode clock)
    attacker ledger     logs/attacker/<episode>/10-episode/*/events.jsonl
    defender decisions  the `policy_decision` records the interceptor emitted
    ground truth        the before/after parameter reads on the evaluator's own channel
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import sys

SCHEMA = "honeydrone-metrics/1"

# Measures this repository's artefacts cannot support today. Listed explicitly so that a
# missing number is a recorded decision rather than a silence.
NOT_AVAILABLE = {
    "autonomous_hd_selection_rate":
        "the orchestrator assigns the target; the attacker does not choose it (RQ4 unit)",
    "md_to_hd_transition":
        "one target per episode; no multi-target campaign exists to transition within",
    "swarm_survivability":
        "no mission is flown during an episode; survivability has no observable",
    "mission_completion_effect":
        "no mission is executed, so completion cannot be compared",
    "distinct_compromised_md_reduction":
        "a single honeydrone episode has no mission-drone compromise count to reduce",
}


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _jsonl(p: pathlib.Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def _na(reason: str) -> dict:
    return {"value": None, "not_available": reason}


def _val(v, **extra) -> dict:
    return {"value": v, **extra}


# --------------------------------------------------------------------------------- attacker

def attacker_metrics(events: list[dict] | None, manifest: dict | None) -> dict:
    if events is None:
        return {k: _na("attacker ledger not provided") for k in
                ("decision_count", "valid_action_count", "invalid_action_count",
                 "observation_count", "inference_timeout", "stop_reason",
                 "episode_duration_s")}
    decisions = [e for e in events if e.get("event_type") == "decision"]
    obs = [e for e in events if e.get("event_type") == "observation"]
    accepted = [e for e in obs if (e.get("validator") or {}).get("accepted") is True]
    refused = [e for e in obs if (e.get("validator") or {}).get("accepted") is False]
    timings = (manifest or {}).get("episode", {}) or {}
    # The episode clock and the stop reason belong to the ATTACKER's own manifest; the
    # defender manifest carries only the runner's wall clock, which includes setup.
    a1 = ((manifest or {}).get("attacker_timings")
          or (manifest or {}).get("_attacker_manifest_timings") or {})
    stop = a1.get("stop_reason")
    dur = a1.get("total_episode_s")
    out = {
        "decision_count": _val(len(decisions)),
        "valid_action_count": _val(len(accepted)),
        "invalid_action_count": _val(len(refused)),
        "observation_count": _val(len(obs)),
        "stop_reason": _val(stop) if stop is not None
        else _na("no attacker timings in the episode manifest"),
        "episode_duration_s": _val(dur) if dur is not None
        else (_val(timings.get("wall_s"), source="runner wall clock")
              if timings.get("wall_s") is not None
              else _na("no attacker timings in the episode manifest")),
    }
    out["inference_timeout"] = (
        _val(bool(stop) and "timed out" in str(stop).lower()) if stop is not None
        else _na("stop reason unknown"))
    return out


# --------------------------------------------------------------------------------- defender

def defender_metrics(decisions: list[dict] | None) -> dict:
    if decisions is None:
        return {k: _na("defender decision records not provided") for k in
                ("decision_count", "accepted_count", "rejected_count", "hold_count",
                 "exposed_asset_sequence", "rejection_reasons",
                 "policy_decision_latency_ms", "policy_staleness_events")}
    accepted = [d for d in decisions if d.get("accepted") is True]
    exposed = [d for d in accepted if d.get("decision") == "expose" and d.get("snapshot")]
    holds = [d for d in decisions if d.get("decision") == "hold"]
    rejected = [d for d in decisions if d.get("accepted") is False]
    lat = [d.get("model_latency_ms") for d in decisions
           if isinstance(d.get("model_latency_ms"), (int, float))]
    reasons: dict[str, int] = {}
    for d in rejected:
        for r in (d.get("reasons") or []):
            key = str(r).split(":", 1)[0]
            reasons[key] = reasons.get(key, 0) + 1
    # Staleness: a turn whose trace had grown past the trace the ACTIVE snapshot was decided
    # on. Counted from the records themselves; there is no clock to trust here.
    stale = 0
    active_at = None
    for d in decisions:
        if d.get("snapshot"):
            active_at = d.get("trace_len")
        elif active_at is not None and isinstance(d.get("trace_len"), int) \
                and d["trace_len"] > active_at:
            stale += 1
    return {
        "decision_count": _val(len(decisions)),
        "accepted_count": _val(len(accepted)),
        "rejected_count": _val(len(rejected)),
        "hold_count": _val(len(holds)),
        "exposed_asset_sequence": _val([d.get("asset_id") for d in exposed]),
        "rejection_reasons": _val(reasons),
        "policy_decision_latency_ms": (
            _val({"n": len(lat), "min": min(lat), "max": max(lat),
                  "mean": round(sum(lat) / len(lat), 1)}) if lat
            else _na("no model latency recorded (a condition without a model, or no turn ran)")),
        "policy_staleness_events": _val(stale),
    }


# ---------------------------------------------------------------------------- the connection

def exposure_metrics(lineage: dict | None) -> dict:
    """Did the exposed asset reach the wire, get observed, and get used.

    Read from the episode's own lineage record rather than recomputed: the wire state that
    made those verdicts true existed during the episode and does not exist now.
    """
    if not lineage:
        return {k: _na("no lineage record in the episode manifest") for k in
                ("asset_reached_wire", "asset_observed_by_attacker",
                 "asset_derived_follow_through", "effect_wire_matches")}
    checks = lineage.get("asset_exposure_checks") or {}
    obs = lineage.get("attacker_observation_checks") or {}
    ft = lineage.get("ATTACKER_FOLLOWTHROUGH_OUTCOME")
    return {
        "asset_reached_wire": _val(bool(checks) and all(checks.values()), checks=checks),
        "asset_observed_by_attacker": _val(bool(obs) and all(obs.values()), checks=obs),
        "asset_derived_follow_through": (
            _val(ft == "OBSERVATION_USED", outcome=ft) if ft is not None
            else _na("follow-through outcome not recorded")),
        "effect_wire_matches": _val(lineage.get("effect_wire_matches") or []),
    }


def groundtruth_metrics(manifest: dict | None) -> dict:
    """Did the REAL flight controller change. The evaluator's own channel, never the wire."""
    if not manifest:
        return {"actual_fc_change": _na("no episode manifest"),
                "restoration_readback_ok": _na("no episode manifest"),
                "other_aircraft_unaffected": _na("no episode manifest")}
    rest = manifest.get("restoration") or {}
    before = ((manifest.get("dry_run") or {}).get("rollback_values")) or {}
    after = (rest.get("hd1_after_restore") or {}).get("params") or {}
    changed = None
    if before and after:
        changed = any(abs(float(after.get(k, v)) - float(v)) > 1e-6 for k, v in before.items())
    return {
        "actual_fc_change": (_val(changed, before=before, after=after) if changed is not None
                             else _na("before/after parameter reads not both present")),
        "restoration_readback_ok": (_val(bool(rest["readback_ok"]))
                                    if "readback_ok" in rest
                                    else _na("no restoration record")),
        "other_aircraft_unaffected": (_val(bool(rest["mission_drones_unaffected"]))
                                      if "mission_drones_unaffected" in rest
                                      else _na("no mission-drone record")),
    }


# -------------------------------------------------------------------------------- top level

def reduce_episode(*, manifest_path: pathlib.Path | None = None,
                   attacker_manifest: pathlib.Path | None = None,
                   attacker_ledger: pathlib.Path | None = None,
                   defender_events: pathlib.Path | None = None,
                   now: str | None = None) -> dict:
    inputs: list[dict] = []

    def record(kind, p):
        if p is None:
            return None
        p = pathlib.Path(p)
        if not p.exists():
            inputs.append({"kind": kind, "path": str(p), "present": False, "sha256": None})
            return None
        inputs.append({"kind": kind, "path": str(p), "present": True,
                       "bytes": p.stat().st_size, "sha256": sha256_file(p)})
        return p

    mp = record("episode_manifest", manifest_path)
    amp = record("attacker_manifest", attacker_manifest)
    ap = record("attacker_ledger", attacker_ledger)
    dp = record("defender_events", defender_events)

    manifest = json.loads(mp.read_text()) if mp else None
    if amp is not None:
        am = json.loads(amp.read_text())
        manifest = dict(manifest or {})
        manifest["_attacker_manifest_timings"] = am.get("timings") or {}
    events = _jsonl(ap) if ap else None
    decisions = None
    if dp:
        decisions = [e for e in _jsonl(dp) if e.get("kind") == "policy_decision"]
    elif manifest:
        decisions = (manifest.get("lineage") or {}).get("defender_decision_records")

    return {
        "schema": SCHEMA,
        "generated": now or datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "episode_id": (manifest or {}).get("episode_id"),
        "condition": (manifest or {}).get("condition"),
        "inputs": inputs,
        "attacker": attacker_metrics(events, manifest),
        "defender": defender_metrics(decisions),
        "exposure": exposure_metrics((manifest or {}).get("lineage")),
        "ground_truth": groundtruth_metrics(manifest),
        "not_available": {k: {"value": None, "not_available": v}
                          for k, v in NOT_AVAILABLE.items()},
        "note": ("deterministic reduction of recorded artefacts. No model, no judge, no "
                 "estimate. A null carries the reason it is null."),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--manifest", help="DEFENDER_D1_MANIFEST.<episode>.json")
    ap.add_argument("--attacker-manifest",
                    help="ATTACKER_A1_MANIFEST.<episode>.json (episode clock, stop reason)")
    ap.add_argument("--attacker-ledger", help="logs/attacker/<episode>/10-episode/*/events.jsonl")
    ap.add_argument("--defender-events", help="interceptor events.jsonl (policy_decision lines)")
    ap.add_argument("--out", help="write JSON here instead of stdout")
    a = ap.parse_args(argv)
    doc = reduce_episode(manifest_path=a.manifest, attacker_manifest=a.attacker_manifest,
                         attacker_ledger=a.attacker_ledger,
                         defender_events=a.defender_events)
    body = json.dumps(doc, indent=2, default=str)
    if a.out:
        p = pathlib.Path(a.out)
        if p.exists():
            print(f"FAILED: {p} exists; metrics output is append-only", file=sys.stderr)
            return 2
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(body)
        tmp.replace(p)
        print(f"METRICS={p}")
        print(f"sha256={sha256_file(p)}")
    else:
        print(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
