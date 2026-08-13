#!/usr/bin/env python3
"""FANET-OMNET — what the OMNeT++ model defines, and whether it is coupled to DVD.
`make fanet-omnet`

TWO QUESTIONS, ANSWERED SEPARATELY, BECAUSE THEY FAIL SEPARATELY

  (1) Is there a model, and can it RUN on this host?
      A checked-in .ned/.ini is a description of a simulation, not a simulation. This script
      reads the model for its nodes, links, routing protocol and mobility, and then tries the
      project's own preflight (`scripts/build.sh`) to see whether the toolchain that would
      execute it exists here. Those two answers are reported apart: "the model defines a
      7-node AODV mesh" and "this host can produce a number from it" are different claims and
      only the second one licenses a result.

  (2) Are the simulation and the real DVD packet path the SAME path, or two runs?
      This is the claim that matters for the paper, and it is the easiest to overstate. A
      coupling exists only if real MAVLink frames physically traverse the simulated mesh. The
      model ships an emulation config that describes exactly that (ExtLowerEthernetInterface
      on the AODV gateways, veths moved into the container namespaces). The test is whether
      the pieces that config depends on are present AND running, not whether the config
      describes them.

WHAT THIS SCRIPT WILL NOT DO
Install a toolchain, fabricate PDR/route-change numbers from the .ini, or read a retired
artifact and present it as this host's measurement. If the simulator cannot run here, the
network-condition metrics are NOT_MEASURED and the coupling claim is NOT_IMPLEMENTED — both
of which are findings, not gaps to be filled in with something plausible.
"""
from __future__ import annotations

import argparse
import os
import pathlib
import re
import subprocess
import sys

import fanet_probe as fp

from honeydrone import environment as env

OMNET = fp.REPO / "simulators/omnetpp/fanet"
NED = OMNET / "ned/FanetT3Network.ned"
INI = OMNET / "omnetpp.ini"
EMU = OMNET / "emulation.ini"
POSITIONS = OMNET / "configs/node_positions.csv"

# Named in emulation.ini as the script that moves the container-side veth into the endpoint's
# network namespace. Without it the two edges are never joined to the simulated mesh.
WIRE_SCRIPT = "fanet_emu_wire.sh"


def read_positions() -> list[dict]:
    if not POSITIONS.exists():
        return []
    rows = []
    lines = POSITIONS.read_text().strip().splitlines()
    head = lines[0].split(",")
    for line in lines[1:]:
        rows.append(dict(zip(head, line.split(","))))
    return rows


def adjacency(rows: list[dict], rng_m: float) -> dict[str, list[str]]:
    """Links are not written down in this model — they emerge from position + range.

    So the link set has to be computed the way the simulator computes it (unit-disk), or the
    report would be describing edges nobody configured. Reported as the model's INTENT; only a
    run can show what AODV actually does with them.
    """
    out: dict[str, list[str]] = {}
    for a in rows:
        peers = []
        for b in rows:
            if a["node_id"] == b["node_id"]:
                continue
            d = sum((float(a[k]) - float(b[k])) ** 2 for k in ("x", "y", "z")) ** 0.5
            if d <= rng_m:
                peers.append(b["node_id"])
        out[a["node_id"]] = sorted(peers)
    return out


def ini_value(text: str, key: str, default: str = "") -> str:
    m = re.search(rf"^\s*{re.escape(key)}\s*=\s*(.+?)\s*(?:#.*)?$", text, re.M)
    return m.group(1) if m else default


def toolchain() -> dict:
    """A-22 (T). Ask the one resolver; never name a path here.

    This function used to default to `/home/user/omnetpp-6.0.3` and `/home/user/inet4.5` — the
    same retired WSL2 paths the shell scripts carried, in a fourth copy. The resolver reports
    every source it tried, so a missing toolchain is a finding with a remedy rather than a
    stack of `False`s.
    """
    found = env.find_omnetpp()
    r = subprocess.run(["bash", str(OMNET / "scripts/build.sh")],
                       capture_output=True, text=True, timeout=180, cwd=str(OMNET))
    return {"state": found["state"], "root": found.get("root"),
            "via": found.get("via"), "version": found.get("version"),
            "inet": found.get("inet"), "tried": found.get("tried"),
            "remedy": found.get("remedy"),
            "preflight_rc": r.returncode,
            "preflight_out": (r.stdout + r.stderr).strip()[:400]}


def coupling() -> dict:
    """Is the emulation path present, wired and running — or only described?"""
    emu_text = EMU.read_text() if EMU.exists() else ""
    # A-22 (A-4). ACTIVE TREE ONLY. Globbing the whole repository walked `archive/` and
    # reported retired scripts as if they were part of the answer — reading the archive to
    # decide something is a dependency on it, just a quieter one. What matters is whether the
    # active tree can wire the emulation, and it cannot.
    active = [fp.REPO / d for d in ("scripts", "src", "config", "simulators", "dvd")]
    wire = sorted(str(p.relative_to(fp.REPO)) for d in active if d.is_dir()
                  for p in d.rglob(WIRE_SCRIPT))
    siblings = sorted(str(p.relative_to(fp.REPO)) for d in active if d.is_dir()
                      for p in d.rglob("fanet_emu_*.sh"))
    veths = subprocess.run(["bash", "-lc", "ip -o link show | grep -c femu- || true"],
                           capture_output=True, text=True).stdout.strip()
    return {"emulation_config_present": EMU.exists(),
            "emulation_configs": re.findall(r"^\[Config (.+?)\]", emu_text, re.M),
            "external_interface_type": "ExtLowerEthernetInterface"
                                       if "ExtLowerEthernetInterface" in emu_text else None,
            "wire_script_referenced": WIRE_SCRIPT,
            "wire_script_found_at": wire,
            "sibling_emu_scripts_in_active_tree": siblings,
            "femu_veth_pairs_on_host": int(veths or 0)}


def main() -> int:
    argparse.ArgumentParser().parse_args()
    ts, st = fp.now_iso(), fp.stamp()
    print(f"FANET-OMNET  ts={ts}  model={OMNET.relative_to(fp.REPO)}")

    ini = INI.read_text() if INI.exists() else ""
    rng = float((ini_value(ini, "**.wlan[*].radio.transmitter.communicationRange", "0m")
                 ).rstrip("m") or 0)
    rows = read_positions()
    adj = adjacency(rows, rng) if rows and rng else {}

    print(f"\n[1] model definition  (source only — nothing has been executed)")
    print(f"  network={ini_value(ini, 'network')}  mobility="
          f"{ini_value(ini, '*.*.mobility.typename')}  range={rng}m  "
          f"repeat={ini_value(ini, 'repeat')}  sim-time-limit={ini_value(ini, 'sim-time-limit')}")
    print(f"  routing: {'AODV' if 'Aodv' in (NED.read_text() if NED.exists() else '') else '?'}"
          f"  nodes={len(rows)}")
    for r in rows:
        print(f"    {r['node_id']:<4} ip={r['fanet_ip']:<12} sysid={r['mavlink_sysid'] or '-':<4} "
              f"pos=({r['x']},{r['y']},{r['z']})  neighbours={adj.get(r['node_id'], [])}")

    print(f"\n[2] can it run here?  (discovery: OMNETPP_ROOT -> PATH -> config/toolchain.yaml)")
    tc = toolchain()
    print(f"  state={tc['state']} root={tc['root']} via={tc.get('via')} "
          f"version={tc.get('version')} inet={tc.get('inet')}")
    for t in tc.get("tried") or []:
        print(f"    tried {t['source']}: value={t['value']} usable={t['usable']}")
    if tc.get("remedy"):
        print(f"  remedy: {tc['remedy']}")
    print(f"  preflight rc={tc['preflight_rc']}: "
          f"{tc['preflight_out'].splitlines()[0] if tc['preflight_out'] else ''}")
    runnable = tc["state"] == "FOUND" and tc["preflight_rc"] == 0

    print(f"\n[3] coupling to the DVD packet path")
    cp = coupling()
    print(f"  emulation config present={cp['emulation_config_present']} "
          f"configs={cp['emulation_configs']}")
    print(f"  external interface={cp['external_interface_type']}")
    print(f"  wiring script {WIRE_SCRIPT}: "
          f"{cp['wire_script_found_at'] or 'NOT PRESENT ANYWHERE IN THE TREE'}")
    print(f"  sibling emulation scripts in the active tree: "
          f"{cp['sibling_emu_scripts_in_active_tree'] or 'none'}")
    print(f"  femu-* veth pairs on this host: {cp['femu_veth_pairs_on_host']}")
    coupled = (runnable and cp["femu_veth_pairs_on_host"] > 0
               and bool(cp["wire_script_found_at"]))

    # --- verdicts ---------------------------------------------------------------------------
    model_state = "PRESENT" if rows and ini else "MISSING"
    run_state = "RUNNABLE" if runnable else "NOT_IMPLEMENTED"
    metrics_state = "NOT_MEASURED"      # PDR / route change / link break / recovery
    coupling_state = "COUPLED" if coupled else "NOT_IMPLEMENTED"

    ev = fp.write_evidence(f"fanet-omnet-{st}", {
        "ts": ts, "unit": "FANET-OMNET", "model": {"nodes": rows, "adjacency": adj,
                                                   "communication_range_m": rng,
                                                   "network": ini_value(ini, "network"),
                                                   "mobility": ini_value(
                                                       ini, "*.*.mobility.typename")},
        "toolchain": tc, "coupling": cp,
        "verdicts": {"model": model_state, "execution": run_state,
                     "network_condition_metrics": metrics_state, "coupling": coupling_state}})

    print(f"\nVERIFY target=fanet-omnet ts={ts}")
    print(f"  model definition        {model_state}   (nodes, links, AODV, static mobility)")
    print(f"  execution on this host  {run_state}")
    print(f"  PDR / route change / link break / recovery   {metrics_state}"
          f"   — no run, so no number")
    print(f"  coupling to DVD packets {coupling_state}")
    if coupling_state != "COUPLED":
        print("  => Do NOT claim that attack packets traversed an OMNeT++ path. The correct "
              "statement this host supports is: a FANET topology and routing model is DEFINED "
              "in OMNeT++/INET source, and it was not executed.")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)}")
    print(f"RESULT=FANET-OMNET:{run_state} coupling={coupling_state}")
    return 0 if runnable and coupled else 1


if __name__ == "__main__":
    sys.exit(main())
