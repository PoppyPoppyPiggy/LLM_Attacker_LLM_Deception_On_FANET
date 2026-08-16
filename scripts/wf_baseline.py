#!/usr/bin/env python3
"""FANET baseline closure — re-verify under a fresh run id and seal the result. `make fanet-baseline RUN_ID=`

WHAT THIS IS FOR
Everything F, G and H proved was proved across many attempts, some of which overwrote earlier
artifacts. This runs the closing subset ONCE under a new run id, writes every artifact
append-only under `logs/wf/<run_id>/<stage>/<attempt_id>/`, seals each stage with a SHA-256
manifest, and emits `FANET_BASELINE_MANIFEST.json` describing exactly what was verified, with
what code, against what configuration.

IT DOES NOT RESTORE THE TWO DESTROYED G ARTIFACTS and does not pretend to. Those are gone.
What this produces is a fresh, self-consistent baseline whose provenance is checkable.

FOUR VERDICTS, SEPARATED ON PURPOSE
  FUNCTIONAL          did the environment do the things
  EVIDENCE_INTEGRITY  is every artifact present, sealed and unmodified
  ROLLBACK            is the testbed back on management with nothing left running
  BASELINE_READY_FOR_ATTACKER   true only when the other three are PASS
A single verdict would let a clean rollback hide a failed measurement, or the reverse.

NO NEW CAPABILITY IS BUILT HERE. Each stage shells out to the entrypoint that already
implements it; this file sequences, captures and seals.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import subprocess
import sys

import fanet_probe as fp
import wf_evidence as ev

from honeydrone import paths as hpaths

REPO = fp.REPO
MGMT_IPS = ["10.31.100.11", "10.31.100.12", "10.31.100.13", "10.31.100.14", "10.31.100.15"]

# Files whose content defines this baseline. Hashed into the manifest so a later run can prove
# it used the same code and configuration, or show exactly where it differs.
CORE_FILES = [
    "config/wireless_scenario.yaml", "config/platform_map.yaml", "config/swarm_nodes.yaml",
    "config/toolchain.yaml", "dockerfiles/wireless.Dockerfile",
    "scripts/wf_plane.py", "scripts/wf_scientific.py", "scripts/wf_failover.py",
    "scripts/wf_lifecycle.sh", "scripts/wf_gate.py", "scripts/wf_evidence.py",
    "scripts/gcs_trusted_hub.py", "scripts/gcs_link.py", "scripts/tlog_segment.py",
    "scripts/fanet_inventory.py", "scripts/fanet_paths.py", "scripts/fanet_flight.py",
    "scripts/fanet_contract.py", "scripts/mavpcap.py", "src/honeydrone/environment.py",
    # `ALGORITHMS.md` IS PINNED AND STAYS PINNED. It reads as a retired document — it says so
    # itself — but `d1_live.precheck` re-hashes every entry here and asserts the count, so a
    # name in this list is a load-bearing artifact rather than a reference. Deleting it on
    # 2026-08-16 blocked a live episode outright. `docs/RESEARCH_CONTRACT.md` is pinned
    # ALONGSIDE it, not instead of it: swapping an entry silently re-bases what every future
    # baseline claims to reproduce.
    "src/honeydrone/aliases.py", "ALGORITHMS.md", "docs/RESEARCH_CONTRACT.md",
]


def sh(*a, t: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(REPO / "scripts/dockerw.sh"), *a],
                          capture_output=True, text=True, timeout=t)


def run_stage(run_id: str, stage: str, argv: list[str], timeout: int) -> dict:
    """Run one entrypoint, seal its stdout and parsed verdict into its own attempt directory."""
    att = ev.attempt_id()
    d = ev.stage_dir(run_id, stage, att)
    print(f"\n=== [{stage}] {' '.join(argv[-3:])} -> {d.relative_to(REPO)}")
    r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, cwd=REPO)
    ev.write(d, "stdout.txt", r.stdout)
    ev.write(d, "stderr.txt", r.stderr)
    verdicts = [l.strip() for l in r.stdout.splitlines() if l.startswith("RESULT=")]
    rec = {"stage": stage, "attempt": att, "argv": argv, "rc": r.returncode,
           "verdicts": verdicts, "ts": fp.now_iso()}
    ev.write_json(d, "result.json", rec)
    ev.seal(d)
    for v in verdicts:
        print(f"    {v}")
    if not verdicts:
        print(f"    (no RESULT line; rc={r.returncode})")
    return rec


def hub_state() -> dict:
    out = subprocess.run([str(REPO / ".venv/bin/python"),
                          str(REPO / "scripts/gcs_trusted_hub.py"), "stats"],
                         capture_output=True, text=True, timeout=90, cwd=REPO).stdout
    try:
        d = json.loads(out[:out.index("\nVERIFY")]) if "\nVERIFY" in out else json.loads(out)
    except (json.JSONDecodeError, ValueError):
        return {"error": "hub stats unreadable", "raw": out[:200]}
    veh = [l for l in d.get("links", []) if l["kind"] == "vehicle"]
    peers = sorted(l["peer"].split(":")[0] for l in veh)
    return {"vehicles": len(veh), "peer_ips": peers,
            "sysids": sorted(l["sysid"] for l in veh if l["sysid"] is not None),
            "duplicates": len(peers) - len(set(peers)),
            "wireless_peers": [p for p in peers if p.startswith("10.32.")],
            "allowed_ips": d.get("allowed_ips", []), "rejected_total": d.get("rejected_total")}


def router_endpoints() -> dict:
    from honeydrone import aliases
    out = {}
    for pod in ("md1", "md2", "md3", "md4", "hd1"):
        c = aliases.resolve_container(pod, "companion")
        argv = sh("exec", c, "pgrep", "-ax", "mavlink-routerd").stdout.strip()
        pid, _, cmd = argv.partition(" ")
        ep = [t for t in cmd.split() if t.count(":") == 1 and t.endswith(":14551")]
        out[pod] = {"container": c, "pid": pid, "endpoint": ep[0] if ep else None}
    return out


def armed_states() -> dict:
    probe = ('import json,sys,time\nfrom pymavlink import mavutil\n'
             'm=mavutil.mavlink_connection("tcp:%s:5762"%sys.argv[1],source_system=214)\n'
             'o={"armed":None}\nt=time.time()\n'
             'while time.time()-t<10:\n'
             '    h=m.recv_match(type="HEARTBEAT",blocking=True,timeout=2)\n'
             '    if h and h.get_srcComponent()==1 and h.get_srcSystem()<250:\n'
             '        o={"armed":bool(h.base_mode&128),"mode":h.custom_mode};break\n'
             'm.close()\nprint(json.dumps(o))\n')
    return {p: fp.run_in_host(probe, fp.fc_ip(p), timeout=60)
            for p in ("md1", "md2", "md3", "md4", "hd1")}


def tlog_state() -> dict:
    o = sh("exec", "swarm-gcs", "stat", "-c", "%s %i", "/mav.tlog").stdout.split()
    mp = sh("exec", "swarm-gcs", "ps", "-o", "pid=,args=", "-p", "10").stdout.strip()
    return {"size": int(o[0]), "inode": int(o[1]), "mavproxy": mp}


def leftovers() -> dict:
    """Counts, all of them integers.

    `pgrep -x` matches the process NAME exactly, so neither this call nor the shell running it
    can match itself — the trap that made an earlier hand check report a phantom wmediumd.
    """
    def count(cmd: str) -> int:
        out = subprocess.run(["bash", "-lc", cmd], capture_output=True, text=True).stdout
        return len([x for x in out.split() if x.strip()])
    return {"wf_containers": len([x for x in sh("ps", "-a", "--format", "{{.Names}}")
                                  .stdout.split() if x.startswith("wf-")]),
            "wmediumd": count("pgrep -x wmediumd || true"),
            "olsrd": count("pgrep -x olsrd || true"),
            "host_phys": count("iw dev 2>/dev/null | grep '^phy#' || true")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default=None)
    args = ap.parse_args()
    run_id = args.run_id or f"baseline-{datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}"
    py = str(REPO / ".venv/bin/python")
    print(f"FANET baseline closure   run_id={run_id}")

    pre = {"ts": fp.now_iso(), "tlog": tlog_state(), "hub": hub_state(),
           "routers": router_endpoints(), "armed": armed_states()}
    d0 = ev.stage_dir(run_id, "00-prestate", ev.attempt_id())
    ev.write_json(d0, "prestate.json", pre)
    ev.seal(d0)
    print(f"  pre: tlog inode={pre['tlog']['inode']} size={pre['tlog']['size']} "
          f"hub vehicles={pre['hub'].get('vehicles')}")

    stages = []
    # F1 with the hub RUNNING — the conflict this closure exists to fix.
    stages.append(run_stage(run_id, "10-f1-with-hub",
                            [py, "scripts/fanet_inventory.py"], 900))
    # One cold lifecycle: up -> topology -> FANET endpoint -> read -> bypass -> rollback -> down.
    stages.append(run_stage(run_id, "20-cold-lifecycle",
                            ["bash", "scripts/wf_lifecycle.sh"], 2400))

    post = {"ts": fp.now_iso(), "tlog": tlog_state(), "hub": hub_state(),
            "routers": router_endpoints(), "armed": armed_states(),
            "leftovers": leftovers()}
    d9 = ev.stage_dir(run_id, "90-poststate", ev.attempt_id())
    ev.write_json(d9, "poststate.json", post)
    ev.seal(d9)

    # ---- verdicts --------------------------------------------------------------------------
    def stage_ok(prefix, want):
        s = next((x for x in stages if x["stage"].startswith(prefix)), None)
        return bool(s) and any(want in v for v in s["verdicts"])

    functional = {
        "f1_13_of_13_with_hub_running": stage_ok("10-f1", "FANET-F1:PASS"),
        "cold_lifecycle": stage_ok("20-cold", "WF-LIFECYCLE:PASS"),
    }
    # The lifecycle's own stdout carries the per-step verdicts; read them back from the sealed
    # copy rather than re-running anything.
    life_dir = sorted((ev.ROOT / run_id / "20-cold-lifecycle").iterdir())[-1]
    life = (life_dir / "stdout.txt").read_text()
    functional.update({
        "gcs_readonly_5_of_5": "read-only success 5/5" in life,
        "two_hop_mavlink": "2-hop MAVLink targets ok: ['md3', 'md4']" in life
                           or "2-hop MAVLink targets ok: ['md3'" in life
                           or "2-hop MAVLink targets ok: ['md4'" in life,
        "attacker_5760_readonly": "RESULT=WF-G456:PASS" in life,
        "management_bypass_zero": "RESULT=WF-G456:PASS" in life,
        "endpoint_rollback": "RESULT=WF-ROLLBACK:PASS" in life,
        "wireless_cleanup": "RESULT=WF-DOWN:PASS" in life,
        "topology_matches_model": "match=True" in life,
        "static_routes_zero": "proto static` (would mean hand-installed): 0" in life,
    })

    rollback = {
        "routers_on_management": all(v["endpoint"] == "10.31.100.2:14551"
                                     for v in post["routers"].values()),
        "hub_allowlist_management": sorted(
            [a for a in post["hub"].get("allowed_ips", []) if a.startswith("10.")]) == MGMT_IPS,
        "hub_vehicle_peers_5": post["hub"].get("vehicles") == 5,
        "hub_peers_are_management": all(p.startswith("10.31.100.")
                                        for p in post["hub"].get("peer_ips", [])),
        "no_wireless_peers": not post["hub"].get("wireless_peers"),
        "no_duplicate_connections": post["hub"].get("duplicates") == 0,
        "no_leftover_wf_containers": post["leftovers"]["wf_containers"] == 0,
        "no_leftover_wmediumd": post["leftovers"]["wmediumd"] == 0,
        "no_leftover_olsrd": post["leftovers"]["olsrd"] == 0,
        "radios_returned_to_host": post["leftovers"]["host_phys"] >= 7,
        "mavproxy_pid_unchanged": post["tlog"]["mavproxy"] == pre["tlog"]["mavproxy"],
        "tlog_inode_unchanged": post["tlog"]["inode"] == pre["tlog"]["inode"],
        "tlog_grew": post["tlog"]["size"] > pre["tlog"]["size"],
        "all_disarmed": all(v.get("armed") is False for v in post["armed"].values()),
    }

    integrity = {}
    for stage_path in sorted((ev.ROOT / run_id).iterdir()):
        for att in sorted(stage_path.iterdir()):
            v = ev.verify(att)
            integrity[f"{stage_path.name}/{att.name}"] = v
    integrity_ok = all(v.get("intact") for v in integrity.values())

    fv = "PASS" if all(functional.values()) else "FAIL"
    iv = "PASS" if integrity_ok else "FAIL"
    rv = "PASS" if all(rollback.values()) else "FAIL"
    ready = fv == "PASS" and iv == "PASS" and rv == "PASS"

    # ---- manifest ---------------------------------------------------------------------------
    git_head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                              cwd=REPO).stdout.strip()
    diff = subprocess.run(["git", "diff"], capture_output=True, text=True, cwd=REPO).stdout
    status = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True,
                            cwd=REPO).stdout
    import yaml
    sc = yaml.safe_load((REPO / "config/wireless_scenario.yaml").read_text())
    tc = yaml.safe_load((REPO / "config/toolchain.yaml").read_text())
    manifest = {
        "generated": fp.now_iso(), "run_id": run_id,
        "git": {"head": git_head, "diff_sha256": hashlib.sha256(diff.encode()).hexdigest(),
                "diff_bytes": len(diff), "status_sha256":
                    hashlib.sha256(status.encode()).hexdigest(),
                "dirty_paths": len(status.splitlines())},
        "core_files": {f: (ev.sha256_file(REPO / f) if (REPO / f).exists() else None)
                       for f in CORE_FILES},
        "toolchain": {"olsrd_commit": tc["olsrd"]["commit"],
                      "olsrd_build": tc["olsrd"]["build"],
                      "wmediumd_commit": tc["wmediumd"]["commit"],
                      "sidecar_image": "honeydrone/wireless:olsrd",
                      "sidecar_base": "debian:bookworm-slim"},
        "radio_profile": sc["radio"],
        "coordinates": {"nodes": {k: v["enu_m"] for k, v in sc["nodes"].items()},
                        "gcs": sc["gcs"]["enu_m"],
                        "attacker_ingress": sc["attacker_ingress"]["enu_m"]},
        "expected_topology": sc["expected_topology"],
        "evidence": {k: {"dir": v["dir"], "files": v.get("files"),
                         "intact": v.get("intact")} for k, v in integrity.items()},
        "final_state": {"routers": post["routers"], "hub": post["hub"],
                        "tlog": post["tlog"], "armed": post["armed"],
                        "leftovers": post["leftovers"]},
        "checks": {"functional": functional, "rollback": rollback},
        "verdicts": {"FUNCTIONAL_VERDICT": fv, "EVIDENCE_INTEGRITY_VERDICT": iv,
                     "ROLLBACK_VERDICT": rv, "BASELINE_READY_FOR_ATTACKER": ready},
        "not_restored": ["logs/wf/wf-20260812T031240/G2-gcs-readonly.json",
                         "logs/wf/wf-20260812T031240/G456-separation-ingress.json"],
        "not_restored_note": "overwritten by the H-6 regression before evidence was made "
                             "append-only; not recoverable and not reconstructed",
    }
    hpaths.ensure_manifest_dirs()
    mpath = hpaths.manifest("FANET_BASELINE_MANIFEST.json")
    tmp = mpath.with_name(".FANET_BASELINE_MANIFEST.json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2, default=str))
    tmp.replace(mpath)

    print(f"\nVERIFY target=wf-baseline run_id={run_id}")
    for name, group in (("functional", functional), ("rollback", rollback)):
        for k, v in group.items():
            print(f"  {'ok  ' if v else 'FAIL'} {name}: {k}")
    for k, v in integrity.items():
        print(f"  {'ok  ' if v.get('intact') else 'FAIL'} evidence: {k} "
              f"files={v.get('files')}")
    print(f"\n  FUNCTIONAL_VERDICT            = {fv}")
    print(f"  EVIDENCE_INTEGRITY_VERDICT    = {iv}")
    print(f"  ROLLBACK_VERDICT              = {rv}")
    print(f"  BASELINE_READY_FOR_ATTACKER   = {str(ready).lower()}")
    print(f"MANIFEST={mpath.relative_to(REPO)}")
    print(f"RESULT=WF-BASELINE:{'PASS' if ready else 'FAIL'}")
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main())
