#!/usr/bin/env python3
"""§4 — which virtual radio is which logical node, decided the same way after every reboot.

WHAT WAS WRONG
`wf_plane.py` paired nodes with radios by `zip(order, host_phys())`, and `host_phys()` listed
every phy in `/sys/class/ieee80211` sorted by the number in its NAME. Two things follow, and
both are silent:

  * `phy0`, `phy3` are enumeration artefacts. They are handed out in the order the kernel
    happened to register devices; a reboot, a different module load order, or a USB adapter
    appearing first can renumber them. The logical node behind `phy3` is then a different
    aircraft than it was yesterday, with a different IP and a different MAC, and nothing says so.
  * a PHYSICAL Wi-Fi card is a phy too. Nothing filtered by driver, so on a host with real
    wireless hardware the first card in the list would have been picked up as a FANET radio,
    had its MAC rewritten, been switched to IBSS and moved into a container namespace.

WHAT DECIDES INSTEAD
Only phys whose driver symlink is `mac80211_hwsim` are candidates — ownership is a fact about
the driver, never about the name or the address shape. They are then ordered by a stable
identity, in this priority:

  1. the hwsim radio index exported by sysfs, when the kernel exports it
  2. the permanent MAC, which hwsim assigns as 02:00:00:00:<n>:00 per radio and which therefore
     reproduces the creation order without depending on device registration order
  3. nothing else — if neither is available for EVERY candidate, this refuses rather than
     falling back to the name, because a partial ordering is the failure it exists to prevent.

Logical nodes come from `config/wireless_scenario.yaml` in its own declared order, so the
mapping is a function of two files and no runtime accident.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import fanet_evidence as fev
import yaml

REPO = fev.REPO
SCENARIO = REPO / "config/wireless_scenario.yaml"
HWSIM = "mac80211_hwsim"


class AmbiguousRadios(RuntimeError):
    """The candidate radios carry no identity that is stable across reboots."""


def scenario(path: pathlib.Path | None = None) -> dict:
    return yaml.safe_load((path or SCENARIO).read_text(encoding="utf-8"))


def logical_order(sc: dict) -> list[str]:
    """gcs, then the aircraft in declared order, then the ingress. The ingress is LAST and is
    not a swarm member; keeping it at a fixed end means adding an aircraft never renumbers it."""
    return ["gcs"] + list(sc["nodes"]) + (["att"] if sc.get("attacker_ingress") else [])


def hwsim_radios(phys: list[dict]) -> list[dict]:
    return [p for p in phys if p.get("driver") == HWSIM]


def deterministic_order(radios: list[dict]) -> list[dict]:
    """Sort by a reboot-stable identity, or refuse."""
    if not radios:
        return []
    if all(r.get("hwsim_index") is not None for r in radios):
        return sorted(radios, key=lambda r: r["hwsim_index"])
    if all(r.get("mac") for r in radios):
        return sorted(radios, key=lambda r: r["mac"])
    raise AmbiguousRadios(
        "these hwsim radios expose neither a hwsim index nor a permanent MAC for every "
        f"member: {radios}. Ordering them by phy name would make the node mapping depend on "
        "device registration order, which is exactly what this function exists to remove.")


def build_mapping(sc: dict, phys: list[dict]) -> dict:
    """The whole assignment, plus enough context to check it afterwards."""
    nodes = logical_order(sc)
    cands = hwsim_radios(phys)
    ordered = deterministic_order(cands)
    excluded = [{"phy": p["phy"], "driver": p.get("driver")}
                for p in phys if p.get("driver") != HWSIM]
    key = ("hwsim_index" if cands and all(r.get("hwsim_index") is not None for r in cands)
           else "permanent_mac" if cands else None)
    addr = {n: (sc["gcs"]["fanet_ip"] if n == "gcs"
                else sc["attacker_ingress"]["fanet_ip"] if n == "att"
                else sc["nodes"][n]["fanet_ip"]) for n in nodes}
    enu = {n: (sc["gcs"]["enu_m"] if n == "gcs"
               else sc["attacker_ingress"]["enu_m"] if n == "att"
               else sc["nodes"][n]["enu_m"]) for n in nodes}
    pairs, leftover = {}, []
    for i, node in enumerate(nodes):
        if i < len(ordered):
            r = ordered[i]
            pairs[node] = {"phy": r["phy"], "enforced_mac": r["mac"],
                           "permanent_mac": r["mac"], "hwsim_index": r.get("hwsim_index"),
                           "fanet_ip": addr[node], "enu_m": enu[node],
                           "member_of_swarm": node != "att"}
    leftover = [r["phy"] for r in ordered[len(nodes):]]
    return {"scenario": sc["name"], "ordering_key": key,
            "required": len(nodes), "hwsim_present": len(cands),
            "excluded_non_hwsim_phys": excluded,
            "unassigned_hwsim_radios": leftover,
            "complete": len(pairs) == len(nodes),
            "nodes": pairs}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    started = fev.datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    st = fev.runtime_state()
    # ONCE THE PLANE IS UP, THE HOST NAMESPACE HAS NO RADIOS — they are inside the node
    # namespaces, which is the whole point. Enumerating `/sys/class/ieee80211` here then
    # reports "0 present" for a perfectly assigned plane. When a plane state exists it holds
    # the assignment `wf_plane.up` actually made, and that is the mapping worth recording;
    # the host enumeration is only the right source BEFORE the radios have been handed out.
    state_file = fev.ROOT / "plane-state.json"
    src = "host_namespace"
    err = None
    plane = {}
    if state_file.exists():
        try:
            plane = json.loads(state_file.read_text())
        except (json.JSONDecodeError, OSError) as e:
            err = f"plane-state.json unreadable ({e}); falling back to the host namespace"
    if plane.get("nodes"):
        src = "plane-state (radios are in the node namespaces)"
        sc = scenario()
        m = plane.get("radio_mapping") or {}
        m = {**m, "nodes": {n: {"phy": v.get("phy"), "permanent_mac": v.get("mac"),
                                "enforced_mac": v.get("mac"), "iface": v.get("iface"),
                                "hwsim_index": v.get("hwsim_index"),
                                "container": v.get("container"), "pid": v.get("pid"),
                                "fanet_ip": v.get("ip"), "enu_m": v.get("enu"),
                                "member_of_swarm": bool(v.get("member"))}
                            for n, v in plane["nodes"].items()}}
        m.setdefault("scenario", sc["name"])
        m.setdefault("ordering_key", "permanent_mac")
        m["required"] = len(logical_order(sc))
        m["hwsim_present"] = len(m["nodes"])
        m["complete"] = len(m["nodes"]) == m["required"]
        m["run_id"] = plane.get("run_id")
    else:
        try:
            m = build_mapping(scenario(), st["phys"])
        except AmbiguousRadios as e:
            m, err = {"complete": False, "error": str(e)}, str(e)
    m["mapping_source"] = src

    lines = [f"FANET radio mapping   scenario={m.get('scenario')} "
             f"key={m.get('ordering_key')}  source={m.get('mapping_source')}",
             f"  required={m.get('required')} hwsim_present={m.get('hwsim_present')} "
             f"complete={m.get('complete')}"]
    for n, v in (m.get("nodes") or {}).items():
        lines.append(f"  {n:<4} {str(v.get('phy')):<6} mac={v.get('permanent_mac')} "
                     f"iface={v.get('iface')} ip={v.get('fanet_ip')} "
                     f"enu={(v.get('enu_m') or [])[:2]} "
                     f"{'swarm' if v.get('member_of_swarm') else 'INGRESS'}")
    if m.get("excluded_non_hwsim_phys"):
        lines.append(f"  excluded (not {HWSIM}, never touched): "
                     f"{m['excluded_non_hwsim_phys']}")
    if err:
        lines.append(f"  ERROR {err}")
    body = "\n".join(lines)
    print(body if not a.json else json.dumps(m, indent=2))

    d = fev.stage_from_env()
    fev.record(d, command=[sys.executable, __file__], rc=0 if m.get("complete") else 1,
               stdout=body, stderr=err or "")
    fev.ev.write_json(d, "radio_mapping.json", m)
    fev.write_verdict(
        d, run_id=fev.os.environ["WF_RUN_ID"],
        profile=fev.os.environ.get("WF_PROFILE", "static-2hop"),
        verdicts={"NODE_MAPPING_VERDICT": {
            "state": "PASS" if m.get("complete") else "BLOCKED",
            "value": m.get("ordering_key"),
            "evidence": str(d / "radio_mapping.json")}},
        started_at=started, state=st,
        blocker=None if m.get("complete") else
        f"{m.get('hwsim_present')} hwsim radios present, {m.get('required')} required")
    fev.seal(d)
    print(f"\nVERIFY target=fanet-radio-map ts={st['ts']}")
    print(f"  required={m.get('required')} present={m.get('hwsim_present')} "
          f"key={m.get('ordering_key')}")
    print(f"EVIDENCE={d}")
    print(f"RESULT=FANET-RADIO-MAP:{'PASS' if m.get('complete') else 'BLOCKED'}")
    return 0 if m.get("complete") else 1


if __name__ == "__main__":
    sys.exit(main())
