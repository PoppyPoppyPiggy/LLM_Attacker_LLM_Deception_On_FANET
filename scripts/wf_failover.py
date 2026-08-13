#!/usr/bin/env python3
"""H-1..H-5 — take one relay's radio down and measure what OLSR and MAVLink do. `make wf-fail`

WHAT THIS IS, IN THE WORDS THE RESULT MAY USE
"a route-change and recovery test caused by downing the wireless interface of the selected
relay node". It is NOT topology change from flight, NOT selective RF attenuation of one link,
NOT an outdoor FANET failure and NOT jamming. Those would each need a different mechanism and
none of them is what happens here.

WHAT IS AND IS NOT TOUCHED
Exactly one thing changes: `ip link set <iface> down` inside the relay's namespace. The relay
container keeps running, its olsrd and mavlink-router are never signalled, wmediumd is not
restarted, no static route or NAT is added, and no coordinate, transmit power, path-loss
exponent or OLSR timer is altered. Changing any of those to make the result come out would
make the result INVALID, not better.

THREE TIMES, MEASURED SEPARATELY, BECAUSE THEY ARE DIFFERENT QUESTIONS
  route convergence   the interface going down -> a replacement route installed
  service outage      last good MAVLink answer -> first recovered MAVLink answer
  packet loss         requests in the outage window that were never answered
A single "recovery time" would hide which layer was slow.

TCP CONTINUITY IS REPORTED, NOT ASSUMED. The control link is TCP; a relay loss can either be
ridden out by retransmission or end the connection and force the router to redial. Those are
different outcomes for an experiment that runs over this link, so the connection identity is
sampled throughout and a reconnect is reported as a reconnect.

FORWARD AND REVERSE MAY DIFFER. OLSR chooses per node; the path back is not required to mirror
the path out. Both are recorded and neither is forced.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import subprocess
import sys
import time

import fanet_probe as fp
import mavpcap

RUNROOT = fp.REPO / "logs/wf"
STATE = RUNROOT / "plane-state.json"
IMAGE = "honeydrone/wireless:olsrd"
CTRL_PORT = 14551
SYSID = {"md1": 1, "md2": 2, "md3": 3, "md4": 4, "hd1": 5}


def sh(*a, t: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(fp.REPO / "scripts/dockerw.sh"), *a],
                          capture_output=True, text=True, timeout=t)


def na(container: str, *a, t: int = 120) -> subprocess.CompletedProcess:
    return sh("run", "--rm", "--cap-add", "NET_ADMIN", "--cap-add", "NET_RAW",
              f"--net=container:{container}", IMAGE, *a, t=t)


def plane() -> dict:
    return json.loads(STATE.read_text())


def neighbours(st: dict) -> dict:
    mac2 = {v["mac"]: k for k, v in st["nodes"].items()}
    out = {}
    for n, v in st["nodes"].items():
        d = na(v["container"], "iw", "dev", v["iface"], "station", "dump").stdout
        out[n] = sorted(mac2.get(l.split()[1], l.split()[1])
                        for l in d.splitlines() if l.startswith("Station "))
    return out


def next_hop(st: dict, target: str) -> tuple[str | None, str]:
    ip2 = {v["ip"]: k for k, v in st["nodes"].items()}
    r = na(st["nodes"]["gcs"]["container"], "ip", "route", "get", st["nodes"][target]["ip"])
    line = r.stdout.strip().splitlines()[0] if r.stdout.strip() else ""
    m = re.search(r"via (\S+)", line)
    return (ip2.get(m.group(1)) if m else None), line


def hops_from(adj: dict, src: str) -> dict:
    seen, q = {src: 0}, [src]
    while q:
        x = q.pop(0)
        for y in adj.get(x, []):
            if y not in seen:
                seen[y] = seen[x] + 1
                q.append(y)
    return seen


def select_target(st: dict) -> dict:
    """H-1. Pick the 2-hop target and the relay in use — both measured, neither hardcoded.

    Preference: among the candidates that still have an alternative once their current relay's
    radio is gone, take the one whose relay loss costs the fewest other nodes. Downing the most
    connected node would test the same mechanism while disturbing everything else, and the
    resulting numbers would be about the disturbance rather than about the reroute.
    """
    adj = neighbours(st)
    cands = []
    for target in ("md3", "md4"):
        relay, line = next_hop(st, target)
        if relay is None:
            continue
        adj_wo = {n: [p for p in ps if p != relay] for n, ps in adj.items() if n != relay}
        reach = hops_from(adj_wo, "gcs")
        alt_paths = [p for p in adj.get(target, []) if p != relay and p in adj.get("gcs", [])]
        # Everything other than the relay itself that stops being reachable from the GCS.
        collateral = sorted({n for n in adj if n not in (relay,) and n != "gcs"} - set(reach))
        cands.append({"target": target, "relay": relay, "route_line": line,
                      "alternative_relays": alt_paths,
                      "target_reachable_without_relay": target in reach,
                      "target_hops_without_relay": reach.get(target),
                      "collateral_unreachable": collateral,
                      "collateral_count": len(collateral)})
    usable = [c for c in cands if c["target_reachable_without_relay"] and c["alternative_relays"]]
    chosen = sorted(usable, key=lambda c: (c["collateral_count"], c["target"]))[0] \
        if usable else None
    return {"adjacency": adj, "candidates": cands, "chosen": chosen}


# Runs in the GCS container: one read-only PARAM exchange per second, each stamped, so the
# outage window is bounded by measurements rather than by a guess.
SAMPLER = r'''
import hashlib, json, socket, sys, time
from pymavlink.dialects.v20 import ardupilotmega as mav
from pymavlink import mavutil

PORT, TGT, PARAM, SECS = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], float(sys.argv[4])
ME, MECOMP = 202, 190
samples = []
sock = None
conn_id = 0

def connect():
    global sock, conn_id
    try:
        if sock: sock.close()
    except OSError: pass
    s = socket.create_connection(("127.0.0.1", PORT), timeout=5)
    s.settimeout(0.4)
    conn_id += 1
    return s

sock = connect()
enc = mav.MAVLink(None, srcSystem=ME, srcComponent=MECOMP)
par = mav.MAVLink(None); par.robust_parsing = True
q = []
end = time.time() + SECS
while time.time() < end:
    t0 = time.monotonic(); wall = time.time()
    rec = {"t_mono": round(t0, 4), "t_wall": wall, "conn": conn_id,
           "ok": False, "rtt_ms": None, "value": None, "req_sha": None, "rsp_sha": None}
    try:
        msg = mav.MAVLink_param_request_read_message(TGT, 1, PARAM.encode(), -1)
        raw = msg.pack(enc); enc.seq = (enc.seq + 1) % 256
        sock.sendall(raw)
        rec["req_sha"] = hashlib.sha256(raw).hexdigest()
        rec["req_seq"] = (enc.seq - 1) % 256
        deadline = time.monotonic() + 0.9
        while time.monotonic() < deadline:
            for i, m in enumerate(q):
                if m.get_type() == "PARAM_VALUE" and m.get_srcSystem() == TGT:
                    pid = m.param_id.decode() if isinstance(m.param_id, bytes) else m.param_id
                    if pid.strip("\x00") == PARAM:
                        q.pop(i)
                        rec.update(ok=True, value=float(m.param_value),
                                   rtt_ms=round((time.monotonic() - t0) * 1000, 2),
                                   rsp_sha=hashlib.sha256(m.get_msgbuf()).hexdigest(),
                                   rsp_seq=m.get_seq())
                        break
            if rec["ok"]: break
            try:
                chunk = sock.recv(8192)
            except socket.timeout:
                continue
            except OSError:
                rec["error"] = "link reset"; break
            if not chunk:
                rec["error"] = "link closed"; break
            try: q.extend(par.parse_buffer(chunk) or [])
            except mav.MAVError: pass
    except OSError as e:
        rec["error"] = "%s: %s" % (type(e).__name__, e)
        try: sock = connect(); par = mav.MAVLink(None); par.robust_parsing = True; q = []
        except OSError as e2: rec["error"] += " | reconnect failed: %s" % e2
    samples.append(rec)
    time.sleep(max(0.0, 1.0 - (time.monotonic() - t0)))
print(json.dumps({"samples": samples, "connections_used": conn_id}))
'''


def _cap(container, iface, bpf, name, run_id):
    out = RUNROOT / run_id
    r = sh("run", "-d", "--rm", "--name", f"wf-cap-{name}", "--cap-add", "NET_ADMIN",
           "--cap-add", "NET_RAW", f"--net=container:{container}",
           "--label", f"org.honeydrone.wf_run={run_id}", "-v", f"{out}:/cap", IMAGE,
           "tcpdump", "-i", iface, "-n", "-U", "-s", "0", "-w", f"/cap/{name}.pcap", bpf)
    return {"name": name, "container": container, "iface": iface,
            "pcap": str(out / f"{name}.pcap"), "started": r.returncode == 0}


def run(args) -> int:
    st = plane()
    rid = st["run_id"]
    rundir = RUNROOT / rid
    N = st["nodes"]
    gcs = N["gcs"]

    sel = select_target(st)
    if not sel["chosen"]:
        rec = {"phase": "H-1", "result": "BLOCKED", "reason":
               "no 2-hop target retains an alternative relay; not adjusting topology to create one",
               "candidates": sel["candidates"]}
        (rundir / "H1-selection.json").write_text(json.dumps(rec, indent=2))
        print("RESULT=WF-H:BLOCKED (no alternative path exists)")
        return 1
    ch = sel["chosen"]
    target, relay = ch["target"], ch["relay"]
    print(f"H-1 selection   target={target}  current relay={relay}")
    print(f"  route: {ch['route_line']}")
    print(f"  alternative relays if {relay}'s radio goes: {ch['alternative_relays']}")
    print(f"  predicted hops to {target} without {relay}: {ch['target_hops_without_relay']}")
    print(f"  collateral (nodes the GCS would lose): {ch['collateral_unreachable'] or 'none'}")
    for c in sel["candidates"]:
        print(f"    considered {c['target']} via {c['relay']}: alt={c['alternative_relays']} "
              f"collateral={c['collateral_count']}")

    # --- captures: gcs, target, current relay, and every possible alternative relay ---------
    bpf = f"tcp port {CTRL_PORT}"
    points = [("gcs-wlan", gcs["container"], gcs["iface"]),
              ("target-wlan", N[target]["container"], N[target]["iface"]),
              ("relay-wlan", N[relay]["container"], N[relay]["iface"])]
    for alt in ch["alternative_relays"]:
        points.append((f"alt-{alt}-wlan", N[alt]["container"], N[alt]["iface"]))
    points += [("gcs-swarmnet", gcs["container"], "eth0"),
               ("target-swarmnet", N[target]["container"], "eth1")]
    caps = [_cap(c, i, bpf, f"H-{n}", rid) for n, c, i in points]
    time.sleep(3)

    # --- H-2 baseline, H-3 failure, H-5 restore, all inside one sampler window -------------
    secs = args.baseline + args.outage + args.recover
    print(f"\nH-2/3/5  sampling 1 Hz for {secs:.0f}s "
          f"(baseline {args.baseline:.0f}s, down {args.outage:.0f}s, restored {args.recover:.0f}s)")

    import threading
    box = {}

    def sample():
        box["res"] = fp.run_in(gcs["container"], SAMPLER, str(CTRL_PORT), str(SYSID[target]),
                               "SYSID_THISMAV", str(secs), timeout=int(secs) + 120)
    th = threading.Thread(target=sample)
    th.start()
    time.sleep(args.baseline)

    # --- H-3: exactly one interface goes down ----------------------------------------------
    t_down_mono = time.monotonic()
    t_down_wall = time.time()
    r = na(N[relay]["container"], "ip", "link", "set", N[relay]["iface"], "down")
    print(f"  [{time.strftime('%H:%M:%S')}] {relay}:{N[relay]['iface']} DOWN "
          f"(rc={r.returncode}) {r.stderr.strip()[:80]}")

    route_evo = []
    t0 = time.monotonic()
    new_hop_at = None
    while time.monotonic() - t0 < args.outage:
        nh, line = next_hop(st, target)
        route_evo.append({"t_since_down": round(time.monotonic() - t_down_mono, 2),
                          "next_hop": nh, "line": line})
        if nh and nh != relay and new_hop_at is None:
            new_hop_at = time.monotonic() - t_down_mono
            print(f"  route convergence: new next hop {nh} at "
                  f"+{new_hop_at:.2f}s")
        time.sleep(1.0)

    # --- H-5: restore the interface, using the recorded values -----------------------------
    print(f"  [{time.strftime('%H:%M:%S')}] restoring {relay}:{N[relay]['iface']}")
    restore = []
    sc = json.loads((fp.REPO / "config/wireless_scenario.yaml").read_text().replace("\t", " ")) \
        if False else None
    import yaml
    sc = yaml.safe_load((fp.REPO / "config/wireless_scenario.yaml").read_text())
    rr = sc["radio"]
    basic = ",".join(str(x) for x in rr["rates_legacy_24"] if x in (6, 12, 24))
    for label, cmd in [
            ("addr", ("ip", "link", "set", N[relay]["iface"], "address", N[relay]["mac"])),
            ("up", ("ip", "link", "set", N[relay]["iface"], "up")),
            ("join", ("iw", "dev", N[relay]["iface"], "ibss", "join", rr["ssid"],
                      str(rr["frequency_mhz"]), "fixed-freq", rr["bssid"],
                      "basic-rates", basic)),
            ("ip", ("ip", "addr", "add", f"{N[relay]['ip']}/{sc['network']['prefix_len']}",
                    "dev", N[relay]["iface"]))]:
        rr_ = na(N[relay]["container"], *cmd)
        ok = rr_.returncode == 0 or "File exists" in rr_.stderr or "Busy" in rr_.stderr
        restore.append({"step": label, "ok": ok, "detail": rr_.stderr.strip()[:120]})
    t_up_mono = time.monotonic()
    print(f"    restore steps: {[(x['step'], x['ok']) for x in restore]}")

    t0 = time.monotonic()
    while time.monotonic() - t0 < args.recover:
        nh, line = next_hop(st, target)
        route_evo.append({"t_since_down": round(time.monotonic() - t_down_mono, 2),
                          "t_since_up": round(time.monotonic() - t_up_mono, 2),
                          "next_hop": nh, "line": line, "phase": "restored"})
        time.sleep(2.0)

    th.join()
    for c in caps:
        sh("stop", f"wf-cap-{c['name']}", t=60)
    time.sleep(1)

    # --- timings ----------------------------------------------------------------------------
    res = box.get("res") or {}
    samples = res.get("samples", [])
    for s in samples:
        s["t_rel_down"] = round(s["t_wall"] - t_down_wall, 2)
    before = [s for s in samples if s["t_rel_down"] < 0]
    during = [s for s in samples if 0 <= s["t_rel_down"] < args.outage]
    after = [s for s in samples if s["t_rel_down"] >= args.outage]
    last_ok = max([s["t_rel_down"] for s in samples if s["ok"] and s["t_rel_down"] < 0],
                  default=None)
    first_recov = min([s["t_rel_down"] for s in samples if s["ok"] and s["t_rel_down"] > 0],
                      default=None)
    outage = round(first_recov - last_ok, 2) if (last_ok is not None
                                                 and first_recov is not None) else None
    timings = {
        "route_convergence_s": round(new_hop_at, 2) if new_hop_at else None,
        "mavlink_service_outage_s": outage,
        "last_good_before_s": last_ok, "first_recovered_after_s": first_recov,
        "packet_loss_count": sum(1 for s in during if not s["ok"]),
        "requests_during_window": len(during),
        "baseline_ok": sum(1 for s in before if s["ok"]), "baseline_n": len(before),
        "after_ok": sum(1 for s in after if s["ok"]), "after_n": len(after),
        "tcp_connections_used": res.get("connections_used"),
        "tcp_reconnected": (res.get("connections_used") or 1) > 1,
        "baseline_rtt_ms": [s["rtt_ms"] for s in before if s["ok"]][-5:],
        "recovered_rtt_ms": [s["rtt_ms"] for s in after if s["ok"]][:5],
    }

    # --- H-4 provenance across the three phases ---------------------------------------------
    macs = {n: v["mac"] for n, v in N.items()}
    mac2 = {v: k for k, v in macs.items()}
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
                    rows.append({"ts": ts, "t_rel_down": round(ts - t_down_wall, 2),
                                 "src_mac": sm, "dst_mac": dm, "src_ip": si, "dst_ip": di,
                                 "sport": sp, "dport": dp, "tcp_seq": seq, "msgid": msgid,
                                 "mav_sysid": msys,
                                 "payload_sha256": hashlib.sha256(pl).hexdigest(),
                                 "src_node": mac2.get(sm), "dst_node": mac2.get(dm)})
        except (ValueError, FileNotFoundError) as e:
            rows = [{"error": str(e)}]
        obs[c["name"]] = rows

    def phase(rows, lo, hi):
        return [r for r in rows if isinstance(r.get("t_rel_down"), (int, float))
                and lo <= r["t_rel_down"] < hi]

    relay_rows = obs.get("H-relay-wlan", [])
    alt_names = [f"H-alt-{a}-wlan" for a in ch["alternative_relays"]]
    alt_during = list(itertools.chain.from_iterable(
        phase(obs.get(a, []), 2, args.outage) for a in alt_names))
    checks = {
        "before_traffic_through_original_relay": bool(phase(relay_rows, -args.baseline, 0)),
        "relay_frames_stop_after_down": not phase(relay_rows, 3, args.outage),
        "alternative_relay_carries_flow": bool(alt_during),
        "target_answered_after_reroute": timings["first_recovered_after_s"] is not None,
        "route_changed": new_hop_at is not None,
        "no_scientific_flow_on_gcs_swarmnet": not obs.get("H-gcs-swarmnet"),
        "no_scientific_flow_on_target_swarmnet": not obs.get("H-target-swarmnet"),
        "recovered_after_restore": timings["after_ok"] > 0,
    }

    rec = {"ts": fp.now_iso(), "run_id": rid, "phase": "H-1..H-5",
           "description": "route change and recovery caused by downing the selected relay's "
                          "wireless interface. NOT flight-induced topology change, NOT "
                          "per-link RF attenuation, NOT an outdoor failure, NOT jamming.",
           "selection": sel, "target": target, "relay": relay,
           "t_down_wall": t_down_wall, "route_evolution": route_evo,
           "restore_steps": restore, "timings": timings, "checks": checks,
           "samples": samples, "captures": caps,
           "observation_counts": {k: len(v) for k, v in obs.items()}}
    (rundir / "H-failover.json").write_text(json.dumps(rec, indent=2))
    with open(rundir / "H-provenance.jsonl", "w") as fh:
        for point, rows in obs.items():
            for r in rows:
                fh.write(json.dumps({"point": point, **r}) + "\n")

    print(f"\n  route convergence      : {timings['route_convergence_s']} s")
    print(f"  MAVLink service outage : {timings['mavlink_service_outage_s']} s "
          f"(last good {timings['last_good_before_s']}s, first recovered "
          f"{timings['first_recovered_after_s']}s)")
    print(f"  packet loss in window  : {timings['packet_loss_count']}/"
          f"{timings['requests_during_window']}")
    print(f"  baseline ok            : {timings['baseline_ok']}/{timings['baseline_n']}   "
          f"after restore: {timings['after_ok']}/{timings['after_n']}")
    print(f"  TCP connections used   : {timings['tcp_connections_used']} "
          f"(reconnected: {timings['tcp_reconnected']})")
    print(f"  frames per capture point: { {k: len(v) for k, v in obs.items()} }")
    print()
    for k, v in checks.items():
        print(f"  {'ok  ' if v else 'FAIL'} {k}")

    ok = all(checks.values())
    ev = fp.write_evidence(f"wf-H-{rid}", rec)
    print(f"\nVERIFY target=wf-H run_id={rid}")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)} + "
          f"{(rundir / 'H-provenance.jsonl').relative_to(fp.REPO)}")
    print(f"RESULT=WF-H:{'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", type=float, default=15.0)
    ap.add_argument("--outage", type=float, default=30.0)
    ap.add_argument("--recover", type=float, default=45.0)
    return run(ap.parse_args())


if __name__ == "__main__":
    sys.exit(main())
