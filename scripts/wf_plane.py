#!/usr/bin/env python3
"""A-23 — the virtual 802.11 multi-hop FANET data plane. `make wf-up` / `wf-status` / `wf-down`

    mac80211_hwsim radio  ->  moved into a node's netns  ->  IBSS, fixed BSSID, OFDM-only
    wmediumd (Kali host)  ->  decides who hears whom, from COORDINATES
    olsrd (sidecar/netns) ->  discovers neighbours and builds multi-hop routes

A `virtual 802.11 wireless FANET emulation`. Not physical RF, and never to be reported as one.

SEVEN RADIOS, SIX OF THEM DRONES OR THE GROUND STATION
gcs + md1..md4 + hd1 companions are the swarm. The seventh is `wf-attacker-ingress`, which is
NOT a swarm member: it is where an external attacker stands. It exists because the current
attacker vantage sits on the management L2 and can reach every companion in one wired hop,
which makes the wireless topology irrelevant to anything an attacker does. From its
coordinates its only radio neighbour is the ground station, it holds no management interface,
and it keeps ip_forward=0 with OLSR willingness 0 so it can never be chosen to relay somebody
else's traffic. No attack logic lives here.

Flight controllers stay off the radio entirely and are reached only through their own
companion — how the real airframes are wired, and what keeps the evaluator's backplane
isolation intact.

TWO FAILURES THIS CODE EXISTS TO PREVENT, BOTH MEASURED ON 2026-08-11
  * Interface MAC randomisation. A phy's permanent address is 02:00:00:00:0N:00 but
    NetworkManager gave wlan0 46:5b:9a:67:91:e3. wmediumd matches on the transmitter address,
    so a randomised interface means NO frame matches any configured radio, the medium model
    never applies, and every node hears every other one — a fully connected graph that looks
    like a working mesh. Silent. The address is pinned back before anything else happens.
  * IBSS cell splitting. With a shared SSID but no fixed BSSID, nodes that cannot hear each
    other at join time each create their own cell: gcs/md1/md4 formed one (2 peers, routes
    appearing) while md2/md3/hd1 sat alone with 0 peers. The medium was fine; they were in
    different networks. The BSSID is pinned so cell membership is configuration, not a race.

PRIVILEGE IS MINIMAL AND CHECKED. Sidecars get NET_ADMIN + NET_RAW, never `--privileged`;
wmediumd runs on the Kali host as the ordinary user (verified: it registers stations without
root). Every container this starts carries the run id as a label so cleanup can find exactly
its own work and nothing else.
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import signal
import subprocess
import sys
import time

import fanet_probe as fp

import yaml

from honeydrone import aliases
from honeydrone import environment as env

SCENARIO = fp.REPO / "config/wireless_scenario.yaml"
TOOLCHAIN = fp.REPO / "config/toolchain.yaml"
IMAGE = "honeydrone/wireless:olsrd"
RUNROOT = fp.REPO / "logs/wf"
STATE = RUNROOT / "plane-state.json"
LABEL = "org.honeydrone.wf_run"
ATTACKER = "wf-attacker-ingress"


def sh(*argv: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(fp.REPO / "scripts/dockerw.sh"), *argv],
                          capture_output=True, text=True, timeout=timeout)


def net_admin(*argv: str, netns: str = "host", timeout: int = 120,
              pid_host: bool = False) -> subprocess.CompletedProcess:
    """Run a tool with NET_ADMIN/NET_RAW in a chosen network namespace. Never --privileged."""
    args = ["run", "--rm", "--cap-add", "NET_ADMIN", "--cap-add", "NET_RAW"]
    args += ["--net=host"] if netns == "host" else [f"--net=container:{netns}"]
    if pid_host:
        args += ["--pid=host"]
    return sh(*args, IMAGE, *argv, timeout=timeout)


def scenario() -> dict:
    return yaml.safe_load(SCENARIO.read_text(encoding="utf-8"))


def node_table(sc: dict) -> dict:
    """The seven radios: node id -> its container, coordinates and FANET address.

    Swarm membership is a field, not an ordering convention — the attacker ingress sits in the
    same table because it needs a radio, and is excluded from swarm counts by `member`.
    """
    t = {"gcs": {"container": env.gcs_container(), "enu": sc["gcs"]["enu_m"][:2],
                 "ip": sc["gcs"]["fanet_ip"], "member": True}}
    for nid, spec in sc["nodes"].items():
        t[nid] = {"container": aliases.resolve_container(nid, "companion"),
                  "enu": spec["enu_m"][:2], "ip": spec["fanet_ip"], "member": True}
    a = sc["attacker_ingress"]
    t["att"] = {"container": a["name"], "enu": a["enu_m"][:2], "ip": a["fanet_ip"],
                "member": False, "ip_forward": a.get("ip_forward", 0),
                "willingness": a.get("olsr_willingness", 0)}
    return t


def expected_links(sc: dict, t: dict) -> dict:
    """What the model predicts, computed here so it can be COMPARED with what forms.

    Never used as a source of adjacency for the medium (A-23 R-4): wmediumd is handed
    coordinates and works it out itself.
    """
    import math
    r = sc["radio"]
    pl0 = 20 * math.log10(4 * math.pi * r["frequency_mhz"] * 1e6 / 3e8)
    out = {}
    for a in t:
        for b in t:
            if a >= b:
                continue
            d = math.dist(t[a]["enu"], t[b]["enu"])
            sig = r["tx_power_dbm"] - (pl0 + 10 * r["path_loss_exp"] * math.log10(max(d, 1.0)))
            out[f"{a}-{b}"] = {"d_m": round(d, 1), "rx_dbm": round(sig, 2),
                               "direct": sig > r["cca_threshold_dbm"]}
    return out


def host_phys(hwsim_only: bool = True) -> list[dict]:
    """Radios in the host namespace, in a REBOOT-STABLE order (§4).

    Two changes from the version that paired nodes with `zip(order, host_phys())`:

      * only phys owned by the `mac80211_hwsim` driver are returned by default. A physical
        Wi-Fi card is a phy too, and the old listing would have handed one to a node — MAC
        rewritten, switched to IBSS, moved into a container namespace.
      * the order comes from `fanet_radio_map.deterministic_order` (hwsim index, else
        permanent MAC), not from the digits in the phy name. Those digits are a device
        registration artefact: after a reboot `phy3` can be a different radio, so the aircraft
        behind an address would change without anything reporting it.
    """
    import fanet_radio_map as frm
    base = pathlib.Path("/sys/class/ieee80211")
    out = []
    for phy in sorted(base.glob("phy*"), key=lambda p: int(p.name[3:])):
        netdir = phy / "device/net"
        drvlink = phy / "device/driver"
        idx = phy / "device/hwsim_index"
        out.append({"phy": phy.name, "mac": (phy / "macaddress").read_text().strip(),
                    "driver": drvlink.resolve().name if drvlink.is_symlink() else None,
                    "hwsim_index": int(idx.read_text().strip()) if idx.exists() else None,
                    "iface": sorted(p.name for p in netdir.iterdir())[0]
                    if netdir.is_dir() else None})
    if not hwsim_only:
        return out
    return frm.deterministic_order(frm.hwsim_radios(out))


def ensure_attacker_container(run_id: str) -> dict:
    """The attacker's FANET entry point: loopback only, then one radio. No management NIC.

    `--network none` is the whole isolation argument — there is no management interface to
    route around the FANET with, so this cannot be undone later by a stray `docker network
    connect` without it showing up in the inventory.
    """
    existing = sh("ps", "-a", "--filter", f"name=^{ATTACKER}$", "--format", "{{.Names}}")
    if existing.stdout.strip() == ATTACKER:
        sh("rm", "-f", ATTACKER, timeout=60)
    # ip_forward is set HERE, at creation. A `--net=container:` sidecar sees /proc/sys
    # read-only, so it cannot be set afterwards from the outside — and this is the property
    # that stops the attacker ingress ever being used as a relay for somebody else's packets,
    # so it has to be a fact of the container rather than a step that can fail silently later.
    r = sh("run", "-d", "--name", ATTACKER, "--network", "none",
           "--cap-add", "NET_ADMIN", "--cap-add", "NET_RAW",
           "--sysctl", "net.ipv4.ip_forward=0",
           "--label", f"{LABEL}={run_id}", "--label", f"{LABEL}_role=attacker_ingress",
           IMAGE, "sleep", "infinity")
    return {"created": r.returncode == 0, "err": r.stderr.strip()[:200]}


def pid_of(container: str) -> int:
    return int(sh("inspect", "-f", "{{.State.Pid}}", container).stdout.strip())


def wmediumd_config(sc: dict, assign: dict, order: list[str]) -> str:
    ids = ",\n\t\t".join(f'"{assign[n]["mac"]}"' for n in order)
    positions = ",\n\t\t".join(f"({assign[n]['enu'][0]:.1f}, {assign[n]['enu'][1]:.1f})"
                               for n in order)
    tx = ", ".join(str(sc["radio"]["tx_power_dbm"]) for _ in order)
    return ("ifaces :\n{\n\tids = [\n\t\t" + ids + "\n\t];\n};\n\n"
            "model :\n{\n\ttype = \"path_loss\";\n\tpositions = (\n\t\t" + positions +
            "\n\t);\n" f"\ttx_powers = ({tx});\n\n"
            f"\tmodel_name = \"{sc['radio']['model']}\";\n"
            f"\tpath_loss_exp = {sc['radio']['path_loss_exp']};\n"
            f"\txg = {sc['radio']['xg']};\n}};\n")


def olsrd_config(iface: str, willingness: int | None = None) -> str:
    """Minimal olsrd v1 config. Adds no route of its own — every route must come from OLSR
    (A-23 P-3), so a static entry here would defeat the thing being measured."""
    # Willingness is a GLOBAL directive in olsrd v1. Emitting it inside the Interface block
    # as well made olsrd reject the whole file with "Config line 16: syntax error" and exit —
    # and because the sidecar was only checked for `docker run` returning 0, the attacker
    # ingress came up reported as "ok" with no routing daemon at all.
    return ('DebugLevel  0\nIpVersion   4\nAllowNoInt  yes\nLinkQualityLevel 2\n'
            + (f'Willingness {willingness}\n' if willingness is not None else '')
            + f'Interface "{iface}"\n{{\n'
            '    HelloInterval       2.0\n    HelloValidityTime   20.0\n'
            '    TcInterval          5.0\n    TcValidityTime      30.0\n'
            '    MidInterval         5.0\n    MidValidityTime     30.0\n'
            '    HnaInterval         5.0\n    HnaValidityTime     30.0\n'
            '}\n')


def up(args) -> int:
    sc, t = scenario(), None
    run_id = args.run_id or f"wf-{datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}"
    rundir = RUNROOT / run_id
    rundir.mkdir(parents=True, exist_ok=True)
    log: dict = {"run_id": run_id, "ts": fp.now_iso(), "unit": "A-23-plane",
                 "scenario": sc["name"], "radio": sc["radio"], "steps": [], "nodes": {},
                 "errors": []}

    def step(name, ok, detail=""):
        log["steps"].append({"step": name, "ok": bool(ok), "detail": str(detail)[:300]})
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f"  :: {detail}" if detail else ""))
        if not ok:
            log["errors"].append(f"{name}: {detail}")
        return ok

    print(f"A-23 wireless plane UP  run_id={run_id}  scenario={sc['name']}")
    print(f"  profile: {sc['radio']['model']} exp={sc['radio']['path_loss_exp']} "
          f"tx={sc['radio']['tx_power_dbm']}dBm ssid={sc['radio']['ssid']} "
          f"bssid={sc['radio']['bssid']}")

    print(f"\n[0] attacker ingress container ({ATTACKER}, --network none)")
    a = ensure_attacker_container(run_id)
    step("attacker ingress created", a["created"], a["err"])

    import fanet_radio_map as frm
    t = node_table(sc)
    order = frm.logical_order(sc)
    phys = host_phys()                       # hwsim only, deterministically ordered (§4)
    print(f"\n[1] hwsim radios in the host namespace: {[p['phy'] for p in phys]} "
          f"(ordered by {'hwsim_index' if all(p.get('hwsim_index') is not None for p in phys) and phys else 'permanent MAC'})")
    if len(phys) < len(order):
        step("enough radios", False, f"{len(phys)} present, {len(order)} needed "
                                    f"(1 gcs + {len(sc['nodes'])} aircraft + 1 ingress) — "
                                    f"see `make fanet-bootstrap`")
        fp.write_evidence(f"wf-plane-up-{run_id}", log)
        return 1

    assign = {}
    for node, phy in zip(order, phys):
        assign[node] = {**t[node], **phy, "pid": pid_of(t[node]["container"])}
    # The mapping is recorded as its own artifact, not only inside the plane log: §4 asks for
    # it to be comparable between two cold lifecycles, and comparing two 400-line logs is not
    # the same as diffing two mappings.
    log["radio_mapping"] = frm.build_mapping(sc, phys)
    for n in order:
        a_ = assign[n]
        print(f"  {n:<4} {'swarm ' if a_['member'] else 'EXTERN'} <- {a_['phy']} ({a_['mac']}) "
              f"{a_['iface']} -> {a_['container']} pid={a_['pid']} ip={a_['ip']} "
              f"enu={a_['enu']}")

    print("\n[2] pin interface MAC to the phy permanent address")
    for n in order:
        a_ = assign[n]
        net_admin("ip", "link", "set", a_["iface"], "down")
        r = net_admin("ip", "link", "set", a_["iface"], "address", a_["mac"])
        step(f"{n}: {a_['iface']} addr={a_['mac']}", r.returncode == 0, r.stderr.strip()[:120])

    print("\n[3] move radios into node namespaces")
    for n in order:
        a_ = assign[n]
        r = net_admin("iw", "phy", a_["phy"], "set", "netns", str(a_["pid"]), pid_host=True)
        step(f"{n}: {a_['phy']} -> netns {a_['pid']}", r.returncode == 0,
             r.stderr.strip()[:150])

    print("\n[4] IBSS join (fixed BSSID) + OFDM-only rates + FANET address")
    rr = sc["radio"]
    rates = [str(x) for x in rr["rates_legacy_24"]]
    # The mandatory subset of the OFDM set. 802.11g basic rates are 6/12/24; the rest stay
    # available as supported rates.
    basic = [str(x) for x in rr["rates_legacy_24"] if x in (6, 12, 24)]
    log["rate_control"] = {"requested_legacy_24": rr["rates_legacy_24"],
                           "basic_rates_applied": basic, "tx_bitrate_mask": None}
    for n in order:
        a_, c, ifc = assign[n], assign[n]["container"], assign[n]["iface"]
        seq = [("down", ("ip", "link", "set", ifc, "down")),
               ("type ibss", ("iw", "dev", ifc, "set", "type", "ibss")),
               ("addr", ("ip", "link", "set", ifc, "address", a_["mac"])),
               ("up", ("ip", "link", "set", ifc, "up")),
               # OFDM-only is applied where the driver actually accepts it: the IBSS BASIC
               # rate set, chosen at join. The tx rate MASK (`iw set bitrates legacy-2.4 ...`)
               # is attempted separately below and mac80211_hwsim rejects it with -22 in IBSS
               # mode — recorded as a driver limitation rather than skipped quietly, because
               # "we asked for OFDM-only" and "the radio is OFDM-only" are different claims.
               ("join", ("iw", "dev", ifc, "ibss", "join", rr["ssid"],
                         str(rr["frequency_mhz"]), "fixed-freq", rr["bssid"],
                         "basic-rates", ",".join(basic))),
               ("ip", ("ip", "addr", "add", f"{a_['ip']}/{sc['network']['prefix_len']}",
                       "dev", ifc))]
        failed = None
        for label, cmd in seq:
            r = net_admin(*cmd, netns=c)
            if r.returncode != 0 and "File exists" not in r.stderr:
                failed = (label, r.stderr.strip()[:150])
                break
        step(f"{n}: ibss {rr['ssid']}/{rr['bssid']} @{rr['frequency_mhz']} "
             f"{a_['ip']} ofdm-only", failed is None,
             f"{failed[0]}: {failed[1]}" if failed else "")
        # The tx rate mask, attempted once per node and reported as measured.
        rmask = net_admin("iw", "dev", ifc, "set", "bitrates", "legacy-2.4", *rates, netns=c)
        if log["rate_control"]["tx_bitrate_mask"] is None:
            log["rate_control"]["tx_bitrate_mask"] = {
                "applied": rmask.returncode == 0,
                "detail": (rmask.stderr or rmask.stdout).strip()[:120] or "ok"}
        if not a_["member"]:
            # The image carries no `sysctl`; /proc/sys/net reflects the shared netns, so write
            # it there. ip_forward=0 is what stops this node ever relaying for anyone else.
            # Read back what was set at creation; never assume the flag took.
            r = sh("exec", c, "cat", "/proc/sys/net/ipv4/ip_forward")
            step(f"{n}: ip_forward={r.stdout.strip() or '?'} (never a relay)",
                 r.stdout.strip() == "0", r.stderr.strip()[:100])
        log["nodes"][n] = {k: v for k, v in a_.items()}

    # --- wmediumd, in the Kali host's network namespace ------------------------------------
    #
    # IT NEEDS CAP_NET_ADMIN, AND WITHOUT IT THE FAILURE IS ALMOST INVISIBLE.
    # Run as the ordinary user it starts, reads the config, prints "Added station" for every
    # radio and then "REGISTER SENT!" — and the kernel answers
    # `nl: cmd 1 ...: Operation not permitted`. The process stays alive doing nothing, no
    # medium is applied, and every node hears every other one: a fully connected graph that
    # passes a casual look and is not a mesh at all. Measured on 2026-08-12, when all 7 nodes
    # reported 6 peers each against a model predicting 11 links out of 21 pairs.
    #
    # So it runs in a container that SHARES THE HOST NETWORK NAMESPACE (hwsim's netlink family
    # is global) with NET_ADMIN and nothing else — the capability without a root shell, and
    # not `--privileged`. The registration line is then checked, not assumed.
    print("\n[5] wmediumd in the host network namespace (NET_ADMIN; registration is checked)")
    cfg_path = rundir / "wmediumd.cfg"
    cfg_path.write_text(wmediumd_config(sc, assign, order))
    # The binary comes from the image, built there against the image's own libraries — not
    # bind-mounted from the host. The host build links libconfig.so.11 (Kali) and this runtime
    # ships libconfig.so.9 (bookworm), so mounting it in failed to load at all.
    wm_name = f"wf-wmediumd-{run_id}"
    r = sh("run", "-d", "--name", wm_name, "--net=host",
           "--cap-add", "NET_ADMIN", "--cap-add", "NET_RAW",
           "--label", f"{LABEL}={run_id}", "--label", f"{LABEL}_role=wmediumd",
           "-v", f"{cfg_path}:/etc/wmediumd.cfg:ro",
           IMAGE, "wmediumd", "-c", "/etc/wmediumd.cfg", "-l", "6")
    step("wmediumd started", r.returncode == 0, r.stderr.strip()[:200])
    time.sleep(4)
    txt = sh("logs", wm_name).stdout + sh("logs", wm_name).stderr
    (rundir / "wmediumd.log").write_text(txt)
    alive = sh("ps", "--filter", f"name=^{wm_name}$", "--format", "{{.Names}}").stdout.strip()
    step("wmediumd alive", alive == wm_name, txt.strip()[-160:])
    step("wmediumd registered every radio", txt.count("Added station") == len(order),
         f"{txt.count('Added station')}/{len(order)}")
    # The check that would have caught the silent failure above.
    denied = "not permitted" in txt.lower()
    step("wmediumd took over the medium (no netlink denial)", not denied,
         [l for l in txt.splitlines() if "not permitted" in l.lower()][:1])
    log["wmediumd"] = {"container": wm_name, "bin": "image:/usr/local/bin/wmediumd",
                       "netns": "host", "caps": ["NET_ADMIN", "NET_RAW"],
                       "config": str(cfg_path.relative_to(fp.REPO)),
                       "stations": txt.count("Added station"), "netlink_denied": denied}

    print("\n[6] olsrd sidecars (NET_ADMIN+NET_RAW only, one per namespace)")
    started = []
    for n in order:
        a_ = assign[n]
        will = a_.get("willingness") if not a_["member"] else None
        conf = olsrd_config(a_["iface"], will)
        name = f"wf-olsrd-{n}"
        r = sh("run", "-d", "--rm", "--name", name,
               "--cap-add", "NET_ADMIN", "--cap-add", "NET_RAW",
               f"--net=container:{a_['container']}",
               "--label", f"{LABEL}={run_id}", "--label", f"{LABEL}_role=olsrd",
               IMAGE, "sh", "-c",
               f"cat > /tmp/o.conf <<'EOF'\n{conf}EOF\nexec olsrd -f /tmp/o.conf -nofork")
        log["nodes"][n]["olsrd_container"] = name
        started.append((n, name, will, r))
    # LIVENESS, not just a zero exit from `docker run -d`. A sidecar whose config olsrd
    # refuses exits immediately and `docker run` still returns 0 — which is exactly how the
    # attacker ingress spent a whole run with no routing daemon while the step said "ok".
    time.sleep(4)
    for n, name, will, r in started:
        alive = sh("ps", "--filter", f"name=^{name}$", "--format",
                   "{{.Names}}").stdout.strip() == name
        detail = "" if alive else (sh("logs", name).stdout + sh("logs", name).stderr
                                   ).strip()[-160:] or r.stderr.strip()[:150]
        step(f"{n}: olsrd running" + (f" willingness={will}" if will is not None else ""),
             r.returncode == 0 and alive, detail)

    log["expected"] = expected_links(sc, t)
    log["result"] = "UP" if not log["errors"] else "PARTIAL"
    STATE.write_text(json.dumps(log, indent=2))
    (rundir / "plane-state.json").write_text(json.dumps(log, indent=2))
    ev = fp.write_evidence(f"wf-plane-up-{run_id}", log)
    print(f"\nVERIFY target=wf-up run_id={run_id}")
    print(f"  steps ok={sum(1 for s in log['steps'] if s['ok'])}/{len(log['steps'])}")
    for e in log["errors"]:
        print(f"  ERROR {e}")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)} + {rundir.relative_to(fp.REPO)}/")
    print(f"RESULT=WF-UP:{log['result']} run_id={run_id}")
    return 0 if log["result"] == "UP" else 1


def fanet_ips(args) -> int:
    """Print the five aircraft FANET addresses, comma separated.

    Exists so the lifecycle shell can hand the hub its allowlist without a second copy of the
    address list living in a script. One source: the plane state written by `up`.
    """
    st = json.loads(STATE.read_text())
    print(",".join(st["nodes"][n]["ip"] for n in ("md1", "md2", "md3", "md4", "hd1")))
    return 0


def status(args) -> int:
    """Report the live plane AND compare it with what the model predicted.

    The comparison lives here rather than in a separate checker so there is one implementation
    of "did the topology form as the coordinates say it should" — the expectation was computed
    by `up` from the scenario and stored, and this reads that back rather than recomputing it
    from a second copy of the formula.
    """
    if not STATE.exists():
        print("RESULT=WF-STATUS:NOT_UP")
        return 1
    st = json.loads(STATE.read_text())
    mac2 = {v["mac"]: k for k, v in st["nodes"].items()}
    print(f"wireless plane  run_id={st['run_id']}  ({st['ts']})")
    formed, static_routes, non_onlink = set(), 0, []
    for n, a in st["nodes"].items():
        c, ifc = a["container"], a["iface"]
        info = net_admin("iw", "dev", ifc, "info", netns=c).stdout
        dump = net_admin("iw", "dev", ifc, "station", "dump", netns=c).stdout
        peers = sorted(mac2.get(l.split()[1], l.split()[1])
                       for l in dump.splitlines() if l.startswith("Station "))
        for p in peers:
            formed.add(frozenset((n, p)))
        rt = net_admin("ip", "route", "show", netns=c).stdout
        via = [l for l in rt.splitlines() if " via " in l]
        # "static route 0" is asserted two ways, because one of them alone is a guess.
        #
        #   (a) STATICALLY: this code adds no route at all — `grep -nE "route add|route
        #       replace"` over the wireless scripts is 0 hits. That is the claim that matters
        #       and it does not depend on how the kernel renders anything.
        #   (b) ON THE WIRE: routes carrying `proto static` — the marker the kernel puts on a
        #       route added with `ip route add proto static`.
        #
        # An earlier version counted "via-routes without `onlink`" as static and reported 6,
        # which said nothing: olsrd writes some routes with onlink and some without depending
        # on whether the next hop is on-link for the interface, and neither form implies a
        # human put it there. A checker whose number cannot be acted on is worse than none.
        static_routes += len([l for l in via if "proto static" in l])
        non_onlink += [f"{n}: {l.strip()}" for l in via if "onlink" not in l]
        print(f"  {n:<4} {a['phy']} {ifc} peers={len(peers)}{peers} olsr_routes={len(via)} "
              f"{'IBSS' if 'type IBSS' in info else '?'}")
    exp = {frozenset(k.split("-")) for k, v in st.get("expected", {}).items() if v["direct"]}
    missing = [sorted(x) for x in exp - formed]
    extra = [sorted(x) for x in formed - exp]
    match = not missing and not extra
    print(f"  expected direct links={len(exp)} formed={len(formed)} match={match}")
    if missing or extra:
        print(f"  missing={missing} extra={extra}")
    print(f"  routes marked `proto static` (would mean hand-installed): {static_routes}")
    if non_onlink:
        print(f"  via-routes without `onlink` ({len(non_onlink)}) — olsrd's own, listed for "
              f"the record:")
        for l in non_onlink[:8]:
            print(f"      {l}")
    ok = match and static_routes == 0
    print(f"RESULT=WF-STATUS:{'OK' if ok else 'MISMATCH'}")
    return 0 if ok else 1


def owned_containers() -> list[dict]:
    """Everything this project created for a wireless plane, found from Docker's own labels.

    D-2's ROOT CAUSE. The old `down` read `plane-state.json` for the run id and for the node
    list, and did nothing at all when the file was absent — which is precisely the state an
    ABORTED bring-up leaves: the ingress container had been created, the file had not been
    written yet, and `down` then reported success while the container stayed up for hours.
    A corrupt file did the same, only louder.

    The file is not the source of truth and never was. Every container `up` creates carries
    `org.honeydrone.wf_run`, so the runtime knows what it owns without being told. State is
    kept as ADVISORY evidence and used only for detail the labels cannot carry.
    """
    out = []
    fmt = "{{.Names}}\t{{.Label \"" + LABEL + "\"}}\t{{.Label \"" + LABEL + "_role\"}}"
    for line in sh("ps", "-a", "--filter", f"label={LABEL}", "--format", fmt).stdout.splitlines():
        parts = line.split("\t")
        if parts and parts[0]:
            out.append({"name": parts[0],
                        "run_id": parts[1] if len(parts) > 1 else "",
                        "role": parts[2] if len(parts) > 2 else ""})
    return out


def phys_in(container: str) -> list[str]:
    """hwsim phys currently inside a container's network namespace."""
    r = net_admin("iw", "phy", netns=container)
    if r.returncode != 0:
        return []
    return [l.split("Wiphy ", 1)[1].strip() for l in r.stdout.splitlines()
            if l.strip().startswith("Wiphy ")]


def read_state() -> dict:
    """Advisory only, and never fatal. A truncated or hand-edited file must not raise: the
    whole point of the label sweep is that `down` works without this."""
    if not STATE.exists():
        return {}
    try:
        return json.loads(STATE.read_text())
    except (json.JSONDecodeError, OSError) as e:
        print(f"  note: {STATE.name} is unreadable ({e}); continuing from the runtime instead")
        return {"_unreadable": str(e)}


def down(args) -> int:
    """Return the host to a plane-less state, from what is RUNNING, not from a state file.

    Idempotent by construction: every step is "if this exists, undo it", so a second `down`
    finds nothing to do and still passes. Partial failures are listed with what was left and
    why, rather than being averaged into a single verdict.
    """
    print(f"A-23 wireless plane DOWN  ts={fp.now_iso()}")
    st = read_state()
    manifest = {"ts": fp.now_iso(), "stopped": [], "returned": [], "wmediumd": None,
                "state_file": {"present": STATE.exists(),
                               "readable": "_unreadable" not in st,
                               "run_id": st.get("run_id")},
                "failures": []}

    owned = owned_containers()
    manifest["owned_containers"] = owned
    if owned:
        print(f"  owned containers (by label {LABEL}): "
              f"{[o['name'] + ':' + (o['role'] or '?') for o in owned]}")
    else:
        print(f"  no containers carry {LABEL}; nothing of ours is running")

    # 1. Everything except the ingress, whose radio has to come home first.
    for o in owned:
        if o["name"] == ATTACKER:
            continue
        r = sh("stop", o["name"], timeout=60)
        rm = sh("rm", "-f", o["name"], timeout=60)
        ok = r.returncode == 0 or rm.returncode == 0
        manifest["stopped"].append({"name": o["name"], "role": o["role"], "ok": ok})
        if o["role"] == "wmediumd":
            manifest["wmediumd"] = {"container": o["name"], "stopped": ok}
        if not ok:
            manifest["failures"].append(f"could not remove {o['name']}: "
                                        f"{(rm.stderr or r.stderr).strip()[:120]}")
        print(f"  {'stopped' if ok else 'FAILED to stop'} {o['name']} ({o['role'] or '?'})")
    time.sleep(1)

    # 2. Radios home. The namespaces to sweep come from the CANONICAL CONFIG plus the ingress,
    #    so a phy is recovered even when no state file ever recorded where it went.
    sc = scenario()
    t = node_table(sc)
    candidates = {n: v["container"] for n, v in t.items()}
    for n, a in (st.get("nodes") or {}).items():
        if isinstance(a, dict) and a.get("container"):
            candidates.setdefault(n, a["container"])
    running = set(sh("ps", "--format", "{{.Names}}").stdout.split())
    for node, container in candidates.items():
        if container not in running:
            continue
        for phy in phys_in(container):
            r = net_admin("iw", "phy", phy, "set", "netns", "1",
                          netns=container, pid_host=True)
            entry = {"node": node, "container": container, "phy": phy,
                     "ok": r.returncode == 0, "err": r.stderr.strip()[:120]}
            manifest["returned"].append(entry)
            if not entry["ok"]:
                manifest["failures"].append(
                    f"{node}: {phy} still in {container}: {entry['err']}")
            print(f"  {node}: {phy} -> host netns "
                  f"{'ok' if entry['ok'] else r.stderr.strip()[:80]}")

    # 3. The ingress itself, now that its radio is out.
    if any(o["name"] == ATTACKER for o in owned):
        r = sh("rm", "-f", ATTACKER, timeout=60)
        manifest["stopped"].append({"name": ATTACKER, "role": "attacker_ingress",
                                    "ok": r.returncode == 0})
        print(f"  removed {ATTACKER}")

    if STATE.exists():
        STATE.unlink()

    # 4. What is left. `down` passes when nothing of OURS remains and every hwsim radio that
    #    exists is back in the host namespace. The old test was `len(host_phys()) >= 7`, which
    #    reported PARTIAL on a host where the module was simply not loaded — a clean teardown
    #    graded as a failure, and the message said nothing about why.
    left = [o["name"] for o in owned_containers()]
    host_after = [p["phy"] for p in host_phys()]
    stragglers = {n: phys_in(c) for n, c in candidates.items()
                  if c in set(sh("ps", "--format", "{{.Names}}").stdout.split())}
    stragglers = {n: v for n, v in stragglers.items() if v}
    manifest.update({"host_phys_after": host_after,
                     "owned_containers_after": left,
                     "phys_still_in_namespaces": stragglers,
                     "wmediumd_processes_after": subprocess.run(
                         ["pgrep", "-x", "wmediumd"], capture_output=True,
                         text=True).stdout.split(),
                     "olsrd_processes_after": subprocess.run(
                         ["pgrep", "-x", "olsrd"], capture_output=True,
                         text=True).stdout.split()})
    print(f"  radios back in host namespace: {host_after or 'none (module not loaded)'}")
    ok = (not left and not stragglers and not manifest["failures"]
          and not manifest["wmediumd_processes_after"]
          and not manifest["olsrd_processes_after"])
    manifest["result"] = "PASS" if ok else "PARTIAL"
    ev = fp.write_evidence(f"wf-plane-down-{st.get('run_id') or fp.stamp()}", manifest)
    print(f"EVIDENCE={ev.relative_to(fp.REPO) if str(ev).startswith(str(fp.REPO)) else ev}")
    for f in manifest["failures"]:
        print(f"  LEFT {f}")
    print(f"RESULT=WF-DOWN:{manifest['result']}")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["up", "status", "down", "fanet-ips"])
    ap.add_argument("--run-id")
    a = ap.parse_args()
    return {"up": up, "status": status, "down": down,
            "fanet-ips": fanet_ips}[a.action](a)


if __name__ == "__main__":
    sys.exit(main())
