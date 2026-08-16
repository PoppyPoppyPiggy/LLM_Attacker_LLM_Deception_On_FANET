#!/usr/bin/env python3
"""Radio bootstrap classification. `make fanet-bootstrap`

WHAT THIS DOES AND DELIBERATELY DOES NOT DO
It decides which of five states this host is in and, when the state needs root, prints the
EXACT command the operator must run and the exact command that resumes the work. It never
loads a module, never removes one, and never asks for a password. Nothing here writes to a
sudoers file, exports a password, or retries a failed `sudo` through another path.

WHY THE STATES ARE ENUMERATED RATHER THAN "IS IT UP?"
`radios=` is a MODULE PARAMETER, so changing the count means unloading the driver — and
unloading it while phys are still inside node namespaces, or while wmediumd is modelling the
medium, tears down a live plane. "Wrong count" and "no module" therefore need different
handling, and "wrong count while the plane is running" must not be treated as either.

THE COUNT IS NODE PHYS. `mac80211_hwsim` also creates the global `hwsim0` monitor netdev. It
is a netdev, not a phy, so it never enters this count; the number here is what
`config/wireless_scenario.yaml` describes (gcs + aircraft + attacker ingress).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

import fanet_probe as fp

import yaml

SCENARIO = fp.REPO / "config/wireless_scenario.yaml"
MODULE = "mac80211_hwsim"


def scenario() -> dict:
    return yaml.safe_load(SCENARIO.read_text(encoding="utf-8"))


def required_radios(sc: dict) -> int:
    return 1 + len(sc["nodes"]) + (1 if sc.get("attacker_ingress") else 0)


def run(*argv: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


def host_phys() -> list[dict]:
    """Every 802.11 phy visible in the HOST namespace, with the driver that owns it.

    The driver matters: a physical Wi-Fi card must never be counted as a FANET radio and must
    never be touched by anything here.
    """
    base = pathlib.Path("/sys/class/ieee80211")
    out = []
    for phy in sorted(base.glob("phy*"), key=lambda p: int(p.name[3:])):
        drv = None
        dev = phy / "device/driver"
        if dev.is_symlink():
            drv = dev.resolve().name
        # Ownership is decided by the DRIVER, never by the address shape: a MAC-prefix guess
        # would be a second copy of what the scenario already fixes, and would misclassify a
        # real card whose address happened to match.
        out.append({"phy": phy.name, "driver": drv, "hwsim": drv == MODULE,
                    "mac": (phy / "macaddress").read_text().strip()
                    if (phy / "macaddress").exists() else None})
    return out


def module_state() -> dict:
    loaded = pathlib.Path(f"/sys/module/{MODULE}").exists()
    param = pathlib.Path(f"/sys/module/{MODULE}/parameters/radios")
    available = MODULE in run("sh", "-c",
                              f"modprobe -n {MODULE} 2>&1 || true").stdout or loaded
    return {"module": MODULE, "loaded": loaded,
            "param_radios": int(param.read_text().strip()) if param.exists() else None,
            "present_in_kernel": bool(available)}


def plane_running() -> dict:
    """Anything that would make an unload destructive. Every item here is a reason to refuse."""
    st = fp.REPO / "logs/wf/plane-state.json"
    names = run("bash", str(fp.REPO / "scripts/dockerw.sh"), "ps", "-a",
                "--format", "{{.Names}}").stdout.split()
    return {"plane_state_file": st.exists(),
            "wf_containers": sorted(n for n in names if n.startswith("wf-")),
            "wmediumd": run("pgrep", "-x", "wmediumd").stdout.split(),
            "olsrd": run("pgrep", "-x", "olsrd").stdout.split(),
            "capture": run("pgrep", "-x", "tcpdump").stdout.split()}


def phys_in_namespaces(host_count: int, want: int) -> bool:
    """Radios exist somewhere other than the host: the module is loaded, the host sees fewer
    than the scenario needs, and a plane looks alive. Reported, never assumed away."""
    return host_count < want


def classify(sc: dict) -> dict:
    want = required_radios(sc)
    mod = module_state()
    phys = host_phys()
    hwsim_phys = [p for p in phys if p["driver"] == MODULE]
    other_phys = [p for p in phys if p["driver"] != MODULE]
    live = plane_running()
    busy = bool(live["wf_containers"] or live["wmediumd"] or live["olsrd"]
                or live["plane_state_file"] or live["capture"])

    if not mod["loaded"]:
        state = "MODULE_ABSENT"
    elif len(hwsim_phys) == want and not busy:
        state = "READY"
    elif len(hwsim_phys) == want:
        state = "READY_PLANE_ACTIVE"
    elif busy or phys_in_namespaces(len(hwsim_phys), want):
        state = "PARTIAL_PLANE_OR_PHYS_IN_NAMESPACES"
    else:
        state = "WRONG_RADIO_COUNT"

    unload_safe = (not busy and state in ("WRONG_RADIO_COUNT", "READY"))
    return {"ts": fp.now_iso(), "scenario": sc["name"], "required_node_radios": want,
            "module": mod, "host_phys": phys, "hwsim_phys": [p["phy"] for p in hwsim_phys],
            "non_hwsim_phys": [{"phy": p["phy"], "driver": p["driver"]} for p in other_phys],
            "live": live, "plane_busy": busy, "state": state,
            "unload_is_safe_now": unload_safe,
            "unload_preconditions": {
                "fanet_down": not live["plane_state_file"],
                "no_wf_containers": not live["wf_containers"],
                "wmediumd_stopped": not live["wmediumd"],
                "olsrd_stopped": not live["olsrd"],
                "captures_stopped": not live["capture"]}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    sc = scenario()
    c = classify(sc)
    want = c["required_node_radios"]

    if args.json:
        print(json.dumps(c, indent=2))
    else:
        print(f"FANET radio bootstrap   scenario={c['scenario']}  required node radios={want}")
        print(f"  module {MODULE}: loaded={c['module']['loaded']} "
              f"param_radios={c['module']['param_radios']}")
        print(f"  hwsim phys in host namespace: {c['hwsim_phys'] or 'none'}")
        if c["non_hwsim_phys"]:
            print(f"  OTHER phys present (never touched by this project): {c['non_hwsim_phys']}")
        print(f"  plane busy: {c['plane_busy']}  "
              f"(wf containers={len(c['live']['wf_containers'])} "
              f"wmediumd={len(c['live']['wmediumd'])} olsrd={len(c['live']['olsrd'])} "
              f"capture={len(c['live']['capture'])} state_file={c['live']['plane_state_file']})")
        print(f"  STATE = {c['state']}")

    operator, resume = [], "make fanet-bootstrap && make fanet-recover RUN_ID=<id> PROFILE=static-2hop"
    if c["state"] == "MODULE_ABSENT":
        operator = [f"sudo modprobe {MODULE} radios={want}"]
    elif c["state"] == "WRONG_RADIO_COUNT":
        if c["unload_is_safe_now"]:
            operator = [f"sudo modprobe -r {MODULE} && sudo modprobe {MODULE} radios={want}"]
        else:
            operator = ["REFUSED: the radio count is wrong but an unload is not safe right "
                        "now. Run `make fanet-down RUN_ID=<id>` first; see preconditions."]
    elif c["state"] == "PARTIAL_PLANE_OR_PHYS_IN_NAMESPACES":
        operator = ["REFUSED: radios are missing from the host namespace while a plane looks "
                    "alive. Take the plane down (`make fanet-down RUN_ID=<id>`) so the phys "
                    "come back, then re-run this target. An unload here would tear down a "
                    "live medium."]

    if operator:
        print("\n  OPERATOR (root required; this program will not attempt it):")
        for a in operator:
            print(f"    {a}")
        print(f"\n  what it does: loads the {MODULE} driver with {want} virtual radios. It "
              f"creates {want} phys plus the global hwsim0 monitor netdev (not counted).")
        print("  physical Wi-Fi interfaces are NOT affected: this driver creates its own "
              "phys and nothing here touches another driver's device.")
        print(f"  after it runs, confirm:  iw dev | grep -c '^phy#'   ->   {want}")
        print(f"  then resume with:        {resume}")

    ready = c["state"] in ("READY", "READY_PLANE_ACTIVE")
    import fanet_evidence as fev
    d = fev.stage_from_env()
    fev.record(d, command=[sys.executable, __file__], rc=0 if ready else 1,
               stdout=json.dumps(c, indent=2))
    fev.ev.write_json(d, "bootstrap.json", c)
    fev.ev.write_json(d, "operator_actions.json",
                      {"actions": operator, "resume": resume,
                       "install": "ops/hwsim/README.md",
                       "note": "root is required for these and this program does not attempt "
                               "them; nothing here writes to /etc"})
    fev.write_verdict(
        d, run_id=fev.os.environ["WF_RUN_ID"],
        profile=fev.os.environ.get("WF_PROFILE", "static-2hop"),
        verdicts={"RADIO_BOOTSTRAP_VERDICT": {
            "state": "PASS" if ready else "BLOCKED",
            "value": f"{c['state']} present={len(c['hwsim_phys'])}/{want}",
            "evidence": str(d / "bootstrap.json")}},
        started_at=c["ts"],
        blocker=None if ready else (operator[0] if operator else c["state"]))
    fev.seal(d)
    print(f"\nVERIFY target=fanet-bootstrap ts={c['ts']}")
    print(f"  required_node_radios={want} present={len(c['hwsim_phys'])} state={c['state']}")
    print(f"EVIDENCE={d}")
    print(f"RESULT=FANET-BOOTSTRAP:{'READY' if ready else c['state']}")
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main())
