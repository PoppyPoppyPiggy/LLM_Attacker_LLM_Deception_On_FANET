#!/usr/bin/env python3
"""labctl — researcher control interface for the integrated FANET Honeydrone lab (LAB-V1).

Non-destructive commands over the LAB-V1 substrate. Never auto-installs anything; `doctor` reports and fails
clearly. Scientific efficacy execution is FAIL-CLOSED (`experiment run`). No efficacy episodes are produced.

  doctor
  network {doctor,list,generate,inspect,verify}
  dvd {up,status,down}
  diagnostic {run,manual}                # implemented in the diagnostics module (increment G)
  inspect {episode,network,lure,attacker} <id>
  plan {rq1,rq2,rq3}
  experiment {verify,run}                # run is fail-closed until a frozen integrated manifest authorizes it

Run: source ~/.honeydrone_sim_env ; python3 experiment/labctl.py doctor
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from experiment.lab import fanet_trace as FT          # noqa: E402
from experiment.lab import dvd_runtime as DR          # noqa: E402
from experiment.lab import provenance as PROV         # noqa: E402

DVD_PIN = "d757a31aa7da091c1ee1d649efcd0b3d6ba28580"
INET_COMMIT = "0a1d4097331b6731639fd07dd742bd560470c720"
REQUIRED_MODELS = {"qwen2.5:7b": "845dbda0ea48", "qwen2.5:0.5b": "a8b0c5157701"}

# Network profiles (§12). All four executable via real OMNeT (LAB-V1.1): N0/N2 in the base ini, N1/N3 in
# dynamic.ini. Construct discriminant recorded in experiment/scenarios/lab_v1_1/diversity_audit.json.
from experiment.lab import fanet_trace as FT2          # noqa: E402
from experiment.lab import scenario_registry as SR      # noqa: E402
PROFILES = {p: {"config": FT2.PROFILES[p]["config"], "status": "available", "desc": FT2.PROFILES[p]["construct"]}
            for p in ("N0", "N1", "N2", "N3")}
PHASES = ("ingress", "survey_active", "station_keeping")


def _sh(*a):
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def _ok(b):
    return "ok" if b else "FAIL"


# ---------------- doctor ----------------
def cmd_doctor(_):
    branch = _sh("git", "-C", str(REPO), "branch", "--show-current")
    head = _sh("git", "-C", str(REPO), "rev-parse", "HEAD")
    dirty = bool(_sh("git", "-C", str(REPO), "status", "--porcelain", "--untracked-files=no"))
    opp = shutil.which("opp_run")
    omnet_ver = ""
    vf = FT.OMNETPP_ROOT / "Version"
    if vf.exists():
        omnet_ver = vf.read_text().strip()
    inet_head = _sh("git", "-C", str(FT.INET_ROOT), "rev-parse", "HEAD")
    inet_tag = _sh("git", "-C", str(FT.INET_ROOT), "describe", "--tags", "--always")
    inet_lib = (FT.INET_ROOT / "src/libINET.so").exists() or (FT.INET_ROOT / "out/clang-release/src/libINET.so").exists()
    docker_ver = _sh("docker", "version", "--format", "{{.Server.Version}}")
    dvd_head = _sh("git", "-C", str(REPO / "upstream/Damn-Vulnerable-Drone"), "rev-parse", "HEAD")
    dvd_dirty = bool(_sh("git", "-C", str(REPO / "upstream/Damn-Vulnerable-Drone"), "status", "--porcelain"))
    ollama_ver = _sh("ollama", "--version")
    models = {}
    try:
        import urllib.request
        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=6) as r:
            for m in json.load(r).get("models", []):
                models[m["name"]] = m["digest"][:12]
    except Exception:  # noqa: BLE001
        pass
    try:
        swarm = {k: v.get("running") for k, v in DR.status().items() if k in DR.NODES}
    except Exception:  # noqa: BLE001
        swarm = {}
    report = {
        "repo": {"branch": branch, "head": head, "tracked_dirty": dirty},
        "omnet": {"opp_run": opp, "version": omnet_ver, "ok": bool(opp and "6.0.3" in omnet_ver)},
        "inet": {"tag": inet_tag, "commit": inet_head, "commit_ok": inet_head == INET_COMMIT, "lib_built": inet_lib},
        "docker": {"version": docker_ver, "ok": bool(docker_ver)},
        "dvd_upstream": {"head": dvd_head, "pristine": (dvd_head == DVD_PIN and not dvd_dirty)},
        "ollama": {"version": ollama_ver, "models": models,
                   "required_present": {m: (models.get(m, "").startswith(d)) for m, d in REQUIRED_MODELS.items()}},
        "lab_swarm": swarm,
        "ports": {"companion_base": 13011, "hd1": 13099, "ollama": 11434},
    }
    print(json.dumps(report, indent=1))
    fails = []
    if not report["omnet"]["ok"]:
        fails.append("OMNeT++ 6.0.3 / opp_run not found (source ~/.honeydrone_sim_env)")
    if not report["inet"]["commit_ok"] or not inet_lib:
        fails.append("INET v4.5.4 @ %s with built libINET.so required" % INET_COMMIT)
    if not report["docker"]["ok"]:
        fails.append("Docker not usable")
    if not report["dvd_upstream"]["pristine"]:
        fails.append("DVD upstream not pristine at %s" % DVD_PIN)
    if not all(report["ollama"]["required_present"].values()):
        fails.append("required Ollama models missing: %s" % REQUIRED_MODELS)
    if fails:
        print("\nDOCTOR: NOT READY (no auto-install; fix manually):", file=sys.stderr)
        for f in fails:
            print("  - " + f, file=sys.stderr)
        sys.exit(1)
    print("\nDOCTOR: substrate READY")


# ---------------- network ----------------
def _ctx_by_id(cid):
    return next((c for c in SR.load_contexts() if c["scenario_context_id"] == cid), None)


def cmd_network(a):
    if a.network_cmd == "doctor":
        opp = shutil.which("opp_run")
        lib = (FT.INET_ROOT / "src/libINET.so").exists() or (FT.INET_ROOT / "out/clang-release/src/libINET.so").exists()
        print(json.dumps({"opp_run": opp, "inet_lib": lib, "ready": bool(opp and lib)}, indent=1))
        sys.exit(0 if (opp and lib) else 1)
    if a.network_cmd == "list":
        reals = SR.load_realizations()
        print(json.dumps({"profiles": PROFILES, "phases": list(PHASES),
                          "distinct_network_realizations": len(reals), "scenario_contexts": len(SR.load_contexts()),
                          "registered_seeds": list(SR.REGISTERED_SEEDS)}, indent=1))
        return
    if a.network_cmd == "matrix":
        reals = {r["network_realization_id"]: r for r in SR.load_realizations()}
        rows = []
        for prof in ("N0", "N1", "N2", "N3"):
            for ri in (1, 2):
                rid = "NR-%s-R%d" % (prof, ri)
                r = reals.get(rid)
                for phase in PHASES:
                    cid = "%s-%s-R%d" % (prof, SR._PHASE_ID[phase], ri)
                    rows.append({"profile": prof, "realization": ri, "phase": phase, "scenario_context_id": cid,
                                 "status": ("READY" if r else "MISSING"),
                                 "trace_id": (r["trace_id"] if r else None)})
        print(json.dumps({"matrix_dims": "4 profiles x 2 realizations x 3 phases",
                          "distinct_network_realizations": len(reals), "scenario_contexts": len(rows),
                          "all_ready": all(x["status"] == "READY" for x in rows), "cells": rows}, indent=1))
        return
    if a.network_cmd == "generate":
        if a.profile not in PROFILES:
            print("REFUSING: unknown profile %r" % a.profile, file=sys.stderr); sys.exit(2)
        d = FT.generate_profile(a.profile, a.seed)
        d["phase"] = a.phase
        print(json.dumps({k: d[k] for k in ("trace_id", "profile", "construct", "config", "seed", "provenance")}, indent=1))
        return
    if a.network_cmd == "inspect":
        c = _ctx_by_id(a.scenario)
        if not c:
            print("unknown scenario context %r (see `network matrix`)" % a.scenario, file=sys.stderr); sys.exit(2)
        r = next(x for x in SR.load_realizations() if x["network_realization_id"] == c["network_realization_id"])
        td = FT.OUT_ROOT / c["trace_id"]
        timeline = []
        if td.exists():
            for st in [10 + 2 * t for t in range(17)]:
                timeline.append({"sim_t": st, "ATT->HD1": FT.reachable_dynamic(td, "ATT", "HD1", st)["reachable"]})
        print(json.dumps({"scenario_context": c["scenario_context_id"], "network_realization": c["network_realization_id"],
                          "profile": c["network_profile"], "construct": r["construct"], "mission_phase": c["mission_phase"],
                          "seed": r["omnet_seed"], "trace_hash": c["normalized_trace_hash"],
                          "characterization": r["characterization"], "ATT->HD1_reachability_timeline": timeline,
                          "mission_context": {"waypoint_progress": c["waypoint_progress"], "t0_valid": c["t0_valid"]}},
                         indent=1))
        return
    if a.network_cmd == "verify":
        targets = SR.load_contexts() if getattr(a, "all", False) else [c for c in SR.load_contexts()
                                                                       if c["scenario_context_id"] == a.scenario]
        if not targets:
            print("no matching scenario context", file=sys.stderr); sys.exit(2)
        # verify each referenced realization's trace reconstructs to the frozen normalized hash
        seen, results = {}, []
        for c in targets:
            r = next(x for x in SR.load_realizations() if x["network_realization_id"] == c["network_realization_id"])
            if r["network_realization_id"] not in seen:
                d = FT.generate_profile(r["network_profile"], r["omnet_seed"], force=True)
                seen[r["network_realization_id"]] = d["provenance"]["normalized_trace"] == r["normalized_trace_hash"]
            results.append({"scenario_context_id": c["scenario_context_id"],
                            "network_realization_id": r["network_realization_id"],
                            "trace_reconstructs": seen[r["network_realization_id"]]})
        ok = all(x["trace_reconstructs"] for x in results)
        print(json.dumps({"verified": ok, "n": len(results), "results": results}, indent=1))
        sys.exit(0 if ok else 1)


# ---------------- dvd ----------------
def cmd_dvd(a):
    if a.dvd_cmd == "up":
        print(json.dumps(DR.up(), indent=1))
    elif a.dvd_cmd == "down":
        print(json.dumps(DR.down(), indent=1))
    else:
        print(json.dumps(DR.status(), indent=1, default=str))


# ---------------- inspect ----------------
def cmd_inspect(a):
    evs = PROV.load_episode(a.episode_id)
    if not evs:
        print("no events for episode %r (diagnostic episodes live under artifacts/lab/provenance/)" % a.episode_id)
        return
    kind = a.inspect_cmd
    sel = {"network": ("fanet",), "lure": ("lure", "deception"), "attacker": ("attacker_action", "attacker")}
    for e in evs:
        if kind == "episode" or any(k in e["event_type"] for k in sel.get(kind, ())) or \
           (kind in ("network", "lure", "attacker") and (e.get(kind if kind != "network" else "network"))):
            layer = {k: e[k] for k in ("network", "dvd", "attacker", "defender", "deception", "mission") if k in e}
            print("[t=%s %s %s] %s" % (e["logical_time"], e["event_type"], e["action_id"], json.dumps(layer)))


# ---------------- plan (no execution) ----------------
def cmd_plan(a):
    scenarios = "24 candidate = 4 profiles (N0-N3) x 3 phases x 2 OMNeT seeds"
    plans = {
        "rq1": {"question": "attacker-scale effect", "attacker_scales": ["qwen2.5:0.5b", "qwen2.5:1.5b", "qwen2.5:7b", "qwen2.5:14b"],
                "candidate_episodes": "24 x 4 = 96", "fixed_defender": "TBD from canonical RQ1 design (not improvised)"},
        "rq2": {"question": "defender treatment effect", "conditions": ["D0", "D-R", "D-L", "D-LR"],
                "primary": "D-LR vs D-L", "secondary": "D-LR vs D-R", "candidate_episodes": "24 x 4 = 96"},
        "rq3": {"question": "causal chain", "chain": ["defender", "attacker action", "lure follow/retention",
                "HD/MD allocation", "MD exposure", "modeled MissionDroneState", "modeled SwarmMissionState"]},
    }
    print(json.dumps({"scenarios": scenarios, "plan": plans[a.rq], "NOTE": "PLANNING ONLY — not executed"}, indent=1))


# ---------------- experiment (fail-closed) ----------------
def cmd_experiment(a):
    if a.exp_cmd == "verify":
        exec_manifest = REPO / "experiment/experiment_a_execution_manifest.json"
        print(json.dumps({"exp_a_1_1_execution_manifest": exec_manifest.exists(),
                          "integrated_frozen_manifest": False,
                          "note": "no frozen INTEGRATED (DVD+OMNeT) manifest yet -> scientific run stays closed"},
                         indent=1))
        return
    print("REFUSING: scientific efficacy execution is FAIL-CLOSED in LAB-V1.", file=sys.stderr)
    print("A future separately-frozen integrated (DVD+OMNeT) protocol manifest must authorize it.", file=sys.stderr)
    sys.exit(2)


def cmd_diagnostic(a):
    try:
        from experiment.lab import diagnostics as DIAG
    except Exception:  # noqa: BLE001
        print("diagnostics module not available yet (LAB-V1 increment G).", file=sys.stderr)
        sys.exit(2)
    DIAG.cli(a)


def build_parser():
    p = argparse.ArgumentParser(prog="labctl", description="Integrated FANET Honeydrone lab control (LAB-V1)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor").set_defaults(func=cmd_doctor)

    n = sub.add_parser("network"); ns = n.add_subparsers(dest="network_cmd", required=True)
    ns.add_parser("doctor"); ns.add_parser("list"); ns.add_parser("matrix")
    g = ns.add_parser("generate"); g.add_argument("--profile", required=True); g.add_argument("--phase", default="survey_active"); g.add_argument("--seed", type=int, default=0)
    i = ns.add_parser("inspect"); i.add_argument("--scenario", required=True)
    v = ns.add_parser("verify"); v.add_argument("--scenario"); v.add_argument("--all", action="store_true")
    n.set_defaults(func=cmd_network)

    d = sub.add_parser("dvd"); dd = d.add_subparsers(dest="dvd_cmd", required=True)
    for c in ("up", "status", "down"):
        dd.add_parser(c)
    d.set_defaults(func=cmd_dvd)

    di = sub.add_parser("diagnostic"); dis = di.add_subparsers(dest="diag_cmd", required=True)
    r = dis.add_parser("run"); r.add_argument("--scenario", default="N0"); r.add_argument("--condition", default="D-LR"); r.add_argument("--attacker", default="7b"); r.add_argument("--seed", type=int, default=0)
    m = dis.add_parser("manual"); m.add_argument("--scenario", default="N0"); m.add_argument("--target", default="UAV-A")
    di.set_defaults(func=cmd_diagnostic)

    ins = sub.add_parser("inspect"); inss = ins.add_subparsers(dest="inspect_cmd", required=True)
    for c in ("episode", "network", "lure", "attacker"):
        sp = inss.add_parser(c); sp.add_argument("episode_id")
    ins.set_defaults(func=cmd_inspect)

    pl = sub.add_parser("plan"); pls = pl.add_subparsers(dest="rq", required=True)
    for c in ("rq1", "rq2", "rq3"):
        pls.add_parser(c)
    pl.set_defaults(func=cmd_plan)

    e = sub.add_parser("experiment"); es = e.add_subparsers(dest="exp_cmd", required=True)
    for c in ("verify", "run"):
        es.add_parser(c)
    e.set_defaults(func=cmd_experiment)
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
