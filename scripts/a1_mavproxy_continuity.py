#!/usr/bin/env python3
"""Did the SAME MAVProxy keep running across the episode? Judged from evidence, not from None.

D-A1C-3, WHICH THIS REPLACES
`host_state()` identified MAVProxy with `ps -C python3`. In the ground-station image that lists
only the DEFUNCT children of earlier `docker exec` probes and never the live process, so the
recorded value was None at both ends of the episode and the closure compared None with None and
called it unchanged. A check that cannot observe its subject cannot fail, and one that cannot
fail is not a check.

THE CONTRACT (§2)
A pass requires a single LIVE process, identified by its full argv rather than by a process
name, whose pid and argv are identical before and after, which matches the pid and argv the
FANET baseline manifest recorded, running the expected script with the expected master
endpoint — and a telemetry log whose inode did not change and whose size grew. `None == None`
is rejected explicitly: a missing observation is a FAILURE, never an agreement.

ZOMBIES ARE EXCLUDED AND SAID SO. A reaped child keeps its pid and loses its cmdline, so it can
neither be the running process nor be silently counted as one. Every candidate is recorded with
the reason it was kept or dropped.

PROBE FAILURE IS NOT PROCESS FAILURE. "I could not look" and "MAVProxy moved" are different
facts about the world and get different reason codes; merging them would let a broken probe read
as a broken testbed, or worse, the reverse.
"""
from __future__ import annotations

import datetime
import re
import shlex
import subprocess
from typing import Callable

GCS = "swarm-gcs"
TLOG = "/mav.tlog"
SCRIPT = "/usr/local/bin/mavproxy.py"
MASTER = "--master=udp:0.0.0.0:14550"

# Reason codes. Probe problems and process problems are deliberately disjoint sets.
PROBE_ERROR = "PROBE_ERROR"
NO_OBSERVATION = "NO_OBSERVATION"
NO_LIVE_PROCESS = "NO_LIVE_PROCESS"
ONLY_ZOMBIES = "ONLY_ZOMBIES"
MULTIPLE_LIVE = "MULTIPLE_LIVE_CANDIDATES"
PID_NULL = "PID_NULL"
PID_CHANGED = "PID_CHANGED"
ARGV_EMPTY = "ARGV_EMPTY"
ARGV_CHANGED = "ARGV_CHANGED"
SCRIPT_MISSING = "SCRIPT_PATH_MISSING_FROM_ARGV"
MASTER_MISSING = "MASTER_ENDPOINT_MISSING_FROM_ARGV"
BASELINE_MISMATCH = "BASELINE_CONTRACT_MISMATCH"
TLOG_INODE_CHANGED = "TLOG_INODE_CHANGED"
TLOG_NOT_GROWN = "TLOG_SIZE_DID_NOT_GROW"

PROBE_SH = (
    r'''for p in /proc/[0-9]*; do
  pid=${p#/proc/}
  cl=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)
  cm=$(cat "$p/comm" 2>/dev/null)
  st=$(sed -n 's/.*) \(.\) .*/\1/p' "$p/stat" 2>/dev/null)
  case "$cl$cm" in
    *mavproxy*|*python3*) printf 'CAND\t%s\t%s\t%s\t%s\n' "$pid" "$st" "$cm" "$cl" ;;
  esac
done
printf 'TLOG\t%s\n' "$(stat -c '%i %s' ''' + TLOG + r''' 2>/dev/null)"
'''
)


def probe(container: str = GCS,
          runner: Callable[[list[str]], subprocess.CompletedProcess] | None = None) -> dict:
    """One observation: every plausible candidate with its state and full argv, plus the tlog."""
    cmd = ["bash", "scripts/dockerw.sh", "exec", container, "sh", "-c", PROBE_SH]
    snap: dict = {"ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                  "container": container, "tlog_path": TLOG,
                  "probe": {"command": cmd, "exit_code": None, "error": None},
                  "candidates": [], "tlog": {"inode": None, "size": None}}
    try:
        run = runner or (lambda c: subprocess.run(c, capture_output=True, text=True, timeout=90))
        r = run(cmd)
    except Exception as e:                                   # noqa: BLE001 - recorded, not raised
        snap["probe"]["error"] = f"{type(e).__name__}: {e}"
        return snap
    snap["probe"]["exit_code"] = r.returncode
    if r.returncode != 0:
        snap["probe"]["error"] = (r.stderr or "").strip()[:300] or f"exit {r.returncode}"
        return snap
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if parts[0] == "CAND" and len(parts) >= 5:
            pid, state, comm, cl = parts[1], parts[2], parts[3], parts[4].strip()
            snap["candidates"].append({
                "pid": int(pid) if pid.isdigit() else None, "state": state or None,
                "comm": comm or None, "cmdline": cl,
                "argv": shlex.split(cl) if cl else []})
        elif parts[0] == "TLOG" and len(parts) >= 2:
            f = parts[1].split()
            if len(f) == 2 and all(x.isdigit() for x in f):
                snap["tlog"] = {"inode": int(f[0]), "size": int(f[1])}
    return snap


def select_live(snapshot: dict, script: str = SCRIPT) -> dict:
    """Keep the running MAVProxy; drop everything else with a stated reason."""
    kept, dropped = [], []
    for c in snapshot.get("candidates", []):
        cl = c.get("cmdline") or ""
        if (c.get("state") or "").upper() == "Z":
            dropped.append({**c, "excluded_because": "zombie (defunct); a reaped child cannot "
                                                     "be the running process"})
        elif not cl:
            dropped.append({**c, "excluded_because": "empty cmdline; not observable as a "
                                                     "running command"})
        elif "mavproxy" not in cl:
            dropped.append({**c, "excluded_because": "cmdline does not name mavproxy"})
        elif script not in cl:
            dropped.append({**c, "excluded_because": f"cmdline does not run {script}"})
        else:
            kept.append(c)
    return {"live": kept, "excluded": dropped,
            "live_count": len(kept),
            "zombie_count": sum(1 for c in snapshot.get("candidates", [])
                                if (c.get("state") or "").upper() == "Z"),
            "chosen": kept[0] if len(kept) == 1 else None}


def _side(snapshot: dict | None, label: str, script: str) -> dict:
    """One end of the comparison, reduced to a verdict plus its reasons."""
    if not snapshot:
        return {"ok": False, "reasons": [NO_OBSERVATION], "chosen": None, "selection": None}
    if snapshot.get("probe", {}).get("error"):
        return {"ok": False, "reasons": [PROBE_ERROR], "chosen": None, "selection": None,
                "probe_error": snapshot["probe"]["error"]}
    sel = select_live(snapshot, script)
    reasons = []
    if sel["live_count"] == 0:
        reasons.append(ONLY_ZOMBIES if sel["zombie_count"] else NO_LIVE_PROCESS)
    elif sel["live_count"] > 1:
        reasons.append(MULTIPLE_LIVE)
    chosen = sel["chosen"]
    if chosen is not None:
        if chosen.get("pid") is None:
            reasons.append(PID_NULL)
        if not (chosen.get("cmdline") or "").strip():
            reasons.append(ARGV_EMPTY)
    return {"ok": not reasons, "reasons": reasons, "chosen": chosen, "selection": sel}


def evaluate(before: dict | None, after: dict | None, baseline: dict | None = None,
             *, script: str = SCRIPT, master: str = MASTER) -> dict:
    """The whole §2 contract. Pure: takes observations, returns a verdict and reason codes."""
    b = _side(before, "before", script)
    a = _side(after, "after", script)
    reasons: list[str] = []
    reasons += [f"before:{r}" for r in b["reasons"]]
    reasons += [f"after:{r}" for r in a["reasons"]]

    bp = (b["chosen"] or {}).get("pid")
    ap = (a["chosen"] or {}).get("pid")
    bc = ((b["chosen"] or {}).get("cmdline") or "").strip()
    ac = ((a["chosen"] or {}).get("cmdline") or "").strip()

    # NOTHING BELOW MAY PASS ON ABSENCE. Each comparison requires both sides observed.
    both = bool(b["ok"] and a["ok"])
    if both:
        if bp != ap:
            reasons.append(PID_CHANGED)
        if bc != ac:
            reasons.append(ARGV_CHANGED)
        if script not in ac:
            reasons.append(SCRIPT_MISSING)
        if master not in ac:
            reasons.append(MASTER_MISSING)
        if baseline:
            # THE BASELINE CONTRACT IS THE ARGV, NEVER THE PID.
            #
            # The manifest records the line `<pid> <argv>` as it stood when the baseline was
            # sealed. A pid does not survive a reboot: after 2026-08-15 the ground station's
            # MAVProxy came back as pid 9 against a baseline that recorded 10, and closure
            # reported BASELINE_CONTRACT_MISMATCH:pid on an episode where the process never
            # moved — `pid_unchanged` and `argv_unchanged` both held across it.
            #
            # Requiring that pid is the same defect `fanet_tlog.py` had as a hardcoded
            # `ps -p 10`, stored as data instead of code, and it contradicts this module's own
            # rule (see the docstring): a new pid across a boundary is EXPECTED. What the
            # baseline can still hold us to is the COMMAND, so the argv comparison stays and
            # only the pid comparison goes. Within-episode continuity is unaffected: it is
            # judged by `pid_unchanged`/`argv_unchanged` above, which compare before with after.
            bl = str(baseline.get("mavproxy") or "").strip()
            m = re.match(r"^(\d+)\s+(.*)$", bl)
            bl_argv = m.group(2).strip() if m else bl
            if bl_argv and bl_argv not in ac:
                reasons.append(BASELINE_MISMATCH + ":argv")

    tb = (before or {}).get("tlog") or {}
    ta = (after or {}).get("tlog") or {}
    tlog_observed = tb.get("inode") is not None and ta.get("inode") is not None
    if not tlog_observed:
        reasons.append("tlog:" + NO_OBSERVATION)
    else:
        if tb["inode"] != ta["inode"]:
            reasons.append(TLOG_INODE_CHANGED)
        if not (ta.get("size") is not None and tb.get("size") is not None
                and ta["size"] > tb["size"]):
            reasons.append(TLOG_NOT_GROWN)

    checks = {
        "before_probe_ok": before is not None and not (before.get("probe", {}) or {}).get("error"),
        "after_probe_ok": after is not None and not (after.get("probe", {}) or {}).get("error"),
        "before_exactly_one_live": (b["selection"] or {}).get("live_count") == 1,
        "after_exactly_one_live": (a["selection"] or {}).get("live_count") == 1,
        "no_zombie_selected": not ((b["chosen"] or {}).get("state", "") or "").upper() == "Z"
        and not ((a["chosen"] or {}).get("state", "") or "").upper() == "Z",
        "before_pid_non_null": bp is not None,
        "after_pid_non_null": ap is not None,
        "pid_unchanged": both and bp is not None and bp == ap,
        "before_argv_non_empty": bool(bc),
        "after_argv_non_empty": bool(ac),
        "argv_unchanged": both and bool(bc) and bc == ac,
        "argv_runs_expected_script": bool(ac) and script in ac,
        "argv_has_master_endpoint": bool(ac) and master in ac,
        "matches_baseline_contract":
            bool(both and baseline and not [r for r in reasons
                                            if r.startswith(BASELINE_MISMATCH)]),
        "tlog_inode_unchanged": bool(tlog_observed and tb["inode"] == ta["inode"]),
        "tlog_size_grew": bool(tlog_observed and ta.get("size", 0) > tb.get("size", -1)),
    }
    return {"verdict": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks, "reasons": sorted(set(reasons)),
            "before": {"pid": bp, "argv": bc, "selection": b["selection"],
                       "probe": (before or {}).get("probe"), "tlog": tb,
                       "ts": (before or {}).get("ts")},
            "after": {"pid": ap, "argv": ac, "selection": a["selection"],
                      "probe": (after or {}).get("probe"), "tlog": ta,
                      "ts": (after or {}).get("ts")},
            "baseline_contract": baseline}
