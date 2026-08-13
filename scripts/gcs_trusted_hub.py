#!/usr/bin/env python3
"""The trusted GCS link's hub: one listener on TCP 14551, N links bridged. `make gcs-hub`

WHY A HUB IS NEEDED AT ALL
A-22 (E) put the ground station's control link on TCP 14551 and made each companion's
mavlink-router DIAL OUT to it (`-p <gcs>:14551`), so that no listening port is added to any
drone and the attacker's port scan is unchanged. That makes all five routers TCP *clients*.
QGroundControl's TCP link is also a *client*. Two clients and no server is not a link, so
something has to own the port: this listens once on 14551, accepts every router and every
ground-station client, and moves frames between them.

IT IS A ROUTER, NOT A BRIDGE
Frames are routed by MAVLink's own addressing, not broadcast at everything:

    vehicle link -> every client link           (telemetry fans in to the GCS)
    client link  -> the ONE vehicle whose sysid matches target_system
    client link  -> every vehicle only when target_system is 0/absent (true broadcast)

Broadcasting a client's frames at all five aircraft would multiply whatever QGroundControl
does by five, and QGC opens a connection by requesting the full parameter set. The experiment
this testbed runs measures what reaches an aircraft; inflating that by a factor of five inside
the plumbing would be contamination introduced by the measuring apparatus.

WHAT IT DOES NOT TOUCH
MAVProxy's UDP 14550 stream, /mav.tlog, the attacker's :5760, the deception plane, and the FC
backplane. Nothing here connects to any of them. The routers were already dialling 14551
before this existed; this only gives their connections somewhere to land.

EVERY LINK IS ACCOUNTED FOR. Per-link counters (frames in/out, sysids, msgids) are written to
a stats file on request, because "did QGroundControl flood the aircraft" is a question about
what left the client link, and it can only be answered if that was counted while it happened.

Runs INSIDE the ground station container, which has python3 and pymavlink (MAVProxy's own
dependency) and none of this repository — so the whole program travels as source.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

import fanet_probe as fp

from honeydrone import environment as env

HUB_SRC = r'''
import json, os, select, socket, sys, threading, time
from pymavlink.dialects.v20 import ardupilotmega as mav

PORT       = int(sys.argv[1])
STATSFILE  = sys.argv[2]
IDLE_EXIT  = float(sys.argv[3])      # 0 = run until killed
VEHICLE_IPS = set(filter(None, sys.argv[4].split(",")))
# Only these may speak on the trusted link. The routers dial in from the companion addresses;
# a ground-station client comes over the container's own loopback. Everything else is refused.
ALLOWED_IPS = VEHICLE_IPS | {"127.0.0.1", "::1"}
rejected = []

GCS_SYSID = 255


class Link:
    __slots__ = ("sock", "peer", "parser", "kind", "sysid", "rx", "tx", "msgids", "opened")

    def __init__(self, sock, peer):
        self.sock, self.peer = sock, peer
        self.parser = mav.MAVLink(None)
        self.parser.robust_parsing = True
        # Classified by WHERE THE CONNECTION CAME FROM, decided at accept time.
        self.kind = "vehicle" if peer[0] in VEHICLE_IPS else "client"
        self.sysid = None
        self.rx = self.tx = 0
        self.msgids = {}
        self.opened = time.time()

    def fileno(self):
        return self.sock.fileno()


links = []
lock = threading.Lock()
stop = threading.Event()


def dump():
    with lock:
        out = {"ts": time.time(), "port": PORT, "links": [
            {"peer": "%s:%d" % l.peer, "kind": l.kind, "sysid": l.sysid,
             "rx_frames": l.rx, "tx_frames": l.tx, "msgids": l.msgids,
             "uptime_s": round(time.time() - l.opened, 1)} for l in links],
            "rejected": rejected[-20:], "rejected_total": len(rejected),
            "allowed_ips": sorted(ALLOWED_IPS)}
    tmp = STATSFILE + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(out, fh)
    os.replace(tmp, STATSFILE)        # atomic: a reader never sees a half-written file


def stats_loop():
    while not stop.is_set():
        dump()
        stop.wait(2.0)


srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("0.0.0.0", PORT))
srv.listen(16)
srv.settimeout(0.5)
threading.Thread(target=stats_loop, daemon=True).start()
print(json.dumps({"event": "listening", "port": PORT, "pid": os.getpid()}), flush=True)

last_activity = time.time()
while not stop.is_set():
    with lock:
        socks = [l for l in links]
    try:
        r, _, _ = select.select([srv] + socks, [], [], 0.5)
    except (OSError, ValueError):
        r = []
    for s in r:
        if s is srv:
            try:
                c, peer = srv.accept()
            except OSError:
                continue
            # THE LISTENER IS ON THE SWARM NETWORK, AND SO IS THE ATTACKER.
            # The routers reach the ground station at 10.31.100.2, so this socket cannot bind
            # to loopback — and that address sits on the same L2 as attacker-sidecar, which
            # was measured connecting to this port successfully before this check existed.
            # A trusted link the attack vantage can join is not a trusted link. The container
            # has no iptables, so the port still completes a TCP handshake; what it does not
            # do is carry a single MAVLink frame to or from an address that is not a known
            # peer. Rejections are recorded rather than silently dropped.
            if peer[0] not in ALLOWED_IPS:
                rejected.append({"peer": "%s:%d" % peer, "at": time.time()})
                print(json.dumps({"event": "reject", "peer": "%s:%d" % peer}), flush=True)
                try:
                    c.close()
                except OSError:
                    pass
                continue
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            with lock:
                links.append(Link(c, peer))
            print(json.dumps({"event": "accept", "peer": "%s:%d" % peer}), flush=True)
            last_activity = time.time()
            continue

        link = s
        try:
            data = link.sock.recv(8192)
        except OSError:
            data = b""
        if not data:
            with lock:
                if link in links:
                    links.remove(link)
            try:
                link.sock.close()
            except OSError:
                pass
            print(json.dumps({"event": "close", "peer": "%s:%d" % link.peer}), flush=True)
            continue

        last_activity = time.time()
        try:
            msgs = link.parser.parse_buffer(data) or []
        except mav.MAVError:
            msgs = []
        for m in msgs:
            link.rx += 1
            t = m.get_type()
            link.msgids[t] = link.msgids.get(t, 0) + 1
            src = m.get_srcSystem()
            # The link's ROLE came from its peer address at accept time. Content only
            # supplies the sysid.
            #
            # Two content heuristics were tried and both were wrong. Deciding on the first
            # frame labelled every router a client, because a router's first frame is whatever
            # telemetry was mid-stream, not the 1 Hz heartbeat. Deciding on "srcSystem 255
            # means ground station" then mislabelled routers too — for a few hundred
            # milliseconds each, because MAVProxy's own heartbeat is relayed back down through
            # the router and arrives on that very link. In that window ~30 frames were
            # forwarded from one aircraft link to another, which is contamination introduced
            # by the plumbing that is supposed to be measuring it. Where a TCP connection came
            # from is not a heuristic: the routers dial in from the companion addresses, a
            # ground-station client connects over the container's loopback.
            if link.kind == "vehicle" and link.sysid is None \
                    and t == "HEARTBEAT" and 1 <= src <= 250 and m.get_srcComponent() == 1:
                link.sysid = src
            raw = m.get_msgbuf()
            tgt = getattr(m, "target_system", 0) or 0
            with lock:
                peers = list(links)
            for other in peers:
                if other is link:
                    continue
                # Anything that is not a ground-station client is treated as coming FROM an
                # aircraft for forwarding purposes, so telemetry still reaches the GCS during
                # the second or two before a link's first heartbeat identifies it.
                if link.kind == "vehicle" and other.kind != "client":
                    continue
                if link.kind == "client":
                    if other.kind != "vehicle":
                        continue
                    if tgt and other.sysid is not None and other.sysid != tgt:
                        continue        # addressed elsewhere: do not multiply it by five
                try:
                    other.sock.sendall(raw)
                    other.tx += 1
                except OSError:
                    pass

    if IDLE_EXIT and time.time() - last_activity > IDLE_EXIT:
        break

dump()
srv.close()
'''

HUB_PATH = "/tmp/gcs_trusted_hub.py"
STATS_PATH = "/tmp/gcs_trusted_hub.stats.json"
LOG_PATH = "/tmp/gcs_trusted_hub.log"


def docker(args, **kw):
    return subprocess.run(["bash", str(fp.REPO / "scripts/dockerw.sh"), *args],
                          capture_output=True, text=True, **kw)


def running() -> list[int]:
    """Hub pids, in ARGV FORM — never inside `sh -c`.

    `sh -c "pgrep -f /tmp/gcs_trusted_hub.py"` matches the wrapper shell's OWN command line,
    which contains the pattern, so it reports a hub that is not there. It did exactly that on
    the first run of this file (pid 745 was the `sh -c` itself), which is the same self-match
    scripts/swarm_boot.sh documents twice for pkill and pgrep. In argv form there is no
    wrapper to match. A non-zero exit just means "none found", so it is not an error.
    """
    r = docker(["exec", env.gcs_container(), "pgrep", "-f", HUB_PATH])
    return [int(x) for x in r.stdout.split() if x.isdigit()]


def start(idle_exit: float = 0.0, vehicle_ips: list[str] | None = None) -> dict:
    port = env.assert_role_allowed("swarm-gcs", "trusted_gcs").port
    c = env.gcs_container()
    pids = running()
    if pids:
        return {"already_running": True, "pids": pids, "port": port}
    # Ship the source in, then detach. Written to a file rather than piped to `python3 -`
    # because a detached `docker exec -d` gets no stdin.
    p = subprocess.run(["bash", str(fp.REPO / "scripts/dockerw.sh"), "exec", "-i", c,
                        "sh", "-c", f"cat > {HUB_PATH}"],
                       input=HUB_SRC, capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        return {"error": f"could not install hub source: {p.stderr.strip()[:200]}"}
    # Vehicle peer addresses, resolved from the running swarm rather than written down.
    #
    # `vehicle_ips` overrides that for the scientific profile: during a wireless run the
    # routers dial in from their FANET addresses (10.32.0.x), so the management addresses
    # must NOT be on the allowlist — otherwise a wired connection would be accepted while a
    # wireless one was expected, and the two paths could be in use at the same time without
    # anything noticing.
    vehicle_ips = ",".join(sorted(vehicle_ips)) if vehicle_ips else ",".join(sorted(
        filter(None, (fp.companion_ip(n) for n in env.infra_ids()))))
    docker(["exec", "-d", c, "sh", "-c",
            f"nohup python3 {HUB_PATH} {port} {STATS_PATH} {idle_exit} {vehicle_ips} "
            f"> {LOG_PATH} 2>&1 &"])
    time.sleep(2)
    return {"already_running": False, "pids": running(), "port": port,
            "vehicle_ips": vehicle_ips, "log": LOG_PATH, "stats": STATS_PATH}


def stats() -> dict:
    r = docker(["exec", env.gcs_container(), "sh", "-c", f"cat {STATS_PATH} 2>/dev/null"])
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"error": "no stats yet", "raw": r.stdout.strip()[:200]}


def stop() -> dict:
    """Stop only the hub. Exact pids from the exact script path — never a pattern that could
    match MAVProxy, a shell, or this call's own command line."""
    c, killed = env.gcs_container(), []
    for pid in running():
        docker(["exec", c, "kill", str(pid)])
        killed.append(pid)
    time.sleep(1)
    return {"killed": killed, "still_running": running()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["start", "stats", "stop", "status"])
    ap.add_argument("--idle-exit", type=float, default=0.0)
    ap.add_argument("--vehicle-ips", help="comma-separated allowlist override (scientific "
                                          "profile: the FANET addresses)")
    args = ap.parse_args()

    if args.action == "start":
        r = start(args.idle_exit,
                  args.vehicle_ips.split(",") if args.vehicle_ips else None)
    elif args.action == "stop":
        r = stop()
    elif args.action == "stats":
        r = stats()
    else:
        r = {"pids": running(), "port": env.endpoint("trusted_gcs").port}

    print(json.dumps(r, indent=2))
    if args.action == "stats" and "links" in r:
        print(f"\nVERIFY target=gcs-hub ts={fp.now_iso()}")
        for l in r["links"]:
            print(f"  {l['kind']:<8} sysid={str(l['sysid']):<5} peer={l['peer']:<22} "
                  f"rx={l['rx_frames']:<8} tx={l['tx_frames']:<8} up={l['uptime_s']}s")
        veh = [l for l in r["links"] if l["kind"] == "vehicle"]
        cli = [l for l in r["links"] if l["kind"] == "client"]
        print(f"  vehicles={len(veh)} sysids={sorted(l['sysid'] for l in veh)} "
              f"clients={len(cli)}")
        print(f"RESULT=GCS-HUB:{'PASS' if len(veh) == 5 else 'PARTIAL'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
