#!/usr/bin/env python3
"""G — move the GCS control endpoint onto the FANET, one aircraft at a time. `make wf-sci`

WHAT THIS CHANGES AND WHAT IT MUST NOT
Each companion's mavlink-router dials the ground station's control aggregation port. Today it
dials the MANAGEMENT address (10.31.100.2:14551), which means the trusted control path does not
touch the wireless plane at all. This switches that one endpoint to the FANET address
(10.32.0.10:14551) for the duration of a scientific run, and nothing else:

  * MAVProxy's UDP 14550 stream and /mav.tlog keep running, untouched. That path is
    instrumentation and stays on management by design.
  * the router's serial link to its FC, its loopback rendezvous with the data plane, and its
    flags are byte-identical apart from the one endpoint address.
  * no static route, no DNAT, no proxy, no tunnel. If the wireless path does not carry the
    traffic, that is a finding — not something to be arranged around.

BOUNDED, ONE AIRCRAFT FIRST. md1 is switched alone and six things are checked before any other
node is touched; if any of them fails, that router is restored from its RECORDED argv
immediately and the run stops. Switching five routers at once and then discovering the hub
sees none of them would leave no way to tell which change broke it.

ROLLBACK IS FROM A RECORDED COMMAND LINE, not from a template. The argv is read out of the
running process before it is stopped and written to the run directory, so a restore puts back
what was actually there rather than what this file thinks should have been there.

THE ENDPOINT IS NOT AUTHENTICATED. It is a peer-allowlisted GCS control aggregation channel:
the hub accepts connections only from the five FANET addresses and the container's loopback,
and refuses everything else. That is an experiment boundary, not a security control, and must
never be described as an authenticated or encrypted channel.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time

import fanet_probe as fp
import gcs_trusted_hub as hub
import mavpcap

from honeydrone import aliases

RUNROOT = fp.REPO / "logs/wf"
STATE = RUNROOT / "plane-state.json"
MGMT_GCS = "10.31.100.2"          # HARDCODED: the management address the routers dial today
CTRL_PORT = 14551                 # HARDCODED: GCS control aggregation port (A-22 E)


def sh(*a, t: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(fp.REPO / "scripts/dockerw.sh"), *a],
                          capture_output=True, text=True, timeout=t)


def plane() -> dict:
    return json.loads(STATE.read_text())


def plane_optional() -> dict:
    """The plane state as ADVISORY input. Absent or unreadable is a fact, never an exception.

    D-3's ROOT CAUSE. `rollback` opened this file unconditionally, so an aborted bring-up — the
    exact situation in which somebody reaches for a rollback — produced a `FileNotFoundError`
    traceback instead of a verdict, and a truncated file produced a `JSONDecodeError`. What a
    rollback needs is not this file: it is the routers' CURRENT argv, which the runtime always
    has.
    """
    if not STATE.exists():
        return {}
    try:
        return json.loads(STATE.read_text())
    except (json.JSONDecodeError, OSError):
        return {}


def recorded_switch(run_id: str | None) -> dict:
    """The argv G-1 saved, if any run recorded one. Newest first, and never required.

    Preferred over reconstruction when available, because it is what was actually running
    before the switch. When no record exists the rollback still proceeds — see `rollback`.
    """
    dirs = []
    if run_id and (RUNROOT / run_id / "G1-endpoint-switch.json").exists():
        dirs.append(RUNROOT / run_id / "G1-endpoint-switch.json")
    dirs += sorted(RUNROOT.glob("*/G1-endpoint-switch.json"),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    for f in dirs:
        try:
            rec = json.loads(f.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if rec.get("saved"):
            return {"file": str(f), "saved": rec["saved"]}
    return {}


def router_of(container: str) -> dict:
    """The running router's exact pid and full argv — the rollback source of truth.

    `pgrep -ax` (argv form, exact process name) never matches the wrapper that asked, which is
    the self-match this repo has been bitten by twice.
    """
    out = sh("exec", container, "pgrep", "-ax", "mavlink-routerd").stdout.strip()
    if not out:
        return {"pid": None, "argv": None}
    pid, _, argv = out.partition(" ")
    return {"pid": pid, "argv": argv}


def switch_router(pod: str, container: str, to_addr: str, saved: dict) -> dict:
    """Replace exactly one endpoint address in the recorded argv and relaunch."""
    argv = saved["argv"]
    new_argv = argv.replace(f"-p {MGMT_GCS}:{CTRL_PORT}", f"-p {to_addr}:{CTRL_PORT}")
    if new_argv == argv:
        return {"ok": False, "why": f"argv has no '-p {MGMT_GCS}:{CTRL_PORT}' to replace",
                "argv": argv}
    sh("exec", container, "kill", saved["pid"])
    time.sleep(2)
    r = sh("exec", "-d", container, "sh", "-c",
           f"nohup {new_argv} > /tmp/router.log 2>&1 &")
    time.sleep(3)
    now = router_of(container)
    return {"ok": r.returncode == 0 and now["pid"] is not None,
            "old_pid": saved["pid"], "new_pid": now["pid"],
            "old_argv": argv, "new_argv": now["argv"], "requested_argv": new_argv}


def restore_router(pod: str, container: str, saved: dict) -> dict:
    cur = router_of(container)
    if cur["pid"]:
        sh("exec", container, "kill", cur["pid"])
        time.sleep(2)
    sh("exec", "-d", container, "sh", "-c", f"nohup {saved['argv']} > /tmp/router.log 2>&1 &")
    time.sleep(3)
    now = router_of(container)
    return {"restored": now["argv"] == saved["argv"], "pid": now["pid"], "argv": now["argv"]}


def hub_peers() -> dict:
    s = hub.stats()
    veh = [l for l in s.get("links", []) if l["kind"] == "vehicle"]
    return {"vehicles": veh, "rejected_total": s.get("rejected_total"),
            "peer_ips": sorted({l["peer"].split(":")[0] for l in veh}),
            "sysids": sorted(l["sysid"] for l in veh if l["sysid"] is not None)}


def tlog_growth(seconds: float = 6.0) -> dict:
    a = sh("exec", "swarm-gcs", "stat", "-c", "%s %i", "/mav.tlog").stdout.split()
    time.sleep(seconds)
    b = sh("exec", "swarm-gcs", "stat", "-c", "%s %i", "/mav.tlog").stdout.split()
    return {"size_before": int(a[0]), "size_after": int(b[0]), "inode": int(a[1]),
            "grew": int(b[0]) > int(a[0]),
            "bytes_per_s": round((int(b[0]) - int(a[0])) / seconds, 1)}


def fc_serial_alive(container: str) -> bool:
    """The router's serial link to its flight controller must survive the restart."""
    r = sh("exec", container, "sh", "-c", "ls -l /dev/ttyUSB0 2>/dev/null | wc -l")
    return r.stdout.strip() == "1"


def armed_states() -> dict:
    """Every aircraft must stay disarmed across the switch. Read on the backplane."""
    out = {}
    for pod in ("md1", "md2", "md3", "md4", "hd1"):
        ip = fp.fc_ip(pod)
        r = subprocess.run([str(fp.REPO / ".venv/bin/python"), "-c", ARMED_PROBE, ip],
                           capture_output=True, text=True, timeout=60)
        try:
            out[pod] = json.loads(r.stdout.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            out[pod] = {"error": r.stdout.strip()[-100:] or r.stderr.strip()[-100:]}
    return out


ARMED_PROBE = r'''
import json, sys, time
from pymavlink import mavutil
m = mavutil.mavlink_connection("tcp:%s:5762" % sys.argv[1], source_system=209)
out = {"armed": None, "mode": None}
t = time.time()
while time.time() - t < 12:
    h = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
    if h and h.get_srcComponent() == 1 and h.get_srcSystem() < 250:
        out = {"armed": bool(h.base_mode & 128), "mode": h.custom_mode}
        break
m.close()
print(json.dumps(out))
'''


def g1(args) -> int:
    st = plane()
    rundir = RUNROOT / st["run_id"]
    fanet_gcs = st["nodes"]["gcs"]["ip"]
    order = ["md1", "md2", "md3", "md4", "hd1"] if not args.pods else args.pods
    # MERGE, never overwrite. The bounded procedure switches md1 alone first and the rest
    # afterwards; rewriting this file on the second call would discard md1's recorded argv,
    # which is the only thing a rollback can put back.
    recfile = rundir / "G1-endpoint-switch.json"
    rec = json.loads(recfile.read_text()) if recfile.exists() else {
        "run_id": st["run_id"], "phase": "G-1", "saved": {}, "switched": {}, "checks": {},
        "rolled_back": []}
    rec.update({"ts": fp.now_iso(), "from": f"{MGMT_GCS}:{CTRL_PORT}",
                "to": f"{fanet_gcs}:{CTRL_PORT}"})
    print(f"G-1 trusted GCS endpoint -> FANET   run_id={st['run_id']}")
    print(f"  {MGMT_GCS}:{CTRL_PORT}  ->  {fanet_gcs}:{CTRL_PORT}   pods={order}")

    for pod in order:
        c = aliases.resolve_container(pod, "companion")
        if pod not in rec["saved"]:            # keep the FIRST recording; it is the pre-switch one
            rec["saved"][pod] = {**router_of(c), "container": c}

    for i, pod in enumerate(order):
        c = rec["saved"][pod]["container"]
        want_ip = st["nodes"][pod]["ip"]
        print(f"\n--- {pod} ({c})  expect hub peer {want_ip} ---")
        sw = switch_router(pod, c, fanet_gcs, rec["saved"][pod])
        rec["switched"][pod] = sw
        print(f"  router pid {sw['old_pid']} -> {sw['new_pid']}  ok={sw['ok']}")
        time.sleep(8)

        peers = hub_peers()
        tl = tlog_growth(6)
        arm = armed_states() if args.check_armed else {}
        checks = {
            "router_alive": sw["ok"],
            "argv_only_endpoint_changed": sw.get("new_argv") == sw.get("requested_argv"),
            "fc_serial_alive": fc_serial_alive(c),
            "hub_peer_is_wireless": want_ip in peers["peer_ips"],
            "no_management_peer": not any(p.startswith("10.31.100.") for p in peers["peer_ips"]),
            "no_duplicate_vehicle": len(peers["peer_ips"]) == len(set(peers["peer_ips"])),
            "tlog_growing": tl["grew"],
        }
        if arm:
            checks["all_disarmed"] = all(v.get("armed") is False for v in arm.values())
        rec["checks"][pod] = {"checks": checks, "hub_peers": peers, "tlog": tl, "armed": arm}
        for k, v in checks.items():
            print(f"    {'ok  ' if v else 'FAIL'} {k}")
        print(f"    hub vehicle peers = {peers['peer_ips']} sysids={peers['sysids']}")

        if not all(checks.values()):
            print(f"  !! {pod} failed its checks — restoring the recorded argv and stopping")
            rb = restore_router(pod, c, rec["saved"][pod])
            rec["rolled_back"].append({"pod": pod, **rb})
            print(f"     restored={rb['restored']} pid={rb['pid']}")
            rec["result"] = "ROLLED_BACK"
            break
        if i == 0:
            print("  first aircraft verified; continuing with the rest")
    else:
        rec["result"] = "SWITCHED"

    recfile.write_text(json.dumps(rec, indent=2))
    ev = fp.write_evidence(f"wf-G1-{st['run_id']}", rec)
    print(f"\nVERIFY target=wf-G1 run_id={st['run_id']}")
    print(f"  switched={sorted(rec['switched'])} rolled_back={[r['pod'] for r in rec['rolled_back']]}")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)}")
    print(f"RESULT=WF-G1:{rec['result']}")
    return 0 if rec["result"] == "SWITCHED" else 1


def rollback(args) -> int:
    """Put every router back on the MANAGEMENT endpoint, decided from the runtime.

    Three properties §5 asks for, and the reason each one is not free:

    IDEMPOTENT. A router already dialling the management address is reported as such and left
    alone, so a second rollback passes instead of restarting five healthy processes.

    STATE-INDEPENDENT. The recorded argv is used when a G-1 record exists, because that is
    literally what was running before the switch. When it does not, the argv is reconstructed
    by replacing ONE token — the `-p <addr>:<port>` endpoint — in the router's own current
    command line. That is the exact inverse of what `switch_router` did, and it changes only
    the field whose correct value is in the canonical config; the rest of the argv comes from
    the process itself and is never guessed.

    HONEST ABOUT PARTIALS. Every pod gets a state of its own and the failures are listed. A
    pod with no router at all is NO_ROUTER, not a silent success.
    """
    st = plane_optional()
    rec = recorded_switch(st.get("run_id"))
    saved = rec.get("saved") or {}
    pods = args.pods if getattr(args, "pods", None) else ["md1", "md2", "md3", "md4", "hd1"]
    mgmt = f"-p {MGMT_GCS}:{CTRL_PORT}"
    out: dict = {}

    for pod in pods:
        container = aliases.resolve_container(pod, "companion")
        cur = router_of(container)
        if not cur["argv"]:
            out[pod] = {"state": "NO_ROUTER", "restored": False, "container": container,
                        "why": "no mavlink-routerd process is running in this companion"}
            print(f"  {pod}: NO_ROUTER ({container})")
            continue
        if mgmt in cur["argv"]:
            out[pod] = {"state": "ALREADY_MANAGEMENT", "restored": True,
                        "container": container, "pid": cur["pid"], "argv": cur["argv"]}
            print(f"  {pod}: already on management (pid {cur['pid']})")
            continue

        if pod in saved and mgmt in (saved[pod].get("argv") or ""):
            target_argv, source = saved[pod]["argv"], f"recorded:{rec.get('file')}"
        else:
            m = re.search(rf"-p (\d+\.\d+\.\d+\.\d+):{CTRL_PORT}", cur["argv"])
            if not m:
                out[pod] = {"state": "UNRECOGNISED_ARGV", "restored": False,
                            "container": container, "argv": cur["argv"],
                            "why": f"no '-p <addr>:{CTRL_PORT}' endpoint to replace; refusing "
                                   f"to rewrite a command line whose shape is not the one "
                                   f"this rollback understands"}
                print(f"  {pod}: UNRECOGNISED_ARGV — left running, see evidence")
                continue
            target_argv = cur["argv"].replace(f"-p {m.group(1)}:{CTRL_PORT}", mgmt)
            source = f"reconstructed:replaced {m.group(1)} -> {MGMT_GCS}"

        r = restore_router(pod, container, {"pid": cur["pid"], "argv": target_argv})
        out[pod] = {"state": "RESTORED" if r["restored"] else "RESTORE_FAILED",
                    "restored": r["restored"], "container": container, "pid": r["pid"],
                    "argv": r["argv"], "argv_source": source, "argv_before": cur["argv"]}
        print(f"  {pod}: restored={r['restored']} pid={r['pid']} via {source.split(':')[0]}")

    ok = all(v["restored"] for v in out.values())
    payload = {"ts": fp.now_iso(), "run_id": st.get("run_id"),
               "state_file_present": STATE.exists(),
               "record_used": rec.get("file"), "pods": out,
               "result": "PASS" if ok else "PARTIAL"}
    ev = fp.write_evidence(f"wf-rollback-{st.get('run_id') or fp.stamp()}", payload)
    print(f"EVIDENCE={ev}")
    print(f"RESULT=WF-ROLLBACK:{payload['result']}")
    return 0 if ok else 1


# ---------------------------------------------------------------------------- G-2 read-only

# Runs INSIDE the ground station container as a LOCAL client of the hub (127.0.0.1:14551,
# which the allowlist permits). It never opens :5760 and never touches the backplane: the
# whole point is that these requests leave the GCS on the wireless plane.
#
# Every request names its target_system. Nothing is broadcast — a broadcast would reach five
# aircraft for one question and make "what did this aircraft answer" unanswerable.
G2_PROBE = r'''
import hashlib, json, socket, sys, time
from pymavlink.dialects.v20 import ardupilotmega as mav
from pymavlink import mavutil

PORT, TARGETS = int(sys.argv[1]), [int(x) for x in sys.argv[2].split(",")]
PARAM = sys.argv[3]
ME, MECOMP = 201, 190

sock = socket.create_connection(("127.0.0.1", PORT), timeout=10)
sock.settimeout(0.5)
enc = mav.MAVLink(None, srcSystem=ME, srcComponent=MECOMP)
par = mav.MAVLink(None); par.robust_parsing = True
queue = []

def send(msg):
    raw = msg.pack(enc); sock.sendall(raw); enc.seq = (enc.seq + 1) % 256
    return {"msgid": msg.get_msgId(), "seq": (enc.seq - 1) % 256,
            "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}

def recv(types=None, timeout=6.0):
    end = time.time() + timeout
    while True:
        for i, m in enumerate(queue):
            if types is None or m.get_type() in types:
                return queue.pop(i)
        if time.time() >= end:
            return None
        try:
            chunk = sock.recv(8192)
        except socket.timeout:
            continue
        except OSError:
            return None
        if not chunk:
            return None
        try:
            queue.extend(par.parse_buffer(chunk) or [])
        except mav.MAVError:
            pass

def stamp(m):
    raw = m.get_msgbuf()
    return {"msgid": m.get_msgId(), "seq": m.get_seq(), "src": m.get_srcSystem(),
            "comp": m.get_srcComponent(), "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw)}

out = {}
for tgt in TARGETS:
    r = {"target": tgt, "heartbeat": None, "mode": None, "armed": None,
         "param": None, "cmd_ack": None, "autopilot_version": None,
         "mission_count": None, "mission_item0": None,
         "unexpected_target_responses": 0, "retransmissions": 0}
    t0 = time.time()
    while time.time() - t0 < 15:
        m = recv(["HEARTBEAT"], 3)
        if m is None: continue
        if m.get_srcSystem() == tgt and m.get_srcComponent() == 1:
            r["heartbeat"] = stamp(m); r["mode"] = m.custom_mode
            r["armed"] = bool(m.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
            break
    if r["heartbeat"] is None:
        out[str(tgt)] = r; continue

    # PARAM_REQUEST_READ -> PARAM_VALUE
    t0 = time.time()
    req = send(mav.MAVLink_param_request_read_message(tgt, 1, PARAM.encode(), -1))
    tries = 0
    while time.time() - t0 < 10:
        m = recv(["PARAM_VALUE"], 3)
        if m is None:
            tries += 1; continue
        pid = m.param_id.decode() if isinstance(m.param_id, bytes) else m.param_id
        if pid.strip("\x00") != PARAM: continue
        if m.get_srcSystem() != tgt:
            r["unexpected_target_responses"] += 1; continue
        r["param"] = {"name": PARAM, "value": float(m.param_value),
                      "request": req, "response": stamp(m),
                      "rtt_ms": round((time.time() - t0) * 1000, 2)}
        break
    r["retransmissions"] += tries

    # MAV_CMD_REQUEST_MESSAGE -> COMMAND_ACK (+ the requested message). Non-destructive.
    t0 = time.time()
    creq = send(mav.MAVLink_command_long_message(
        tgt, 1, mavutil.mavlink.MAV_CMD_REQUEST_MESSAGE, 0,
        mavutil.mavlink.MAVLINK_MSG_ID_AUTOPILOT_VERSION, 0, 0, 0, 0, 0, 0))
    while time.time() - t0 < 10:
        m = recv(["COMMAND_ACK", "AUTOPILOT_VERSION"], 3)
        if m is None: continue
        if m.get_srcSystem() != tgt:
            r["unexpected_target_responses"] += 1; continue
        if m.get_type() == "AUTOPILOT_VERSION":
            r["autopilot_version"] = stamp(m)
        elif m.command == mavutil.mavlink.MAV_CMD_REQUEST_MESSAGE:
            r["cmd_ack"] = {"result": m.result, "request": creq, "response": stamp(m),
                            "rtt_ms": round((time.time() - t0) * 1000, 2)}
        if r["cmd_ack"] and r["autopilot_version"]: break

    # mission count + item 0
    MT = mavutil.mavlink.MAV_MISSION_TYPE_MISSION
    t0 = time.time()
    mreq = send(mav.MAVLink_mission_request_list_message(tgt, 1, MT))
    while time.time() - t0 < 8:
        m = recv(["MISSION_COUNT"], 3)
        if m is None: continue
        if m.get_srcSystem() != tgt:
            r["unexpected_target_responses"] += 1; continue
        r["mission_count"] = {"count": m.count, "request": mreq, "response": stamp(m),
                              "rtt_ms": round((time.time() - t0) * 1000, 2)}
        break
    if r["mission_count"] and r["mission_count"]["count"]:
        t0 = time.time()
        ireq = send(mav.MAVLink_mission_request_int_message(tgt, 1, 0, MT))
        while time.time() - t0 < 8:
            m = recv(["MISSION_ITEM_INT", "MISSION_ITEM"], 3)
            if m is None: continue
            if m.get_srcSystem() != tgt:
                r["unexpected_target_responses"] += 1; continue
            r["mission_item0"] = {"seq": m.seq, "command": m.command,
                                  "request": ireq, "response": stamp(m),
                                  "rtt_ms": round((time.time() - t0) * 1000, 2)}
            break
        send(mav.MAVLink_mission_ack_message(tgt, 1, 0, MT))
    out[str(tgt)] = r
sock.close()
print(json.dumps(out))
'''


def g2(args) -> int:
    """GCS -> every aircraft, read-only, over the FANET control channel."""
    import re as _re
    st = plane()
    rundir = RUNROOT / st["run_id"]
    gcs_c = st["nodes"]["gcs"]["container"]
    ipmap = {n: v["ip"] for n, v in st["nodes"].items()}
    sysid = {"md1": 1, "md2": 2, "md3": 3, "md4": 4, "hd1": 5}

    print(f"G-2 GCS read-only MAVLink over the FANET  run_id={st['run_id']}")
    res = fp.run_in(gcs_c, G2_PROBE, str(CTRL_PORT),
                    ",".join(str(sysid[p]) for p in sysid), "SYSID_THISMAV", timeout=300)

    # Route facts per target, measured now — the relay is never assumed.
    routes = {}
    for pod, sid in sysid.items():
        rg = sh("run", "--rm", "--cap-add", "NET_ADMIN", f"--net=container:{gcs_c}",
                "honeydrone/wireless:olsrd", "ip", "route", "get", ipmap[pod])
        nh = _re.search(r"via (\S+)", rg.stdout)
        who = {v: k for k, v in ipmap.items()}.get(nh.group(1)) if nh else "direct"
        pg = sh("run", "--rm", "--cap-add", "NET_ADMIN", f"--net=container:{gcs_c}",
                "honeydrone/wireless:olsrd", "ping", "-c", "3", "-W", "3", ipmap[pod])
        ttl = _re.search(r"ttl=(\d+)", pg.stdout)
        routes[pod] = {"ip": ipmap[pod], "next_hop": who,
                       "route": rg.stdout.strip().splitlines()[0] if rg.stdout else "",
                       "ttl": int(ttl.group(1)) if ttl else None,
                       "hops": 64 - int(ttl.group(1)) + 1 if ttl else None}

    rows, ok_all = [], True
    print(f"\n{'pod':<5}{'sys':<4}{'armed':<7}{'param':<10}{'ack':<5}{'mission':<9}"
          f"{'rtt_ms':<9}{'next_hop':<9}{'hops'}")
    for pod, sid in sysid.items():
        r = (res or {}).get(str(sid), {})
        rt = routes[pod]
        good = bool(r.get("heartbeat") and r.get("param") and r.get("cmd_ack")
                    and r.get("cmd_ack", {}).get("result") == 0
                    and r.get("mission_count") is not None)
        ok_all &= good
        rows.append({"pod": pod, "sysid": sid, "ok": good, "mavlink": r, "route": rt})
        print(f"{pod:<5}{sid:<4}{str(r.get('armed')):<7}"
              f"{str((r.get('param') or {}).get('value')):<10}"
              f"{str((r.get('cmd_ack') or {}).get('result')):<5}"
              f"{str((r.get('mission_count') or {}).get('count')):<9}"
              f"{str((r.get('param') or {}).get('rtt_ms')):<9}"
              f"{str(rt['next_hop']):<9}{rt['hops']}")

    two_hop = [r for r in rows if (r["route"]["hops"] or 0) >= 2 and r["ok"]]
    rec = {"ts": fp.now_iso(), "run_id": st["run_id"], "phase": "G-2", "rows": rows,
           "all_five_ok": ok_all, "two_hop_targets_ok": [r["pod"] for r in two_hop],
           "unexpected_target_responses": sum(
               (r["mavlink"].get("unexpected_target_responses") or 0) for r in rows)}
    (rundir / "G2-gcs-readonly.json").write_text(json.dumps(rec, indent=2))
    ev = fp.write_evidence(f"wf-G2-{st['run_id']}", rec)
    print(f"\nVERIFY target=wf-G2 run_id={st['run_id']}")
    print(f"  read-only success {sum(1 for r in rows if r['ok'])}/5   "
          f"2-hop MAVLink targets ok: {rec['two_hop_targets_ok']}")
    print(f"  unexpected target responses: {rec['unexpected_target_responses']}")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)}")
    print(f"RESULT=WF-G2:{'PASS' if ok_all and two_hop else 'FAIL'}")
    return 0 if (ok_all and two_hop) else 1




# ------------------------------------------------------------------- G-3 relay provenance

def _cap_start(container: str, iface: str, bpf: str, name: str, run_id: str):
    out = RUNROOT / run_id
    out.mkdir(parents=True, exist_ok=True)
    r = sh("run", "-d", "--rm", "--name", f"wf-cap-{name}",
           "--cap-add", "NET_ADMIN", "--cap-add", "NET_RAW",
           f"--net=container:{container}", "--label", f"org.honeydrone.wf_run={run_id}",
           "-v", f"{out}:/cap", "honeydrone/wireless:olsrd",
           "tcpdump", "-i", iface, "-n", "-U", "-s", "0", "-w", f"/cap/{name}.pcap", bpf)
    return {"name": name, "container": container, "iface": iface, "bpf": bpf,
           "started": r.returncode == 0, "pcap": str((out / f"{name}.pcap"))}


def _cap_stop(name: str):
    sh("stop", f"wf-cap-{name}", t=60)


def g3(args) -> int:
    """Prove a MAVLink request/response actually traversed a relay — by frames, not by sysid.

    THE FC-DIRECTION HOP CANNOT BE CAPTURED, and saying so is part of the result. A companion
    reaches its flight controller over `/dev/ttyUSB0`, which socat backs with a unix socket
    (`unix-connect:/sockets/socket.sock`). That is not a network interface and tcpdump cannot
    see it. What stands in its place is the FC's own answer: a PARAM_VALUE carrying the
    aircraft's real parameter can only exist if the request reached the autopilot and it
    replied, and that reply is captured on the way back.
    """
    import hashlib as _h
    st = plane()
    run_id = st["run_id"]
    rundir = RUNROOT / run_id
    gcs = st["nodes"]["gcs"]
    ipmap = {n: v["ip"] for n, v in st["nodes"].items()}
    ip2node = {v: k for k, v in ipmap.items()}
    macs = {n: v["mac"] for n, v in st["nodes"].items()}

    # Choose the target and READ the relay actually in use. Never named in advance.
    target = args.target
    rg = sh("run", "--rm", "--cap-add", "NET_ADMIN", f"--net=container:{gcs['container']}",
            "honeydrone/wireless:olsrd", "ip", "route", "get", ipmap[target])
    m = re.search(r"via (\S+)", rg.stdout)
    if not m:
        print(f"RESULT=WF-G3:NOT_TWO_HOP ({target} is directly reachable)")
        return 1
    relay = ip2node[m.group(1)]
    print(f"G-3 relay provenance   target={target} via relay={relay} (measured now)")
    print(f"  gcs {ipmap['gcs']} ({macs['gcs']})  relay {relay} {ipmap[relay]} "
          f"({macs[relay]})  target {ipmap[target]} ({macs[target]})")

    bpf = f"tcp port {CTRL_PORT}"
    caps = [
        _cap_start(gcs["container"], gcs["iface"], bpf, "gcs-wlan", run_id),
        _cap_start(st["nodes"][relay]["container"], st["nodes"][relay]["iface"], bpf,
                   "relay-wlan", run_id),
        _cap_start(st["nodes"][target]["container"], st["nodes"][target]["iface"], bpf,
                   "target-wlan", run_id),
        # Management interfaces, to show the SAME flow is absent there (G-6 evidence).
        _cap_start(st["nodes"][target]["container"], "eth1", bpf, "target-swarmnet", run_id),
        _cap_start(gcs["container"], "eth0", bpf, "gcs-swarmnet", run_id),
    ]
    time.sleep(3)

    sysid = {"md1": 1, "md2": 2, "md3": 3, "md4": 4, "hd1": 5}[target]
    res = fp.run_in(gcs["container"], G2_PROBE, str(CTRL_PORT), str(sysid),
                    "SYSID_THISMAV", timeout=180)
    time.sleep(3)
    for c in caps:
        _cap_stop(c["name"])
    time.sleep(1)

    # --- correlate ------------------------------------------------------------------------
    want = (res or {}).get(str(sysid), {})
    req_sha = ((want.get("param") or {}).get("request") or {}).get("sha256")
    rsp_sha = ((want.get("param") or {}).get("response") or {}).get("sha256")
    obs = {}
    for c in caps:
        rows = []
        try:
            for (ts, sm, dm, si, di, sp, dp, seq, pl) in mavpcap.read_tcp_l2(c["pcap"]):
                for msgid, msys, body in mavpcap.mav_frames(pl):
                    if msgid not in (mavpcap.MSG_PARAM_REQUEST_READ, mavpcap.MSG_PARAM_VALUE):
                        continue
                    if mavpcap.param_id_of(msgid, body) != "SYSID_THISMAV":
                        continue
                    rows.append({"ts": ts, "src_mac": sm, "dst_mac": dm, "src_ip": si,
                                 "dst_ip": di, "sport": sp, "dport": dp, "tcp_seq": seq,
                                 "msgid": msgid, "mav_sysid": msys,
                                 "payload_sha256": _h.sha256(pl).hexdigest(),
                                 "src_node": ip2node.get(si), "dst_node": ip2node.get(di),
                                 "src_mac_node": {v: k for k, v in macs.items()}.get(sm),
                                 "dst_mac_node": {v: k for k, v in macs.items()}.get(dm)})
        except (ValueError, FileNotFoundError) as e:
            rows = [{"error": str(e)}]
        obs[c["name"]] = rows

    def has(point, msgid, smac=None, dmac=None):
        return [r for r in obs.get(point, [])
                if r.get("msgid") == msgid
                and (smac is None or r.get("src_mac") == smac)
                and (dmac is None or r.get("dst_mac") == dmac)]

    REQ, VAL = mavpcap.MSG_PARAM_REQUEST_READ, mavpcap.MSG_PARAM_VALUE
    checks = {
        "request_left_gcs": bool(has("gcs-wlan", REQ, smac=macs["gcs"])),
        "request_seen_at_relay_from_gcs": bool(has("relay-wlan", REQ, smac=macs["gcs"],
                                                   dmac=macs[relay])),
        "request_forwarded_by_relay": bool(has("relay-wlan", REQ, smac=macs[relay],
                                               dmac=macs[target])),
        "request_arrived_at_target": bool(has("target-wlan", REQ, dmac=macs[target])),
        "response_left_target": bool(has("target-wlan", VAL, smac=macs[target])),
        "response_forwarded_by_relay": bool(has("relay-wlan", VAL, smac=macs[relay])),
        "response_arrived_at_gcs": bool(has("gcs-wlan", VAL, dmac=macs["gcs"])),
        "fc_answered_with_real_value": (want.get("param") or {}).get("value") == float(sysid),
        "no_direct_gcs_to_target_l2": not has("gcs-wlan", REQ, smac=macs["gcs"],
                                              dmac=macs[target]),
        "flow_absent_on_target_swarmnet": not obs.get("target-swarmnet"),
        "flow_absent_on_gcs_swarmnet": not obs.get("gcs-swarmnet"),
    }
    rec = {"ts": fp.now_iso(), "run_id": run_id, "phase": "G-3", "target": target,
           "relay": relay, "relay_selected_by": "ip route get at test time",
           "addresses": {"gcs": {"ip": ipmap["gcs"], "mac": macs["gcs"]},
                         "relay": {"ip": ipmap[relay], "mac": macs[relay]},
                         "target": {"ip": ipmap[target], "mac": macs[target]}},
           "mavlink": want, "request_sha256": req_sha, "response_sha256": rsp_sha,
           "captures": caps, "observations": obs, "checks": checks,
           "fc_direction_capture": "NOT_CAPTURABLE: the companion reaches its FC over "
                                   "/dev/ttyUSB0 backed by a unix socket, which is not a "
                                   "network interface; the FC's own PARAM_VALUE is the "
                                   "evidence that the request reached the autopilot"}
    (rundir / "G3-provenance.json").write_text(json.dumps(rec, indent=2))
    with open(rundir / "G3-provenance.jsonl", "w") as fh:
        for point, rows in obs.items():
            for r in rows:
                fh.write(json.dumps({"point": point, **r}) + "\n")

    print(f"\n  frames observed per capture point (PARAM_REQUEST_READ / PARAM_VALUE):")
    for k, v in obs.items():
        print(f"    {k:<18} {len(v)}")
    print()
    for k, v in checks.items():
        print(f"  {'ok  ' if v else 'FAIL'} {k}")
    ok = all(checks.values())
    ev = fp.write_evidence(f"wf-G3-{run_id}", rec)
    print(f"\nVERIFY target=wf-G3 run_id={run_id}")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)} + {(rundir/'G3-provenance.jsonl').relative_to(fp.REPO)}")
    print(f"RESULT=WF-G3:{'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1




# --------------------------------------------------- G-4 / G-5 / G-6: separation & ingress

# The ingress container is the Debian tooling image and has NO python3 — the probes below
# cannot run in it. They run in a sidecar that SHARES ITS NETWORK NAMESPACE and does carry
# pymavlink, so the vantage is the attacker's while the interpreter is somebody else's.
#
# This mattered: the first G-5 run reported all four ports UNREACHED on all five drones, which
# read like isolation working. It was not — `docker exec` had simply failed to find python3
# and the harness turned "the probe never ran" into "the port did not answer". The ports were
# in fact reachable. A measurement that cannot execute must never be recorded as a negative
# result.
ATT_IMAGE = "honeydrone/attacker-sidecar:py312"


def run_in_netns_of(container: str, source: str, *argv: str, timeout: int = 300) -> dict:
    r = subprocess.run(["bash", str(fp.REPO / "scripts/dockerw.sh"), "run", "--rm", "-i",
                        f"--net=container:{container}", ATT_IMAGE, "python3", "-", *argv],
                       input=source, capture_output=True, text=True, timeout=timeout)
    for line in reversed(r.stdout.splitlines()):
        if line.strip().startswith("{"):
            return json.loads(line)
    return {"error": f"probe produced no JSON (rc={r.returncode}) "
                     f"stderr={r.stderr.strip()[:200]!r}"}


ATT_PROBE = r'''
import json, socket, sys, time
out = {"ports": {}, "mavlink": None}
targets = json.loads(sys.argv[1])          # {node: ip}
for node, ip in targets.items():
    out["ports"][node] = {}
    for port in (22, 554, 3000, 5760):
        e = {"state": None, "banner": None}
        try:
            s = socket.create_connection((ip, port), timeout=6)
            e["state"] = "LISTEN_AND_REACHED"
            s.settimeout(3)
            try:
                b = s.recv(96)
                e["banner"] = b.decode("latin-1", "replace").strip()[:80] or None
            except OSError:
                pass
            s.close()
        except OSError as ex:
            e["state"] = "UNREACHED"; e["banner"] = f"{type(ex).__name__}"
        out["ports"][node][port] = e
print(json.dumps(out))
'''

ATT_MAV = r'''
import json, sys, time
from pymavlink import mavutil
ip, param = sys.argv[1], sys.argv[2]
out = {"heartbeat": False, "sysid": None, "param": None, "rtt_ms": None, "error": None}
try:
    m = mavutil.mavlink_connection("tcp:%s:5760" % ip, source_system=211)
except Exception as e:
    out["error"] = str(e); print(json.dumps(out)); sys.exit(0)
try:
    t = time.time(); hb = None
    while time.time() - t < 15:
        x = m.recv_match(type="HEARTBEAT", blocking=True, timeout=3)
        if x and x.get_srcSystem() not in (211, 255) and x.get_srcComponent() == 1:
            hb = x; break
    if hb is None:
        out["error"] = "no aircraft HEARTBEAT"; print(json.dumps(out)); sys.exit(0)
    out["heartbeat"] = True; out["sysid"] = hb.get_srcSystem()
    t0 = time.time()
    m.mav.param_request_read_send(hb.get_srcSystem(), hb.get_srcComponent(), param.encode(), -1)
    while time.time() - t0 < 10:
        x = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=3)
        if x is None: continue
        pid = x.param_id.decode() if isinstance(x.param_id, bytes) else x.param_id
        if pid.strip("\x00") == param:
            out["param"] = {"name": param, "value": float(x.param_value)}
            out["rtt_ms"] = round((time.time() - t0) * 1000, 2); break
finally:
    m.close()
print(json.dumps(out))
'''


def g456(args) -> int:
    import hashlib as _h
    st = plane()
    run_id = st["run_id"]; rundir = RUNROOT / run_id
    gcs = st["nodes"]["gcs"]; att = st["nodes"]["att"]
    ipmap = {n: v["ip"] for n, v in st["nodes"].items()}
    drones = {n: ipmap[n] for n in ("md1", "md2", "md3", "md4", "hd1")}
    rec = {"ts": fp.now_iso(), "run_id": run_id, "phase": "G-4/5/6"}

    # ---- G-4: the test request must exist on TCP 14551 and NOT on UDP 14550 --------------
    print("G-4 instrumentation separation (UDP 14550 must not carry the test request)")
    c_udp = _cap_start(gcs["container"], "eth0", "udp port 14550", "gcs-udp14550", run_id)
    c_tcp = _cap_start(gcs["container"], gcs["iface"], f"tcp port {CTRL_PORT}",
                       "gcs-tcp14551", run_id)
    time.sleep(3)
    probe = fp.run_in(gcs["container"], G2_PROBE, str(CTRL_PORT), "3", "SYSID_THISMAV",
                      timeout=180)
    time.sleep(3)
    _cap_stop(c_udp["name"]); _cap_stop(c_tcp["name"])
    time.sleep(1)

    REQ = mavpcap.MSG_PARAM_REQUEST_READ
    tcp_reqs, udp_reqs = [], []
    for (ts, sm, dm, si, di, sp, dp, seq, pl) in mavpcap.read_tcp_l2(c_tcp["pcap"]):
        for msgid, msys, body in mavpcap.mav_frames(pl):
            if msgid == REQ and mavpcap.param_id_of(msgid, body) == "SYSID_THISMAV":
                tcp_reqs.append({"ts": ts, "sha256": _h.sha256(pl).hexdigest(),
                                 "src_ip": si, "dst_ip": di})
    for (ts, si, di, sp, dp, pl) in mavpcap.read_udp_payloads(c_udp["pcap"]):
        for msgid, msys, body in mavpcap.mav_frames(pl):
            if msgid == REQ and mavpcap.param_id_of(msgid, body) == "SYSID_THISMAV":
                udp_reqs.append({"ts": ts, "src_ip": si, "dst_ip": di,
                                 "sha256": _h.sha256(pl).hexdigest()})
    rec["g4"] = {"tcp14551_requests": len(tcp_reqs), "udp14550_requests": len(udp_reqs),
                 "tcp_samples": tcp_reqs[:3], "udp_samples": udp_reqs[:3],
                 "captures": [c_udp, c_tcp],
                 "probe_param": ((probe or {}).get("3") or {}).get("param")}
    print(f"  PARAM_REQUEST_READ(SYSID_THISMAV) on TCP 14551: {len(tcp_reqs)}")
    print(f"  same request on UDP 14550                     : {len(udp_reqs)}")

    # ---- G-5: attacker ingress ------------------------------------------------------------
    print("\nG-5 external attacker ingress (read-only; no attack logic)")
    listeners = {}
    for n, ip in drones.items():
        c = st["nodes"][n]["container"]
        r = sh("run", "--rm", "--cap-add", "NET_ADMIN", f"--net=container:{c}",
               "honeydrone/wireless:olsrd", "sh", "-c",
               "ss -lnt 2>/dev/null | awk 'NR>1{print $4}'")
        listeners[n] = sorted(set(r.stdout.split()))
    reach = run_in_netns_of(att["container"], ATT_PROBE, json.dumps(drones), timeout=420)
    if reach.get("error"):
        print(f"  !! attacker probe did not run: {reach['error']}")
    table = {}
    for n in drones:
        table[n] = {}
        for port in (22, 554, 3000, 5760):
            got = ((reach or {}).get("ports", {}).get(n, {}) or {}).get(str(port)) or \
                  ((reach or {}).get("ports", {}).get(n, {}) or {}).get(port) or {}
            binds = [b for b in listeners[n] if b.endswith(f":{port}")]
            if got.get("state") == "LISTEN_AND_REACHED":
                state = "LISTEN_AND_REACHED"
            elif not binds:
                state = "NOT_LISTENING"
            elif all(b.startswith("127.") for b in binds):
                state = "WRONG_BIND_ADDRESS"
            else:
                state = "LISTEN_BUT_UNREACHED"
            table[n][port] = {"state": state, "bind": binds, "banner": got.get("banner")}
    for n in drones:
        print(f"  {n:<4} " + "  ".join(f"{p}:{table[n][p]['state']}" for p in (22, 554, 3000, 5760)))

    mav = run_in_netns_of(att["container"], ATT_MAV, drones["md1"], "SYSID_THISMAV",
                          timeout=180)
    print(f"  attacker -> md1 TCP 5760 read-only: hb={mav.get('heartbeat')} "
          f"sysid={mav.get('sysid')} param={(mav.get('param') or {}).get('value')} "
          f"rtt={mav.get('rtt_ms')}ms")

    rt = sh("run", "--rm", "--cap-add", "NET_ADMIN", f"--net=container:{att['container']}",
            "honeydrone/wireless:olsrd", "ip", "route", "show").stdout
    ifs = sh("run", "--rm", "--cap-add", "NET_ADMIN", f"--net=container:{att['container']}",
             "honeydrone/wireless:olsrd", "ip", "-o", "-4", "addr", "show").stdout
    fwd = sh("exec", att["container"], "cat", "/proc/sys/net/ipv4/ip_forward").stdout.strip()
    isolation = {
        "no_management_interface": "10.31." not in ifs,
        "no_10_31_route": "10.31." not in rt,
        "no_default_route": "default" not in rt,
        "ip_forward_zero": fwd == "0",
        "all_drone_routes_via_gcs": all(f"{ip} via {ipmap['gcs']}" in rt for ip in drones.values()),
    }
    rec["g5"] = {"reachability": table, "listeners": listeners, "mavlink_5760": mav,
                 "routes": rt.strip().splitlines(), "addrs": ifs.strip().splitlines(),
                 "ip_forward": fwd, "isolation": isolation}
    for k, v in isolation.items():
        print(f"  {'ok  ' if v else 'FAIL'} {k}")

    # ---- G-6: was the attacker ever chosen as somebody's relay? ---------------------------
    relay_uses = []
    for n in drones:
        c = st["nodes"][n]["container"]
        r = sh("run", "--rm", "--cap-add", "NET_ADMIN", f"--net=container:{c}",
               "honeydrone/wireless:olsrd", "ip", "route", "show")
        if f"via {att['ip']}" in r.stdout:
            relay_uses.append(n)
    rec["g6"] = {"attacker_used_as_relay_by": relay_uses,
                 "gcs_swarmnet_scientific_frames": rec["g4"]["udp14550_requests"]}
    print(f"\nG-6 attacker chosen as a relay by: {relay_uses or 'nobody'}")

    checks = {
        "test_request_on_tcp14551": len(tcp_reqs) > 0,
        "test_request_absent_from_udp14550": len(udp_reqs) == 0,
        "attacker_reaches_5760": any(table[n][5760]["state"] == "LISTEN_AND_REACHED"
                                     for n in drones),
        "attacker_mavlink_roundtrip": bool(mav.get("param")),
        "attacker_isolated": all(isolation.values()),
        "attacker_never_a_relay": not relay_uses,
    }
    rec["checks"] = checks
    (rundir / "G456-separation-ingress.json").write_text(json.dumps(rec, indent=2))
    ev = fp.write_evidence(f"wf-G456-{run_id}", rec)
    print()
    for k, v in checks.items():
        print(f"  {'ok  ' if v else 'FAIL'} {k}")
    ok = all(checks.values())
    print(f"\nVERIFY target=wf-G456 run_id={run_id}")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)}")
    print(f"RESULT=WF-G456:{'PASS' if ok else 'PARTIAL'}")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("g1", help="switch the trusted GCS endpoint onto the FANET")
    p1.add_argument("--pods", nargs="*")
    p1.add_argument("--check-armed", action="store_true", default=True)
    sub.add_parser("g2", help="GCS read-only MAVLink to all five, over the FANET")
    sub.add_parser("g456", help="instrumentation separation, attacker ingress, bypass check")
    p3 = sub.add_parser("g3", help="relay provenance for one 2-hop target")
    p3.add_argument("--target", default="md3")
    sub.add_parser("rollback", help="restore every router from the recorded argv")
    a = ap.parse_args()
    return {"g1": g1, "g2": g2, "g3": g3, "g456": g456,
            "rollback": rollback}[a.cmd](a)





if __name__ == "__main__":
    sys.exit(main())
