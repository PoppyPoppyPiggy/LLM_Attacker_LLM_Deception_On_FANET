#!/usr/bin/env python3
"""Is the ground-station hub back to its management contract? Bounded, observed, injectable.

THE DEFECT THIS REPLACES WAS NOT A RACE
`a1_closure.py` read `hub["vehicles"]` from `gcs_trusted_hub.py stats`. That key does not
exist: the stats document reports `links`, each tagged `kind` of "vehicle" or "client". So the
check evaluated `0 == 5` on EVERY run — measured again with the hub settled for 23 minutes and
five vehicles attached, it still returned False. Waiting longer could never have fixed it.

The settle window is real too, and both are handled here: the shape is read correctly, and the
answer is polled until the contract holds or a deadline passes. A fixed `sleep` tuned to an
observed 9 seconds would encode one machine's timing as a constant and would still be wrong on
the next one, so the wait is bounded by a deadline and ended by the CONDITION.

ALL SEVEN CONDITIONS ARE JUDGED ON ONE SNAPSHOT. Checking vehicle count from one poll and peer
addresses from another can report a state that never existed; `evaluate` therefore takes a
single snapshot plus the router endpoints read beside it.

NOTHING HERE CHANGES ANYTHING. It does not restart the hub or a router, does not create a peer,
and does not retry an action — it observes until the environment is ready, or reports that it
was not. The whole convergence is kept, not just the last poll.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import subprocess
import time
from typing import Callable, Iterable, Sequence

DEFAULT_TIMEOUT_S = 60.0        # far above the ~9 s re-dial observed, still bounded
DEFAULT_INTERVAL_S = 1.0
EXPECTED_SYSIDS = (1, 2, 3, 4, 5)

# ============================================================================================
# D1-R2 — STALE STATS MAY NOT PASS.
#
# `gcs_trusted_hub.py stats` is `cat /tmp/gcs_trusted_hub.stats.json` inside swarm-gcs. That
# path is in the container's WRITABLE LAYER, which survives stop/start. On 2026-08-15, minutes
# after the host reboot and with NO hub process running, `stats` returned a complete document
# — five vehicle links, sysids 1-5, rejected 0 — written 13 hours earlier at 14:29 the previous
# day. Every condition in `evaluate` held. Readiness would have passed on a hub that did not
# exist.
#
# WHY THE FIX IS HERE AND NOT IN THE HUB. `scripts/gcs_trusted_hub.py` is one of the 22 files
# the FANET baseline manifest pins by hash; editing it would invalidate the baseline this run
# has to verify against. The freshness gate therefore sits in front of readiness, which is
# where the decision is actually made, and the hub keeps its recorded hash.
#
# A DOCUMENT IS FRESH ONLY IF IT WAS WRITTEN BY THE HUB THAT IS RUNNING NOW: exactly one live
# hub process, and a `ts` at or after that process's start, and no older than the write
# interval allows. The hub rewrites every 2 s, so anything beyond the bound below is not a slow
# poll, it is a dead writer.
# ============================================================================================
HUB_CONTAINER = "swarm-gcs"
HUB_SCRIPT = "/tmp/gcs_trusted_hub.py"
HUB_STATS_PATH = "/tmp/gcs_trusted_hub.stats.json"
DEFAULT_MAX_STATS_AGE_S = 30.0          # hub `stats_loop` dumps every 2.0 s

R_PROBE = "HUB_PROBE_ERROR"
R_NOT_OBSERVED = "HUB_LIVENESS_NOT_OBSERVED"
R_NO_PROCESS = "HUB_PROCESS_NOT_RUNNING"
R_MULTIPLE = "MULTIPLE_HUB_PROCESSES"
R_STATS_MISSING = "HUB_STATS_FILE_ABSENT"
R_STATS_UNREADABLE = "HUB_STATS_UNPARSEABLE"
R_TS_MALFORMED = "HUB_STATS_TIMESTAMP_MALFORMED"
R_TS_PREDATES = "HUB_STATS_PREDATE_RUNNING_HUB"
R_TS_TOO_OLD = "HUB_STATS_OLDER_THAN_MAX_AGE"

# argv-form /proc walk. `pgrep -f <path>` inside `sh -c` matches the wrapper shell's OWN
# command line — the defect gcs_trusted_hub.py documents for exactly this pattern — so the
# shell excludes its own pid instead of relying on the pattern not matching itself.
PROBE_SH = r'''self=$$
for p in /proc/[0-9]*; do
  pid=${p#/proc/}
  [ "$pid" = "$self" ] && continue
  cl=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)
  case "$cl" in
    *trusted_hub*)
      st=$(sed -n 's/.*) \(.\) .*/\1/p' "$p/stat" 2>/dev/null)
      cm=$(cat "$p/comm" 2>/dev/null)
      printf 'HUB\t%s\t%s\t%s\t%s\t%s\n' "$pid" "$st" "$cm" "$(stat -c %Y "$p" 2>/dev/null)" "$cl" ;;
  esac
done
printf 'NOW\t%s\n' "$(date +%s)"
printf 'SMTIME\t%s\n' "$(stat -c %Y ''' + HUB_STATS_PATH + r''' 2>/dev/null)"
printf 'SBODY\n'
cat ''' + HUB_STATS_PATH + r''' 2>/dev/null
'''


def probe_liveness(container: str = HUB_CONTAINER,
                   runner: Callable[[list[str]], subprocess.CompletedProcess] | None = None,
                   repo: pathlib.Path | None = None) -> dict:
    """One observation of the hub PROCESS and the stats file, taken together.

    Read in a single exec so the process list and the document cannot come from two different
    moments — the same reason `evaluate` judges all seven conditions on one snapshot.
    """
    root = repo or pathlib.Path(__file__).resolve().parents[1]
    cmd = ["bash", str(root / "scripts/dockerw.sh"), "exec", container, "sh", "-c", PROBE_SH]
    out: dict = {"container": container, "probe": {"command": cmd, "error": None},
                 "processes": [], "now": None, "stats_mtime": None, "stats_body": None}
    try:
        run = runner or (lambda c: subprocess.run(c, capture_output=True, text=True, timeout=60))
        r = run(cmd)
    except Exception as e:                                   # noqa: BLE001 - recorded, not raised
        out["probe"]["error"] = f"{type(e).__name__}: {e}"
        return out
    if r.returncode != 0:
        out["probe"]["error"] = (r.stderr or "").strip()[:300] or f"exit {r.returncode}"
        return out
    body_lines, in_body = [], False
    for line in r.stdout.splitlines():
        if in_body:
            body_lines.append(line)
            continue
        parts = line.split("\t")
        if parts[0] == "HUB" and len(parts) >= 6:
            out["processes"].append({
                "pid": int(parts[1]) if parts[1].isdigit() else None,
                "state": parts[2] or None, "comm": parts[3] or None,
                "started_at": float(parts[4]) if parts[4].strip().isdigit() else None,
                "cmdline": parts[5].strip()})
        elif parts[0] == "NOW" and len(parts) >= 2 and parts[1].strip().isdigit():
            out["now"] = float(parts[1].strip())
        elif parts[0] == "SMTIME" and len(parts) >= 2 and parts[1].strip().isdigit():
            out["stats_mtime"] = float(parts[1].strip())
        elif parts[0] == "SBODY":
            in_body = True
    out["stats_body"] = "\n".join(body_lines).strip() or None
    return out


def live_hubs(liveness: dict) -> list[dict]:
    """Running hub processes only. Zombies keep their pid and cannot be the writer."""
    return [p for p in (liveness.get("processes") or [])
            if (p.get("state") or "").upper() != "Z"
            and HUB_SCRIPT in (p.get("cmdline") or "")]


def freshness(liveness: dict | None, *, max_age_s: float = DEFAULT_MAX_STATS_AGE_S) -> dict:
    """Was this document written by the hub that is running NOW? Fail closed on every doubt."""
    out = {"fresh": False, "reasons": [], "pid": None, "hub_started_at": None,
           "stats_ts": None, "age_s": None, "max_age_s": max_age_s, "stats": None,
           "live_count": 0}
    if liveness is None:
        out["reasons"].append(R_NOT_OBSERVED)
        return out
    if (liveness.get("probe") or {}).get("error"):
        out["reasons"].append(R_PROBE)
        out["probe_error"] = liveness["probe"]["error"]
        return out

    live = live_hubs(liveness)
    out["live_count"] = len(live)
    if not live:
        out["reasons"].append(R_NO_PROCESS)
    elif len(live) > 1:
        out["reasons"].append(R_MULTIPLE)
        out["live_pids"] = [p.get("pid") for p in live]
    else:
        out["pid"] = live[0].get("pid")
        out["hub_started_at"] = live[0].get("started_at")

    body = liveness.get("stats_body")
    if not body:
        out["reasons"].append(R_STATS_MISSING)
        return out
    try:
        doc = json.loads(body)
    except (json.JSONDecodeError, TypeError):
        out["reasons"].append(R_STATS_UNREADABLE)
        return out
    out["stats"] = doc

    ts = doc.get("ts")
    if not isinstance(ts, (int, float)) or isinstance(ts, bool):
        out["reasons"].append(R_TS_MALFORMED)
        return out
    out["stats_ts"] = float(ts)

    # A document that predates the running hub was written by a DIFFERENT process — the exact
    # shape of the 2026-08-15 false pass, where the file outlived its writer by 13 hours.
    if out["hub_started_at"] is not None and out["stats_ts"] < out["hub_started_at"]:
        out["reasons"].append(R_TS_PREDATES)

    now = liveness.get("now")
    if now is not None:
        out["age_s"] = round(float(now) - out["stats_ts"], 3)
        if out["age_s"] > max_age_s:
            out["reasons"].append(R_TS_TOO_OLD)

    out["fresh"] = not out["reasons"]
    return out


def vehicles(snapshot: dict) -> list[dict]:
    """The vehicle links in a hub stats document.

    `links` + `kind == "vehicle"` is the shape `gcs_trusted_hub.py` actually emits. A top-level
    `vehicles` list is accepted too, so a caller holding an already-filtered list is not
    silently read as empty — the failure this module exists to remove.
    """
    if isinstance(snapshot.get("vehicles"), list):
        return list(snapshot["vehicles"])
    return [l for l in (snapshot.get("links") or []) if l.get("kind") == "vehicle"]


def peer_ip(link: dict) -> str:
    return str(link.get("peer", "")).rsplit(":", 1)[0]


def evaluate(snapshot: dict, router_endpoints: dict[str, str], management_ips: Iterable[str],
             control_endpoint: str, fanet_prefix: str,
             expected_sysids: Sequence[int] = EXPECTED_SYSIDS,
             fresh: dict | None = None) -> dict:
    """The seven conditions of §2 plus D1-R2's two, all against ONE snapshot.

    Pure: no I/O, no clock. `fresh` is the result of `freshness()`; passing None means the
    liveness of the writer was NOT OBSERVED, which fails — a shape that is correct in a
    document nobody can attribute to a running hub is exactly the 2026-08-15 false pass.
    """
    mgmt = set(management_ips)
    v = vehicles(snapshot)
    ips = [peer_ip(l) for l in v]
    sysids = [l.get("sysid") for l in v]
    known = sorted(s for s in sysids if s is not None)

    checks = {
        "vehicle_count_is_five": len(v) == 5,
        "sysids_exactly_expected": known == sorted(expected_sysids),
        "peers_all_management": bool(ips) and all(ip in mgmt for ip in ips),
        # A wireless peer is a distinct failure from "not on the allowlist": it means the
        # scientific endpoint never rolled back, and it must be named as that.
        "no_wireless_peer": not any(ip.startswith(fanet_prefix) for ip in ips),
        "no_duplicate_connection": len(set(ips)) == len(ips) and len(set(known)) == len(known),
        "no_rejected_peer": (snapshot.get("rejected_total") or 0) == 0,
        "routers_on_control_endpoint":
            len(router_endpoints) == 5
            and all(e == control_endpoint for e in router_endpoints.values()),
        # D1-R2. Separate keys, because "the hub is not running" and "the numbers are wrong"
        # are different failures and were previously indistinguishable — the second could not
        # even be reached, since a dead hub still produced a perfect-looking document.
        "hub_process_live": bool(fresh and fresh.get("live_count") == 1),
        "hub_stats_fresh": bool(fresh and fresh.get("fresh")),
    }
    return {"ready": all(checks.values()), "checks": checks,
            "vehicle_count": len(v), "sysids": known, "peer_ips": sorted(ips),
            "rejected_total": snapshot.get("rejected_total"),
            "router_endpoints": dict(router_endpoints),
            "freshness": {k: fresh.get(k) for k in
                          ("fresh", "reasons", "pid", "hub_started_at", "stats_ts",
                           "age_s", "live_count")} if fresh else None}


def wait_ready(snapshot_provider: Callable[[], dict],
               router_provider: Callable[[], dict[str, str]],
               management_ips: Iterable[str], control_endpoint: str, fanet_prefix: str,
               *, timeout_s: float = DEFAULT_TIMEOUT_S,
               interval_s: float = DEFAULT_INTERVAL_S,
               clock: Callable[[], float] = time.monotonic,
               sleeper: Callable[[float], None] = time.sleep,
               expected_sysids: Sequence[int] = EXPECTED_SYSIDS,
               liveness_provider: Callable[[], dict] | None = None,
               max_stats_age_s: float = DEFAULT_MAX_STATS_AGE_S) -> dict:
    """Poll until the contract holds or the deadline passes. Every poll is kept.

    The clock is MONOTONIC and injected: a wall clock can step backwards over an NTP
    correction and turn a bounded wait into an unbounded one, and an injected clock is what
    lets the timeout path be tested without spending the timeout.
    """
    # D1-R2. Liveness is re-observed on EVERY poll, not once up front: a hub that dies mid-wait
    # would otherwise keep passing on the document it left behind. `liveness_provider=None`
    # means "use the real container probe"; there is no way to ask for the check to be skipped.
    lp = liveness_provider or (lambda: probe_liveness())
    start = clock()
    deadline = start + timeout_s
    polls: list[dict] = []
    result = None
    while True:
        live = lp()
        fresh = freshness(live, max_age_s=max_stats_age_s)
        snap = snapshot_provider()
        routers = router_provider()
        result = evaluate(snap, routers, management_ips, control_endpoint, fanet_prefix,
                          expected_sysids, fresh=fresh)
        elapsed = round(clock() - start, 3)
        polls.append({
            "poll": len(polls) + 1,
            "wall": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "elapsed_s": elapsed,
            "vehicle_count": result["vehicle_count"], "sysids": result["sysids"],
            "peer_ips": result["peer_ips"], "rejected_total": result["rejected_total"],
            "duplicate_free": result["checks"]["no_duplicate_connection"],
            "router_endpoints": result["router_endpoints"],
            "freshness": result["freshness"],
            "checks": result["checks"], "ready": result["ready"]})
        if result["ready"]:
            return {"ready": True, "elapsed_s": elapsed, "polls": polls,
                    "final": result, "timeout_s": timeout_s,
                    "unmet": []}
        if clock() >= deadline:
            return {"ready": False, "elapsed_s": round(clock() - start, 3), "polls": polls,
                    "final": result, "timeout_s": timeout_s,
                    "unmet": sorted(k for k, ok in result["checks"].items() if not ok)}
        sleeper(interval_s)
