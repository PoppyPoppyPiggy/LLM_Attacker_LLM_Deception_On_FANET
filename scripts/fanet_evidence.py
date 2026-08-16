#!/usr/bin/env python3
"""Stage evidence and machine-readable verdicts for the FANET units (§2, §6).

ONE LAYOUT, NO EXCEPTIONS
    logs/wf/<run_id>/<stage>/<attempt_id>/command.json
                                          stdout.log
                                          stderr.log
                                          runtime_state.json
                                          verdict.json
                                          MANIFEST.sha256
    logs/wf/<run_id>/verdict.json          <- the run's rolled-up verdicts

WHY THE ROLL-UP IS A FILE AND NOT A TABLE IN A REPORT
The previous report's verdict table was typed by hand, and it had a missing value and a broken
row. A hand-written summary of a run is a second, unchecked account of it. `verdict.json` is
written by whatever actually ran, the Markdown is generated FROM it, and the two therefore
cannot disagree — `scripts/fanet_report.py` refuses to invent a row the JSON does not have.

FAIL CLOSED ON THE PATH. `stage_from_env` raises when WF_RUN_ID/WF_STAGE are absent, so a
script run directly cannot fall back to a flat `logs/fanet-*.json`. The flat files were how
F1/F2/F3 evidence ended up outside the append-only tree with no manifest covering it.

APPEND-ONLY MEANS REFUSAL. A directory that already holds evidence is never written to again;
a re-run takes a new attempt id. `wf_evidence` owns the atomic write, the refusal and the
SHA-256 manifest, and this module adds only the FANET-specific shape on top.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import subprocess

import wf_evidence as ev

REPO = ev.REPO
ROOT = ev.ROOT                     # logs/wf
RUN_VERDICT = "verdict.json"
SCHEMA = 1

# The only states a verdict may take (§2). A value outside this set is a typo that would be
# read as a result, so it is rejected at write time rather than rendered into a report.
STATES = ("PASS", "FAIL", "BLOCKED", "NOT_STARTED", "NOT_MEASURED",
          "NOT_IMPLEMENTED", "LIMITED")


class BadState(ValueError):
    """A verdict used a state outside the allowed vocabulary."""


class NoRunContext(RuntimeError):
    """Evidence was produced without a run id and stage. There is nowhere append-only to put
    it, and the flat fallback is exactly what §6 forbids."""


def attempt_id(now: datetime.datetime | None = None) -> str:
    return ev.attempt_id(now)


def stage_dir(run_id: str, stage: str, attempt: str | None = None) -> pathlib.Path:
    d = ROOT / run_id / stage / (attempt or attempt_id())
    if d.exists() and any(d.iterdir()):
        raise ev.EvidenceExists(f"{d} already holds evidence; a new attempt id is required")
    d.mkdir(parents=True, exist_ok=True)
    return d


def stage_from_env() -> pathlib.Path:
    run_id, stage = os.environ.get("WF_RUN_ID"), os.environ.get("WF_STAGE")
    if not run_id or not stage:
        raise NoRunContext(
            "WF_RUN_ID and WF_STAGE are required. Evidence is append-only at "
            "logs/wf/<run_id>/<stage>/<attempt_id>/ and this program will not write a flat "
            "file instead. Run it through its Makefile target, or set both variables.")
    return stage_dir(run_id, stage)


# ------------------------------------------------------------------ the shared runtime probe

def _sh(*argv: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


def _docker(*argv: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return _sh("bash", str(REPO / "scripts/dockerw.sh"), *argv, timeout=timeout)


def hwsim_phys() -> list[dict]:
    """Every 802.11 phy, with the DRIVER that owns it (§3).

    Ownership is decided by the driver symlink, never by counting `iw dev` output or guessing
    from a MAC prefix: a physical card must never be counted as a FANET radio, and a hwsim phy
    that has been moved into a namespace must not be silently recounted as one that has not.
    """
    base = pathlib.Path("/sys/class/ieee80211")
    out = []
    for phy in sorted(base.glob("phy*"), key=lambda p: int(p.name[3:])):
        drv = None
        link = phy / "device/driver"
        if link.is_symlink():
            drv = link.resolve().name
        mac = (phy / "macaddress")
        idx = phy / "device/hwsim_index"       # not present on all kernels; recorded if it is
        out.append({"phy": phy.name, "driver": drv,
                    "mac": mac.read_text().strip() if mac.exists() else None,
                    "hwsim": drv == "mac80211_hwsim",
                    "hwsim_index": int((idx).read_text().strip()) if idx.exists() else None})
    return out


def runtime_state() -> dict:
    """One snapshot, written by every stage, so two stages can be compared field by field."""
    mod = pathlib.Path("/sys/module/mac80211_hwsim")
    param = mod / "parameters/radios"
    names = _docker("ps", "-a", "--format", "{{.Names}}").stdout.split()
    running = _docker("ps", "--format", "{{.Names}}").stdout.split()
    tlog = _docker("exec", "swarm-gcs", "sh", "-c",
                   "stat -c '%i %s' /mav.tlog 2>/dev/null; "
                   "ps -o pid=,args= -p 1 -p 10 2>/dev/null | grep mavproxy || true")
    inode = size = None
    mavproxy = None
    for line in tlog.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2 and all(p.isdigit() for p in parts):
            inode, size = int(parts[0]), int(parts[1])
        elif "mavproxy" in line:
            mavproxy = line.strip()
    phys = hwsim_phys()
    return {
        "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "boot_id": pathlib.Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "kernel": _sh("uname", "-r").stdout.strip(),
        "module": {"loaded": mod.exists(),
                   "param_radios": int(param.read_text().strip()) if param.exists() else None},
        "phys": phys,
        "hwsim_phy_count": sum(1 for p in phys if p["hwsim"]),
        "non_hwsim_phys": [p["phy"] for p in phys if not p["hwsim"]],
        "processes": {"wmediumd": _sh("pgrep", "-x", "wmediumd").stdout.split(),
                      "olsrd": _sh("pgrep", "-x", "olsrd").stdout.split(),
                      "tcpdump": _sh("pgrep", "-x", "tcpdump").stdout.split()},
        "netns": [n for n in _sh("ip", "netns", "list").stdout.splitlines() if n.strip()],
        "containers": {"running": len(running),
                       "wf": sorted(n for n in names if n.startswith("wf-")),
                       "capture": sorted(n for n in names
                                         if n.startswith(("a1-cap-", "cap-")))},
        "plane_state_file": (ROOT / "plane-state.json").exists(),
        "tlog": {"inode": inode, "size": size, "mavproxy": mavproxy},
    }


# ------------------------------------------------------------------------------ the recorder

def record(d: pathlib.Path, *, command: list[str] | str, rc: int | None,
           stdout: str = "", stderr: str = "", extra: dict | None = None) -> None:
    """command.json + stdout.log + stderr.log for one stage (§6)."""
    ev.write_json(d, "command.json", {
        "command": command, "returncode": rc,
        "cwd": str(REPO), "ts": datetime.datetime.now().astimezone().isoformat(),
        "monotonic": round(__import__("time").monotonic(), 4),
        "stdout_sha256": hashlib.sha256(stdout.encode()).hexdigest(),
        "stderr_sha256": hashlib.sha256(stderr.encode()).hexdigest(),
        **(extra or {})})
    ev.write(d, "stdout.log", stdout)
    ev.write(d, "stderr.log", stderr)


def git_state() -> dict:
    def g(*a):
        return _sh("git", "-C", str(REPO), *a).stdout.strip()
    diff = _sh("git", "-C", str(REPO), "diff", "HEAD").stdout
    return {"head": g("rev-parse", "HEAD"), "branch": g("rev-parse", "--abbrev-ref", "HEAD"),
            "diff_sha256": hashlib.sha256(diff.encode()).hexdigest(),
            "diff_bytes": len(diff.encode()),
            "dirty": [l for l in g("status", "--porcelain").splitlines()]}


def write_verdict(d: pathlib.Path, run_id: str, profile: str, verdicts: dict,
                  *, started_at: str, blocker: str | None = None,
                  cleanup: dict | None = None, state: dict | None = None) -> dict:
    """Write a stage's verdict.json AND merge it into the run's roll-up (§2)."""
    for k, v in verdicts.items():
        s = v["state"] if isinstance(v, dict) else v
        if s not in STATES:
            raise BadState(f"{k}={s!r} is not one of {STATES}")
    st = state if state is not None else runtime_state()
    doc = {"schema_version": SCHEMA, "run_id": run_id, "attempt_id": d.name,
           "stage": d.parent.name, "profile": profile,
           "git": git_state(), "boot_id": st["boot_id"],
           "started_at": started_at,
           "ended_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
           "verdicts": {k: (v if isinstance(v, dict) else {"state": v, "evidence": None})
                        for k, v in verdicts.items()},
           "blocker": blocker, "cleanup": cleanup}
    ev.write_json(d, "runtime_state.json", st)
    ev.write_json(d, "verdict.json", doc)
    merge_run_verdict(run_id, doc)
    return doc


def merge_run_verdict(run_id: str, doc: dict) -> pathlib.Path:
    """The run-level roll-up. NOT append-only: it is an index over the stages, which are.

    Later stages overwrite earlier verdicts for the same key on purpose — a run's answer for
    OLSR_VERDICT is the one from the stage that measured it last — and every entry keeps the
    stage and attempt it came from so the claim can be traced back to sealed evidence.
    """
    p = ROOT / run_id / RUN_VERDICT
    p.parent.mkdir(parents=True, exist_ok=True)
    cur = json.loads(p.read_text()) if p.exists() else {
        "schema_version": SCHEMA, "run_id": run_id, "verdicts": {}, "stages": [],
        "started_at": doc["started_at"], "profile": doc["profile"]}
    for k, v in doc["verdicts"].items():
        cur["verdicts"][k] = {**v, "stage": doc["stage"], "attempt_id": doc["attempt_id"]}
    cur["stages"].append({"stage": doc["stage"], "attempt_id": doc["attempt_id"],
                          "ended_at": doc["ended_at"],
                          "verdicts": {k: v["state"] for k, v in doc["verdicts"].items()}})
    cur.update({"git_head": doc["git"]["head"], "diff_hash": doc["git"]["diff_sha256"],
                "boot_id": doc["boot_id"], "profile": doc["profile"],
                "ended_at": doc["ended_at"],
                "blocker": doc.get("blocker") or cur.get("blocker"),
                "cleanup": doc.get("cleanup") or cur.get("cleanup")})
    tmp = p.parent / f".{RUN_VERDICT}.tmp"
    tmp.write_text(json.dumps(cur, indent=2, default=str))
    os.replace(tmp, p)
    return p


def seal(d: pathlib.Path) -> pathlib.Path:
    return ev.seal(d)
