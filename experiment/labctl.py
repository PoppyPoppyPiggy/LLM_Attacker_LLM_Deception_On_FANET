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

# Network profiles (§12). N0 executable via the validated N1-1 model; N1-N3 registered candidates whose OMNeT
# impairment/partition configs are pending (not faked) — see docs/LAB_V1_..._ARCHITECTURE.md.
PROFILES = {
    "N0": {"config": "T3-M0-AODV", "status": "available", "desc": "nominal (static T3, links available)"},
    "N1": {"config": None, "status": "candidate_pending_omnet_config", "desc": "intermittent degradation"},
    "N2": {"config": None, "status": "candidate_pending_omnet_config", "desc": "route churn / temporary loss"},
    "N3": {"config": None, "status": "candidate_pending_omnet_config", "desc": "partition / recovery"},
}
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
def cmd_network(a):
    if a.network_cmd == "doctor":
        opp = shutil.which("opp_run")
        lib = (FT.INET_ROOT / "src/libINET.so").exists() or (FT.INET_ROOT / "out/clang-release/src/libINET.so").exists()
        print(json.dumps({"opp_run": opp, "inet_lib": lib, "ready": bool(opp and lib)}, indent=1))
        sys.exit(0 if (opp and lib) else 1)
    if a.network_cmd == "list":
        print(json.dumps({"profiles": PROFILES, "phases": list(PHASES),
                          "note": "N0 executable; N1-N3 candidate (OMNeT impairment configs pending)"}, indent=1))
        return
    if a.network_cmd == "generate":
        prof = PROFILES.get(a.profile)
        if not prof or prof["config"] is None:
            print("REFUSING: profile %r has no registered OMNeT config yet (candidate; not faked)." % a.profile,
                  file=sys.stderr)
            sys.exit(2)
        d = FT.generate(prof["config"], a.seed)
        d["profile"], d["phase"] = a.profile, a.phase
        print(json.dumps({k: d[k] for k in ("trace_id", "config", "seed", "profile", "phase", "provenance")}, indent=1))
        return
    if a.network_cmd in ("inspect", "verify"):
        # scenario == trace_id or config; recompute/compare
        cfg = PROFILES.get("N0")["config"]
        d = FT.generate(cfg, a.seed if hasattr(a, "seed") and a.seed is not None else 0)
        if a.network_cmd == "inspect":
            print(json.dumps({"trace_id": d["trace_id"], "provenance": d["provenance"],
                              "reach_ATT_HD1": FT.reachable(d["trace_dir"], "ATT", "HD1"),
                              "reach_ATT_GCS": FT.reachable(d["trace_dir"], "ATT", "GCS")}, indent=1))
        else:
            h1 = d["provenance"]["normalized_trace"]
            d2 = FT.generate(cfg, 0, force=True)
            print(json.dumps({"trace_id": d["trace_id"], "reproducible": h1 == d2["provenance"]["normalized_trace"],
                              "normalized_trace_hash": h1}, indent=1))
        return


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
    ns.add_parser("doctor"); ns.add_parser("list")
    g = ns.add_parser("generate"); g.add_argument("--profile", required=True); g.add_argument("--phase", default="survey_active"); g.add_argument("--seed", type=int, default=0)
    i = ns.add_parser("inspect"); i.add_argument("--scenario"); i.add_argument("--seed", type=int, default=0)
    v = ns.add_parser("verify"); v.add_argument("--scenario"); v.add_argument("--seed", type=int, default=0)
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
