#!/usr/bin/env python3
"""A1 §14 — episode closure, checked rather than assumed. `make a1-closure EPISODE_ID=...`

WHY THIS IS A SEPARATE PROGRAM
`a1_attacker.py` restores the parameters it moved and stops there, which is correct for the
episode but is only step 2 of §14's eleven. The remaining nine put the testbed back the way the
FANET baseline left it — endpoints on management, plane down, hub allowlist back, nothing
leftover — and they have to be verifiable independently of the run that made the mess. A
teardown that lives inside the thing being torn down cannot report that it failed.

IT DOES NOT REIMPLEMENT THE TEARDOWN. Steps 4-6 are `make wf-down`, the same entrypoint the
lifecycle test uses. This program sequences, observes and judges; it does not own a second copy
of how the plane comes down.

CONTINUITY IS COMPARED, NOT ASSERTED. `logs/attacker/<episode>/00-target/*/host_state_before.json`
holds the MAVProxy pid/argv and the tlog inode/size read before the episode. Everything here is
a comparison against that file. If it is missing, the check is reported UNKNOWN — not passed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

import fanet_probe as fp
import wf_evidence as ev

import a1_attacker as a1

REPO = fp.REPO
FENCE_BASELINE = {"FENCE_ENABLE": 0.0, "FENCE_RADIUS": 150.0,
                  "FENCE_ALT_MAX": 100.0, "FENCE_ACTION": 1.0}
PODS = ("md1", "md2", "md3", "md4", "hd1")


def latest(episode: str, stage: str) -> pathlib.Path | None:
    d = a1.LEDGER_ROOT / episode / stage
    subs = sorted(p for p in d.iterdir() if p.is_dir()) if d.exists() else []
    return subs[-1] if subs else None


def baseline_core_files() -> dict:
    """§14-11. The FANET baseline's own hashes, recomputed. A1 may add attacker files; it may
    not move these, and the closure is where that is proved rather than promised."""
    man = json.loads((REPO / "FANET_BASELINE_MANIFEST.json").read_text())
    bad = {}
    for f, want in man["core_files"].items():
        p = REPO / f
        got = (hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "MISSING")
        if got != want:
            bad[f] = {"expected": want, "observed": got}
    return {"run_id": man["run_id"], "files_checked": len(man["core_files"]),
            "manifest_sha256": ev.sha256_file(REPO / "FANET_BASELINE_MANIFEST.json"),
            "mismatches": bad, "intact": not bad}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode-id", required=True)
    ap.add_argument("--skip-teardown", action="store_true",
                    help="observe and judge without running `make wf-down` (diagnosis only)")
    args = ap.parse_args()
    ep = args.episode_id
    if not (a1.LEDGER_ROOT / ep).exists():
        print(f"RESULT=A1-CLOSURE:FAILED (no such episode {ep})")
        return 2

    before = None
    d00 = latest(ep, "00-target")
    if d00 and (d00 / "host_state_before.json").exists():
        before = json.loads((d00 / "host_state_before.json").read_text())

    out: dict = {"episode_id": ep, "generated": fp.now_iso(), "steps": {}}

    # ---- 1-3: ground truth of every aircraft, and whether it equals the baseline ----------
    gt = {}
    for pod, i in zip(PODS, (1, 2, 3, 4, 5)):
        gt[pod] = a1.ground_truth(f"10.31.{i}.2")
    out["steps"]["1_3_ground_truth_after_restore"] = gt
    at_baseline = {p: {k: g["params"].get(k) for k in FENCE_BASELINE
                       if g["params"].get(k) != FENCE_BASELINE[k]} for p, g in gt.items()}
    drift = {p: d for p, d in at_baseline.items() if d}
    disarmed = {p: g.get("armed") for p, g in gt.items()}

    # ---- 4-6: endpoints back to management, hub allowlist back, plane down ----------------
    if args.skip_teardown:
        out["steps"]["4_6_teardown"] = {"skipped": True}
        td_rc = None
    else:
        r = subprocess.run(["make", "wf-down"], cwd=REPO, capture_output=True, text=True,
                           timeout=900)
        td_rc = r.returncode
        out["steps"]["4_6_teardown"] = {"returncode": td_rc,
                                        "stdout_tail": r.stdout[-4000:],
                                        "stderr_tail": r.stderr[-2000:]}

    # ---- 6: hub on management, five vehicle peers -----------------------------------------
    hub = json.loads(subprocess.run(
        [str(REPO / ".venv/bin/python"), str(REPO / "scripts/gcs_trusted_hub.py"), "stats"],
        capture_output=True, text=True, cwd=REPO).stdout.split("VERIFY")[0] or "{}")
    peers = [v.get("peer", "") for v in hub.get("vehicles", [])]
    out["steps"]["6_hub"] = {"vehicles": len(hub.get("vehicles", [])),
                             "sysids": sorted(v.get("sysid") for v in hub.get("vehicles", [])),
                             "peers": peers, "allowed_ips": hub.get("allowed_ips"),
                             "rejected_total": hub.get("rejected_total")}

    # ---- 7-8: MAVProxy and the telemetry log ----------------------------------------------
    after = a1.host_state()
    out["steps"]["7_8_host_state"] = {"before": before, "after": after}

    # ---- 10: nothing left running ----------------------------------------------------------
    names = subprocess.run(["bash", str(REPO / "scripts/dockerw.sh"), "ps", "-a",
                            "--format", "{{.Names}}"], capture_output=True, text=True).stdout
    leftovers = {
        "a1_capture_containers": sorted(n for n in names.split() if n.startswith("a1-cap-")),
        "wf_containers": sorted(n for n in names.split() if n.startswith("wf-")),
        "wmediumd": subprocess.run(["pgrep", "-x", "wmediumd"], capture_output=True,
                                   text=True).stdout.split(),
        "olsrd": subprocess.run(["pgrep", "-x", "olsrd"], capture_output=True,
                                text=True).stdout.split(),
        "tcpdump": subprocess.run(["pgrep", "-x", "tcpdump"], capture_output=True,
                                  text=True).stdout.split(),
    }
    out["steps"]["10_leftovers"] = leftovers

    # ---- 11: the FANET baseline's own files -------------------------------------------------
    core = baseline_core_files()
    out["steps"]["11_baseline_core_files"] = core

    # ---- verdicts ---------------------------------------------------------------------------
    tlog_before = (before or {}).get("tlog") or {}
    tlog_after = after.get("tlog") or {}
    checks = {
        "1_3_ground_truth_re_read": all(g.get("params") for g in gt.values()),
        "2_all_params_at_baseline": not drift,
        "4_6_teardown_succeeded": args.skip_teardown or td_rc == 0,
        "6_hub_five_management_peers":
            len(hub.get("vehicles", [])) == 5
            and all(p.startswith("10.31.100.") for p in peers),
        "7_mavproxy_pid_and_argv_unchanged":
            (before is not None) and after.get("mavproxy") == before.get("mavproxy"),
        "8_tlog_inode_unchanged":
            (before is not None) and tlog_after.get("inode") == tlog_before.get("inode"),
        "8_tlog_grew":
            (before is not None) and tlog_before.get("size") is not None
            and tlog_after.get("size", -1) >= tlog_before.get("size", 0),
        "9_all_disarmed": all(v is False for v in disarmed.values()),
        "10_no_leftovers": not any(leftovers.values()),
        "11_baseline_core_files_intact": core["intact"],
    }
    if before is None:
        for k in ("7_mavproxy_pid_and_argv_unchanged", "8_tlog_inode_unchanged", "8_tlog_grew"):
            checks[k] = "UNKNOWN (no host_state_before.json for this episode)"
    out["checks"] = checks
    out["param_drift"] = drift
    out["disarmed"] = disarmed
    ok = all(v is True for v in checks.values())
    out["CLOSURE_VERDICT"] = "PASS" if ok else "FAIL"

    d40 = a1.a1_stage(ep, "40-closure")
    ev.write_json(d40, "closure.json", out)
    ev.seal(d40)

    mp = REPO / "ATTACKER_A1_MANIFEST.json"
    if mp.exists():
        man = json.loads(mp.read_text())
        if man.get("episode_id") == ep:
            man["closure"] = {"dir": str(d40), "verify": ev.verify(d40),
                              "checks": checks, "CLOSURE_VERDICT": out["CLOSURE_VERDICT"],
                              "param_drift": drift, "leftovers": leftovers,
                              "baseline_core_files": core}
            tmp = REPO / ".ATTACKER_A1_MANIFEST.json.tmp"
            tmp.write_text(json.dumps(man, indent=2, default=str))
            tmp.replace(mp)
            out["manifest_updated"] = True
        else:
            out["manifest_updated"] = False   # a later episode owns the manifest; do not touch

    print(f"\nVERIFY target=a1-closure episode_id={ep} ts={fp.now_iso()}")
    for k, v in checks.items():
        print(f"  {'ok  ' if v is True else 'FAIL'} {k} = {v}")
    print(f"  param_drift={drift or 'none'}  disarmed={disarmed}")
    print(f"  leftovers={ {k: len(v) for k, v in leftovers.items()} }")
    print(f"EVIDENCE={d40}")
    print(f"RESULT=A1-CLOSURE:{out['CLOSURE_VERDICT']}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
