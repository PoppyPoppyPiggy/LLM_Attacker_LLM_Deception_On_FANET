#!/usr/bin/env python3
"""§7 — telemetry-log continuity inside a run, lineage across restarts. `make fanet-tlog RUN_ID=`

WHY THE OLD INVARIANT WAS WRONG
The rule was "the tlog inode never changes". It held for exactly as long as nothing restarted.
On 2026-08-13 the host rebooted, the GCS container came back, MAVProxy reopened `/mav.tlog`
with the same inode and TRUNCATED it, and 2,376,397,423 bytes of telemetry went from
"guaranteed continuous" to gone — while the inode check still said PASS. An invariant that
survives the event it was meant to detect is not an invariant.

WHAT REPLACES IT
Two claims with different scopes, never merged:

  WITHIN a run       MAVProxy pid unchanged, inode unchanged, size non-decreasing, and the
                     byte offsets at the start and end of the run recorded so the run's own
                     slice of the log can be located later.
  ACROSS a boundary  a new pid and a new inode are EXPECTED. What must hold is that the
                     previous segment was preserved before the new one began: its path, inode,
                     size and SHA-256 are on record, and the new segment is linked to the boot
                     id and GCS start time that produced it.

The final criterion is `TLOG_EVIDENCE_LOSS=0` — no segment that was ever recorded has become
unreadable or shorter — not an unchanging inode.

PRESERVATION IS A COPY MADE BEFORE THE TRUNCATION, AND IT IS AN OPERATOR STEP
MAVProxy truncates on open. This program does not pass MAVProxy any option to prevent that:
whether such an option exists in the version in this image has not been established here, and
assuming one would be how the next 2 GB is lost. `--preserve` copies the CURRENT segment out
of the container to `logs/wf/tlog/` and hashes it, so the copy is made while the bytes still
exist. Run it before stopping or restarting the ground station.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

import a1_mavproxy_continuity as mc
import fanet_evidence as fev

REPO = fev.REPO
GCS = "swarm-gcs"
TLOG = "/mav.tlog"
LINEAGE = fev.ROOT / "tlog" / "lineage.json"

# D1-R1 reason codes. "I could not look" stays disjoint from "it is not there", for the same
# reason a1_mavproxy_continuity keeps them apart: merging them lets a broken probe read as a
# broken testbed.
MAV_OK = "OK"
MAV_PROBE_ERROR = mc.PROBE_ERROR
MAV_NONE = mc.NO_LIVE_PROCESS
MAV_ZOMBIE = mc.ONLY_ZOMBIES
MAV_MULTIPLE = mc.MULTIPLE_LIVE
MAV_SCRIPT = mc.SCRIPT_MISSING
MAV_MASTER = mc.MASTER_MISSING


def sh(*a: str, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(REPO / "scripts/dockerw.sh"), *a],
                          capture_output=True, text=True, timeout=timeout)


def discover_mavproxy(container: str = GCS, prober=None) -> dict:
    """WHICH process is writing this tlog, found by ARGV — never by a remembered pid.

    D1-R1. This used to be `ps -o pid=,args= -p 10 | grep mavproxy`: pid 10 was the MAVProxy
    of the session in which the line was written. After the 2026-08-15 host reboot MAVProxy
    came back as pid 9, so the probe matched nothing and every segment on record since then
    says "mavproxy: NOT RUNNING" about a process that is demonstrably running. A pid is not an
    identity across a reboot; the argv is.

    The discovery itself is `a1_mavproxy_continuity.probe`/`select_live`, reused rather than
    re-implemented: that module already walks /proc, keeps the full argv, and drops zombies
    with a stated reason. Duplicating it here would be a second answer to the same question.

    FAIL-CLOSED AND UNAMBIGUOUS. Zero live candidates fails. More than one live candidate
    fails as MULTIPLE rather than picking the first — "which of these is the ground station's
    MAVProxy" is not a question this may guess at. A probe that could not run fails as
    PROBE_ERROR, not as absence. Nothing here compares the pid with an earlier one.
    """
    snap = mc.probe(container) if prober is None else prober(container)
    out = {"container": container, "pid": None, "state": None, "argv": None,
           "candidates_live": 0, "candidates_zombie": 0, "verdict": None,
           "probe_error": (snap.get("probe") or {}).get("error"),
           "excluded": []}
    if out["probe_error"]:
        out["verdict"] = MAV_PROBE_ERROR
        return out
    # `select_live` is asked only to drop zombies, empty cmdlines and non-MAVProxy processes.
    # The EXACT script path and master endpoint are checked below instead of being folded into
    # that filter, so "a mavproxy that runs the wrong script" reports as SCRIPT_PATH_MISSING
    # rather than disappearing into NO_LIVE_PROCESS.
    sel = mc.select_live(snap, script="mavproxy")
    out["candidates_live"] = sel["live_count"]
    out["candidates_zombie"] = sel["zombie_count"]
    out["excluded"] = [{"pid": c.get("pid"), "state": c.get("state"),
                        "why": c.get("excluded_because")} for c in sel["excluded"]]
    if sel["live_count"] == 0:
        out["verdict"] = MAV_ZOMBIE if sel["zombie_count"] else MAV_NONE
        return out
    if sel["live_count"] > 1:
        out["verdict"] = MAV_MULTIPLE
        out["live_pids"] = [c.get("pid") for c in sel["live"]]
        return out
    c = sel["chosen"]
    argv = (c.get("cmdline") or "").strip()
    out.update({"pid": c.get("pid"), "state": c.get("state"), "argv": argv})
    if mc.SCRIPT not in argv:
        out["verdict"] = MAV_SCRIPT
    elif mc.MASTER not in argv:
        out["verdict"] = MAV_MASTER
    else:
        out["verdict"] = MAV_OK
    return out


def current_segment(prober=None) -> dict:
    """Everything identifying the live segment, read inside the container."""
    r = sh("exec", GCS, "sh", "-c", f"stat -c '%i %s %Y' {TLOG} 2>/dev/null")
    inode = size = mtime = None
    f = r.stdout.split()
    if len(f) >= 3 and all(x.isdigit() for x in f[:3]):
        inode, size, mtime = int(f[0]), int(f[1]), int(f[2])
    disc = discover_mavproxy(GCS, prober=prober)
    boot = pathlib.Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    started = sh("inspect", "-f", "{{.State.StartedAt}}", GCS).stdout.strip()
    # `mavproxy` keeps its old meaning (pid + argv, or empty) for readers that already use it,
    # but it is now DERIVED from the discovery instead of from a hardcoded pid.
    mav = f"{disc['pid']} {disc['argv']}" if disc["verdict"] == MAV_OK else ""
    return {"container": GCS, "path": TLOG, "inode": inode, "size": size, "mtime": mtime,
            "mavproxy": mav, "mavproxy_pid": disc["pid"], "mavproxy_argv": disc["argv"],
            "mavproxy_discovery": disc,
            "boot_id": boot, "gcs_started_at": started,
            "segment_id": f"{boot[:8]}-{started[:19]}-{inode}"}


def load_lineage() -> dict:
    if LINEAGE.exists():
        try:
            return json.loads(LINEAGE.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    return {"schema_version": 1, "segments": [], "preserved": []}


def save_lineage(doc: dict) -> None:
    LINEAGE.parent.mkdir(parents=True, exist_ok=True)
    tmp = LINEAGE.parent / ".lineage.json.tmp"
    tmp.write_text(json.dumps(doc, indent=2, default=str))
    tmp.replace(LINEAGE)


def observe(seg: dict) -> dict:
    """Record the segment, and say whether it continues the previous one or starts a new line."""
    doc = load_lineage()
    prev = doc["segments"][-1] if doc["segments"] else None
    rel = "FIRST"
    if prev:
        same = (prev["boot_id"] == seg["boot_id"]
                and prev["gcs_started_at"] == seg["gcs_started_at"]
                and prev["inode"] == seg["inode"])
        if same:
            rel = "CONTINUES" if (seg["size"] or 0) >= (prev["size"] or 0) else "TRUNCATED"
        else:
            rel = "NEW_SEGMENT"
    entry = {**seg, "relation_to_previous": rel,
              "previous_segment_id": prev["segment_id"] if prev else None,
              "observed_at": fev.datetime.datetime.now().astimezone().isoformat(
                  timespec="seconds")}
    doc["segments"].append(entry)
    save_lineage(doc)
    return {"entry": entry, "previous": prev, "lineage": doc}


def preserve(seg: dict) -> dict:
    """Copy the live segment out of the container BEFORE anything can truncate it."""
    outdir = fev.ROOT / "tlog"
    outdir.mkdir(parents=True, exist_ok=True)
    dest = outdir / f"mav-{seg['segment_id']}.tlog"
    if dest.exists():
        return {"copied": False, "why": "a copy of this segment already exists; evidence is "
                                        "append-only and is not replaced", "path": str(dest)}
    tmp = dest.with_suffix(".tlog.part")
    r = sh("cp", f"{GCS}:{TLOG}", str(tmp), timeout=1800)
    if r.returncode != 0 or not tmp.exists():
        return {"copied": False, "why": (r.stderr or r.stdout).strip()[:200]}
    h = hashlib.sha256()
    with open(tmp, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    tmp.replace(dest)
    rec = {"copied": True, "path": str(dest), "bytes": dest.stat().st_size,
           "sha256": h.hexdigest(), "segment_id": seg["segment_id"],
           "source_inode": seg["inode"], "source_size": seg["size"]}
    doc = load_lineage()
    doc["preserved"].append(rec)
    save_lineage(doc)
    return rec


def evidence_loss(doc: dict) -> dict:
    """A preserved copy that has vanished or shrunk is the only real loss this can detect."""
    lost = []
    for p in doc.get("preserved", []):
        f = pathlib.Path(p["path"])
        if not f.exists():
            lost.append({**p, "why": "preserved copy is missing"})
        elif f.stat().st_size < p["bytes"]:
            lost.append({**p, "why": f"preserved copy shrank to {f.stat().st_size}"})
    truncations = [s for s in doc.get("segments", [])
                   if s["relation_to_previous"] == "TRUNCATED"]
    unpreserved = []
    preserved_ids = {p["segment_id"] for p in doc.get("preserved", [])}
    for i, s in enumerate(doc.get("segments", [])):
        if s["relation_to_previous"] == "NEW_SEGMENT" and doc["segments"][i - 1]:
            prev = doc["segments"][i - 1]
            if prev["segment_id"] not in preserved_ids and (prev.get("size") or 0) > 0:
                unpreserved.append(prev["segment_id"])
    return {"lost_copies": lost, "truncations_seen": truncations,
            "segments_replaced_without_a_copy": sorted(set(unpreserved)),
            "TLOG_EVIDENCE_LOSS": len(lost) + len(truncations) + len(set(unpreserved))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preserve", action="store_true",
                    help="copy the live segment out of the container and hash it")
    a = ap.parse_args()
    started = fev.datetime.datetime.now().astimezone().isoformat(timespec="seconds")

    seg = current_segment()
    obs = observe(seg)
    pres = preserve(seg) if a.preserve else None
    loss = evidence_loss(load_lineage())

    lines = [f"tlog segment   id={seg['segment_id']}",
             f"  path={seg['path']} inode={seg['inode']} size={seg['size']}",
             f"  boot_id={seg['boot_id']}  gcs_started_at={seg['gcs_started_at']}",
             f"  mavproxy: pid={seg['mavproxy_pid']} argv={seg['mavproxy_argv']!r} "
             f"discovery={seg['mavproxy_discovery']['verdict']} "
             f"(live={seg['mavproxy_discovery']['candidates_live']} "
             f"zombie={seg['mavproxy_discovery']['candidates_zombie']})",
             f"  relation to previous: {obs['entry']['relation_to_previous']}"
             + (f" (prev {obs['previous']['segment_id']} size={obs['previous']['size']})"
                if obs["previous"] else ""),
             f"  segments on record: {len(obs['lineage']['segments'])}  "
             f"preserved copies: {len(obs['lineage']['preserved'])}",
             f"  TLOG_EVIDENCE_LOSS={loss['TLOG_EVIDENCE_LOSS']}"]
    if pres:
        lines.append(f"  preserve: {pres}")
    if loss["segments_replaced_without_a_copy"]:
        lines.append("  NOTE: these segments were replaced before any copy was taken and are "
                     f"not recoverable: {loss['segments_replaced_without_a_copy']}")
    body = "\n".join(lines)
    print(body)

    within_run_ok = obs["entry"]["relation_to_previous"] in ("FIRST", "CONTINUES")
    mav_ok = seg["mavproxy_discovery"]["verdict"] == MAV_OK
    d = fev.stage_from_env()
    fev.record(d, command=[sys.executable, __file__], rc=0, stdout=body)
    fev.ev.write_json(d, "tlog_segment.json",
                      {"segment": seg, "observation": obs["entry"],
                       "previous": obs["previous"], "preserved": pres, "loss": loss})
    fev.write_verdict(
        d, run_id=fev.os.environ["WF_RUN_ID"],
        profile=fev.os.environ.get("WF_PROFILE", "static-2hop"),
        verdicts={
            "TLOG_WITHIN_RUN_CONTINUITY": {
                "state": "PASS" if within_run_ok else "FAIL",
                "value": obs["entry"]["relation_to_previous"],
                "evidence": str(d / "tlog_segment.json")},
            "TLOG_SEGMENT_LINEAGE": {
                "state": "PASS" if loss["TLOG_EVIDENCE_LOSS"] == 0 else "FAIL",
                "value": f"segments={len(obs['lineage']['segments'])} "
                         f"preserved={len(obs['lineage']['preserved'])} "
                         f"loss={loss['TLOG_EVIDENCE_LOSS']}",
                "evidence": str(LINEAGE)},
            # D1-R1. Reported SEPARATELY from lineage: "the writer is not observable" and
            # "a segment was lost" are different facts, and the old code could not state the
            # first one at all.
            "MAVPROXY_DISCOVERY": {
                "state": "PASS" if mav_ok else "FAIL",
                "value": f"verdict={seg['mavproxy_discovery']['verdict']} "
                         f"pid={seg['mavproxy_pid']} "
                         f"live={seg['mavproxy_discovery']['candidates_live']} "
                         f"zombie={seg['mavproxy_discovery']['candidates_zombie']}",
                "evidence": str(d / "tlog_segment.json")}},
        started_at=started)
    fev.seal(d)
    ok = within_run_ok and loss["TLOG_EVIDENCE_LOSS"] == 0 and mav_ok
    print(f"\nVERIFY target=fanet-tlog ts={started}")
    print(f"EVIDENCE={d}")
    print(f"RESULT=FANET-TLOG:{'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
