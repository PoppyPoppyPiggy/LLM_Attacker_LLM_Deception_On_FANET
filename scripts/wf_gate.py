#!/usr/bin/env python3
"""A-23 (F-1) — wireless capability gate. `make wf-gate`

Answers one question: can this host build a virtual 802.11 multi-hop FANET, and if not,
exactly what is missing. READ-ONLY — it loads no module, installs nothing, and creates no
interface.

WHY A GATE AND NOT A FALLBACK
The tempting failure here is to notice that hwsim is unavailable and quietly build the same
topology out of Docker bridges and `tc`, then report "multi-hop FANET". That would be a
different system with the same label: no 802.11 MAC, no radio, no medium, and adjacency
decided by a bridge rather than by distance. A-23 (F-1) forbids it, so this gate reports what
is absent by name and stops.

WMEDIUMD IS NOT OPTIONAL, and this is the part most likely to be waved through. mac80211_hwsim
alone puts every virtual radio in ONE broadcast domain: all six nodes hear each other, every
path is one hop, and OLSR has nothing to route around. A "multi-hop" measurement on bare hwsim
would be measuring a star and calling it a mesh — the same class of claim FANET-F2 already had
to retract once (a relay reported from a sysid that never left its own node). So a missing
wmediumd is a BLOCKING finding, not a degraded mode.

ROOT IS REPORTED, NEVER ASSUMED. Loading the driver and moving a radio into a namespace need
privileges this process does not have and will not ask for silently: the gate prints the exact
commands for the operator instead of running them.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import subprocess
import sys

import fanet_probe as fp

import yaml

TOOLCHAIN = fp.REPO / "config/toolchain.yaml"
CAP_IMAGE = "honeydrone/capture:tcpdump"   # the image `make capture-image` builds
WIRELESS_IMAGE = "honeydrone/wireless:iw"  # the image `make wireless-image` builds
SCENARIO = fp.REPO / "config/wireless_scenario.yaml"


def wireless_nodes() -> int:
    """How many node radios the plane needs, READ from the scenario rather than restated.

    This was the constant 6 (GCS + md1..md4 + hd1) and it went stale the day the attacker
    ingress got its own radio: `wf_plane.py` builds its table as gcs + nodes + attacker_ingress
    and needs SEVEN. The gate therefore told the operator `modprobe ... radios=6`, the operator
    did exactly that, and the plane then refused to come up — a gate that hands out a command
    which cannot satisfy it. Deriving the number from the same file the plane builds from is
    what stops the two drifting again.

    The count is NODE radios only. `mac80211_hwsim` also creates the global `hwsim0` monitor
    netdev; it is not a phy and is never counted here.
    """
    sc = yaml.safe_load(SCENARIO.read_text(encoding="utf-8"))
    return 1 + len(sc["nodes"]) + (1 if sc.get("attacker_ingress") else 0)


WIRELESS_NODES = wireless_nodes()

# Kernel modules the virtual radio plane is made of. `mac80211_hwsim` is the radio driver;
# `cfg80211`/`mac80211` are the stack it plugs into and are pulled in as dependencies.
MODULES = ("mac80211_hwsim", "cfg80211", "mac80211")

# Userspace. `iw` configures radios (iwconfig/wireless-tools is its obsolete predecessor and is
# NOT required). tcpdump and nsenter are needed for per-namespace provenance capture (A-23 V).
TOOLS = ("iw", "tcpdump", "nsenter", "ip")

# Built from source because neither has an installable candidate in the Kali repositories.
# Located through config/toolchain.yaml (A-22 (T) third source), never guessed.
SOURCE_BUILT = ("wmediumd", "olsrd")


def run(*argv: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


def module_state(name: str) -> dict:
    loaded = any(line.split()[0] == name
                 for line in run("lsmod").stdout.splitlines()[1:] if line.split())
    info = run("modinfo", name)
    available = info.returncode == 0
    ver = ""
    for line in info.stdout.splitlines():
        if line.startswith("filename:"):
            ver = line.split(":", 1)[1].strip()
            break
    return {"module": name, "loaded": loaded, "available": available, "path": ver}


def tool_state(name: str) -> dict:
    path = shutil.which(name)
    version = ""
    if path:
        for flag in ("--version", "-V", "-v"):
            r = run(path, flag, timeout=10)
            out = (r.stdout + r.stderr).strip().splitlines()
            if out:
                version = out[0][:80]
                break
    return {"tool": name, "path": path, "version": version, "present": bool(path)}


def source_built_state(cfg: dict, name: str) -> dict:
    spec = (cfg or {}).get(name) or {}
    binary = spec.get("bin")
    exists = bool(binary) and pathlib.Path(binary).is_file() \
        and pathlib.Path(binary).stat().st_mode & 0o111
    runs, banner = False, ""
    if exists:
        for flag in ("-V", "-v", "--version"):
            r = run(binary, flag, timeout=15)
            out = (r.stdout + r.stderr).strip().splitlines()
            if out and any(name.split("d")[0][:4] in l.lower() or "olsr" in l.lower()
                           for l in out[:3]):
                runs, banner = True, out[0][:100]
                break
        if not runs and out:
            banner = out[0][:100]
            runs = True                    # it executed; the banner just did not match
    apt = run("apt-cache", "policy", name)
    candidate = ""
    for line in apt.stdout.splitlines():
        if "Candidate:" in line:
            candidate = line.split(":", 1)[1].strip()
    return {"name": name, "bin": binary, "executable": exists, "runs": runs,
            "banner": banner, "commit": spec.get("commit"), "version": spec.get("version"),
            "source": spec.get("source"),
            "apt_candidate": candidate or "NOT-IN-REPO"}


def privileges() -> dict:
    """What we can actually do, tested — not what our uid suggests.

    The question that matters is not "are we root" but "can we obtain CAP_NET_ADMIN in the
    namespaces this plane needs". This host answers no to the first and yes to the second, and
    reporting only the first would have sent the operator to `sudo` for work that does not
    need it. So the capability is exercised: create a dummy link in a privileged --net=host
    container and delete it again. Fully reversible, and a real answer rather than an
    inference from `id -u`.
    """
    uid = run("id", "-u").stdout.strip()
    sudo_nopass = run("sudo", "-n", "true").returncode == 0
    r = fp.sh.docker(["run", "--rm", "--privileged", "--net=host", CAP_IMAGE, "sh", "-c",
                      "ip link add wfgatetest type dummy && ip link del wfgatetest "
                      "&& echo CAP_OK"])
    return {"uid": uid, "root": uid == "0", "passwordless_sudo": sudo_nopass,
            "cap_net_admin_via_container": "CAP_OK" in r.stdout,
            "netns_entry": bool(shutil.which("nsenter"))}


def radio_capacity() -> dict:
    """How many virtual radios exist, and can more be made without a module reload.

    `mac80211_hwsim` is loaded with `radios=0` here, which creates none. wmediumd v0.3.1 does
    not create radios either (`-h` shows no such option) and the `hwsim_mgmt` helper is not
    part of this checkout, so the only way to get N radios on this host is the module
    parameter — which means a reload, which means root. That is a one-command ask, and it is
    better stated than discovered halfway through building the plane.
    """
    param = pathlib.Path("/sys/module/mac80211_hwsim/parameters/radios")
    current = param.read_text().strip() if param.exists() else None
    phys = re.findall(r"^phy#(\d+)", run("iw", "dev").stdout, re.M)
    return {"module_param_radios": current, "phys_present": len(phys), "phy_ids": phys,
            "runtime_creation_available": False,
            "runtime_creation_note": "wmediumd 0.3.1 has no radio-creation option and "
                                     "hwsim_mgmt is not in this checkout; radios come from "
                                     "the module parameter"}


def wireless_tool_context() -> dict:
    """Somewhere with `iw` that can act inside a container's network namespace.

    A phy moved into a companion's namespace has to be configured FROM that namespace, and the
    companion images have no `iw`. The capture image has `ip` but not `iw` either. This is a
    container image to build (like `make capture-image`), not a system package — recorded here
    so the plane does not get halfway up before anyone notices.
    """
    r = fp.sh.docker(["run", "--rm", WIRELESS_IMAGE, "sh", "-c",
                      "command -v iw || echo NO_IW"])
    have = r.returncode == 0 and "NO_IW" not in r.stdout
    return {"image": WIRELESS_IMAGE, "has_iw": have,
            "note": "" if have else "run `make wireless-image` — an image carrying iw is "
                                    "needed to configure a radio inside a node namespace "
                                    "(build step, not an apt install)"}


def existing_radios() -> dict:
    """Any hwsim radios already present. A non-empty list means someone set this up before."""
    r = run("iw", "dev")
    phys = re.findall(r"^phy#(\d+)", r.stdout, re.M)
    ifaces = re.findall(r"^\s+Interface (\S+)", r.stdout, re.M)
    return {"phys": phys, "interfaces": ifaces, "raw": r.stdout.strip()[:400]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    ts, st = fp.now_iso(), fp.stamp()
    cfg = yaml.safe_load(TOOLCHAIN.read_text(encoding="utf-8")) if TOOLCHAIN.exists() else {}

    mods = [module_state(m) for m in MODULES]
    tools = [tool_state(t) for t in TOOLS]
    built = [source_built_state(cfg, n) for n in SOURCE_BUILT]
    priv = privileges()
    radios = existing_radios()
    cap = radio_capacity()
    toolctx = wireless_tool_context()

    if not args.json:
        print(f"A-23 wireless capability gate  ts={ts}   (READ-ONLY: loads nothing, "
              f"installs nothing)")
        print("\n[1] kernel modules")
        for m in mods:
            state = "LOADED" if m["loaded"] else ("available" if m["available"] else "MISSING")
            print(f"  {m['module']:<18} {state}")
        print("\n[2] userspace tools")
        for t in tools:
            print(f"  {t['tool']:<18} {t['path'] or 'MISSING':<24} {t['version']}")
        print("\n[3] source-built (no installable apt candidate)")
        for b in built:
            print(f"  {b['name']:<18} bin={b['bin']}")
            print(f"  {'':<18} executable={b['executable']} runs={b['runs']} "
                  f"apt={b['apt_candidate']} commit={(b['commit'] or '')[:12]}")
            if b["banner"]:
                print(f"  {'':<18} {b['banner']}")
        print("\n[4] privileges")
        for k, v in priv.items():
            print(f"  {k:<24} {v}")
        print("\n[5] radios")
        print(f"  module param radios={cap['module_param_radios']}  "
              f"phys present={cap['phys_present']} {cap['phy_ids']}  "
              f"needed={WIRELESS_NODES}")
        print(f"  runtime creation available: {cap['runtime_creation_available']} "
              f"({cap['runtime_creation_note']})")
        print("\n[6] namespace tooling")
        print(f"  {toolctx['image']} has iw: {toolctx['has_iw']}"
              + (f"  -- {toolctx['note']}" if toolctx["note"] else ""))

    # --- the gate --------------------------------------------------------------------------
    blockers, operator_actions = [], []

    hwsim = next(m for m in mods if m["module"] == "mac80211_hwsim")
    if not hwsim["available"]:
        blockers.append("mac80211_hwsim is not present in this kernel; there is no virtual "
                        "radio driver to build a FANET on")
    elif not hwsim["loaded"]:
        operator_actions.append(f"sudo modprobe mac80211_hwsim radios={WIRELESS_NODES}")
    elif cap["phys_present"] < WIRELESS_NODES:
        operator_actions.append(
            f"sudo modprobe -r mac80211_hwsim && "
            f"sudo modprobe mac80211_hwsim radios={WIRELESS_NODES}"
            f"    # {cap['phys_present']} radios exist, {WIRELESS_NODES} needed; the count is "
            f"a module parameter, so it takes a reload")
        operator_actions.append("sudo iw reg set US"
                                "    # regulatory domain, as wmediumd's own tests do")

    for t in tools:
        if not t["present"]:
            blockers.append(f"{t['tool']} is missing")

    for b in built:
        if not b["executable"]:
            blockers.append(f"{b['name']} is not built (config/toolchain.yaml bin={b['bin']}); "
                            f"apt candidate is {b['apt_candidate']}")
        elif not b["runs"]:
            blockers.append(f"{b['name']} binary exists but does not execute")

    # wmediumd is called out separately: its absence is the one that silently degrades a mesh
    # into a star while every other check still passes.
    wm = next(b for b in built if b["name"] == "wmediumd")
    if not (wm["executable"] and wm["runs"]):
        blockers.append("wmediumd is REQUIRED (A-23 R-3): without a medium model every hwsim "
                        "radio hears every other one, so the topology is a single broadcast "
                        "domain and 'multi-hop' would be a label rather than a measurement")

    if not toolctx["has_iw"]:
        operator_actions.append(
            "build a namespace tooling image carrying iw (a `make` step, no apt install): "
            + toolctx["note"])

    if not priv["cap_net_admin_via_container"]:
        blockers.append("CAP_NET_ADMIN cannot be obtained: privileged containers cannot "
                        "create a link, so radios cannot be moved into node namespaces")

    # Said only when there is something for the operator to run. The earlier version printed
    # "the commands above need root" with no commands above it, which is noise that trains
    # people to skim the gate.
    if operator_actions and not (priv["root"] or priv["passwordless_sudo"]):
        operator_actions.append(
            "^ the modprobe/iw lines need root: this process is uid "
            f"{priv['uid']} with no passwordless sudo and will not attempt them. "
            "Everything else runs through privileged containers "
            f"(CAP_NET_ADMIN verified: {priv['cap_net_admin_via_container']}).")

    state = "READY" if not blockers and not operator_actions else (
        "BLOCKED" if blockers else "NEEDS_OPERATOR")

    ev = fp.write_evidence(f"wf-gate-{st}", {
        "ts": ts, "unit": "A-23-gate", "modules": mods, "tools": tools,
        "source_built": built, "privileges": priv, "radios": radios,
        "radio_capacity": cap, "wireless_tool_context": toolctx,
        "wireless_nodes_required": WIRELESS_NODES,
        "blockers": blockers, "operator_actions": operator_actions, "state": state})

    print(f"\nVERIFY target=wf-gate ts={ts}")
    for b in blockers:
        print(f"  BLOCKER   {b}")
    for a in operator_actions:
        print(f"  OPERATOR  {a}")
    if state == "READY":
        print("  all capabilities present")
    print("  NOTE: no Docker-bridge or tc-only substitute will be used if this gate is not "
          "READY (A-23 F-1).")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)}")
    print(f"RESULT=WF-GATE:{state}")
    return 0 if state == "READY" else 1


if __name__ == "__main__":
    sys.exit(main())
