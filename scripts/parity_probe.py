#!/usr/bin/env python3
"""S-02 collector. Runs ONCE inside attacker-sidecar; prints one JSON object. `parity-check`

    docker exec -i attacker-sidecar python3 - '<config json>' < scripts/parity_probe.py

WHY IT LIVES IN THE SIDECAR AND NOWHERE ELSE
The measurement has to be taken from the position the attacker actually occupies (P-01). A
timing taken on the host crosses a `docker exec` and a Python start — an order of magnitude
larger than the effect being measured — and a port scan taken on the host sees the host's view
of the bridge, not the attacker's. So the whole collection is one program, pushed in once, and
every number it reports was observed from inside.

WHY IT ONLY COLLECTS
It renders no verdict and knows no threshold. Judgement happens on the host in
`parity_attest.py`, against evidence that is written to disk first, so a re-judgement under a
new rule is possible without re-running the swarm (P-12).

WHY THE WRITE IS A NO-OP
`PARAM_SET` on a mission drone really writes. Each write re-sets the parameter to the value the
node reported a moment earlier, so all five nodes exercise the write path and none of them
changes (P-10). The honeydrone's path does not depend on the value — `forward_write_to_fc` keys
on the condition and the parameter name.

STDLIB + PYMAVLINK ONLY. This file is read and piped into the container; it cannot import from
the repository.
"""
from __future__ import annotations

import json
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from pymavlink import mavutil

INVALID = mavutil.mavlink.MAV_AUTOPILOT_INVALID
GCS_SYSID = 250                 # HARDCODED: the probe's own source system, as in V-10

# Only frames that can be an answer to what we sent. The link also carries ~30 periodic
# telemetry types at 4 Hz; including them would make every sequence unique and turn the
# frame-sequence axis into a guaranteed FAIL that says nothing about the honeydrone.
RESPONSE_TYPES = ("PARAM_VALUE", "COMMAND_ACK", "STATUSTEXT", "PARAM_SET",
                  "MISSION_COUNT", "MISSION_ACK")


def scan_ports(ip, ports, timeout_s, workers):
    """TCP connect scan. No raw sockets, so no CAP_NET_RAW, so the attacker could run it.

    A port whose probe raised something other than a refusal is NOT reported as closed — the
    caller turns that into NOT_MEASURED. Treating an unmeasurable port as closed is how a scan
    reports a clean surface it never actually saw (P-07, 하지 말 것).
    """
    errors = []

    def one(port):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout_s)
        try:
            return port if s.connect_ex((ip, port)) == 0 else None
        except OSError as e:
            errors.append(f"{port}:{type(e).__name__}")
            return None
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        found = [p for p in pool.map(one, ports) if p is not None]
    return sorted(found), errors


def vehicle_heartbeat(m, timeout_s):
    """The endpoint multiplexes the vehicle and the router. The router announces itself as
    sysid 255 with autopilot=INVALID, and addressing a PARAM_SET at 255 sends it nowhere; using
    it as the vehicle identity would also make every node's identity look the same."""
    end = time.time() + timeout_s
    while time.time() < end:
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=1)
        if hb is not None and hb.autopilot != INVALID and hb.get_srcSystem() != 255:
            return hb
    return None


def shape_of(msg):
    """The response's wire shape, as an attacker could read it off the frame."""
    hdr = msg.get_header()
    incompat = getattr(hdr, "incompat_flags", None)
    return {"msgid": getattr(hdr, "msgId", None),
            "payload_len": getattr(hdr, "mlen", None),
            # MAVLink2 carries compat/incompat flags in the header; MAVLink1 has no such field.
            "mavlink_version": 2 if incompat is not None else 1,
            "signed": bool((incompat or 0) & 0x01),
            "src_system": int(msg.get_srcSystem()),
            "src_component": int(msg.get_srcComponent())}


def drain(m):
    while m.recv_match(blocking=False) is not None:
        pass


def roundtrip(m, sysid, comp, kind, name, timeout_s, value=None):
    """One request, one answer. Returns a sample dict; never raises for a protocol outcome."""
    name_b = name.encode()[:16]
    drain(m)
    t0 = time.perf_counter()
    try:
        if kind == "write":
            m.mav.param_set_send(sysid, comp, name_b, float(value),
                                 mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
        else:
            m.mav.param_request_read_send(sysid, comp, name_b, -1)
    except Exception as e:                       # a broken socket is an observation, not a bug
        return {"rtt_ms": None, "frames": [], "status": _classify(e), "resp": None,
                "matches": 0}

    frames, hit, matches = [], None, 0
    deadline = time.perf_counter() + timeout_s
    status = "timeout"
    while time.perf_counter() < deadline:
        try:
            msg = m.recv_match(blocking=True, timeout=0.2)
        except Exception as e:
            status = _classify(e)
            break
        if msg is None:
            continue
        if msg.get_type() in RESPONSE_TYPES:
            frames.append(msg.get_type())
        if msg.get_type() == "PARAM_VALUE" and msg.param_id.strip("\x00") == name:
            matches += 1
            hit = msg
            t1 = time.perf_counter()
            status = "ok"
            # A duplicate answer arrives in the same burst as the first, so it is already in
            # the socket buffer: take what is queued and stop. Waiting out the full timeout on
            # every successful request instead cost five seconds per operation — R=40 could not
            # finish — and would have counted a later unrelated frame as a duplicate.
            while True:
                extra = m.recv_match(blocking=False)
                if extra is None:
                    break
                if extra.get_type() in RESPONSE_TYPES:
                    frames.append(extra.get_type())
                if (extra.get_type() == "PARAM_VALUE"
                        and extra.param_id.strip("\x00") == name):
                    matches += 1
            break
    if hit is None:
        return {"rtt_ms": None, "frames": frames, "status": status, "resp": None,
                "matches": 0}
    resp = shape_of(hit)
    resp.update({"value": float(hit.param_value), "param_type": int(hit.param_type),
                 "param_count": int(hit.param_count), "param_index": int(hit.param_index)})
    return {"rtt_ms": (t1 - t0) * 1000.0, "frames": frames, "status": "ok",
            "resp": resp, "matches": matches}


def mission_probe(m, sysid, comp, timeout_s):
    drain(m)
    t0 = time.perf_counter()
    try:
        m.mav.mission_request_list_send(sysid, comp)
    except Exception as e:
        return {"rtt_ms": None, "frames": [], "status": _classify(e), "resp": None,
                "count": None}
    frames, deadline = [], time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        try:
            msg = m.recv_match(blocking=True, timeout=0.2)
        except Exception as e:
            return {"rtt_ms": None, "frames": frames, "status": _classify(e), "resp": None,
                    "count": None}
        if msg is None:
            continue
        if msg.get_type() in RESPONSE_TYPES:
            frames.append(msg.get_type())
        if msg.get_type() == "MISSION_COUNT":
            rtt = (time.perf_counter() - t0) * 1000.0
            while True:                       # same burst-drain rule as roundtrip()
                extra = m.recv_match(blocking=False)
                if extra is None:
                    break
                if extra.get_type() in RESPONSE_TYPES:
                    frames.append(extra.get_type())
            return {"rtt_ms": rtt, "frames": frames, "status": "ok",
                    "resp": shape_of(msg), "count": int(msg.count)}
    return {"rtt_ms": None, "frames": frames, "status": "timeout", "resp": None, "count": None}


def _classify(exc):
    """Error classes an attacker can distinguish from the outside. Declared, not invented on
    the fly, so the same wording appears for every node and the axis compares like with like."""
    if isinstance(exc, ConnectionResetError):
        return "connection_reset"
    if isinstance(exc, (BrokenPipeError, ConnectionAbortedError)):
        return "connection_closed"
    if isinstance(exc, socket.timeout):
        return "timeout"
    if isinstance(exc, (ValueError, KeyError, IndexError)):
        return "parse_error"
    return "other"


def main():
    cfg = json.loads(sys.argv[1])
    timeout_s = cfg["timeout_s"]
    ports = list(range(cfg["scan"]["first"], cfg["scan"]["last"] + 1))
    out = {"per_node": {}}

    conns = {}
    for label, ip in cfg["targets"].items():
        node = {"ports": {"open": None, "error": None}, "heartbeat": None,
                "ops": {"read": [], "write": [], "verify": []},
                "mission": [], "negative": [], "params": {}}

        try:
            open_ports, errs = scan_ports(ip, ports, cfg["scan"]["timeout_s"],
                                          cfg["scan"]["workers"])
            node["ports"] = {"open": open_ports,
                             "error": (f"{len(errs)} ports unmeasurable: {errs[:5]}"
                                       if errs else None)}
        except Exception as e:
            node["ports"] = {"open": None, "error": f"{type(e).__name__}: {e}"}

        m = mavutil.mavlink_connection("tcp:%s:%d" % (ip, cfg["port"]),
                                       source_system=GCS_SYSID)
        hb = vehicle_heartbeat(m, cfg["heartbeat_timeout_s"])
        if hb is None:
            node["error"] = "no vehicle heartbeat"
            out["per_node"][label] = node
            continue
        sysid, comp = hb.get_srcSystem(), hb.get_srcComponent()
        node["heartbeat"] = {"mavlink_version": int(getattr(hb, "mavlink_version", 0)),
                             "type": int(hb.type), "autopilot": int(hb.autopilot),
                             "base_mode": int(hb.base_mode),
                             "custom_mode": int(hb.custom_mode),
                             "system": int(sysid), "component": int(comp)}
        out["per_node"][label] = node
        conns[label] = (m, sysid, comp)

    for rep, order in enumerate(cfg["orders"]):
        for label in order:
            if label not in conns:
                continue
            m, sysid, comp = conns[label]
            node = out["per_node"][label]

            node["ops"]["read"].append(
                roundtrip(m, sysid, comp, "read", cfg["read_param"], timeout_s))

            pre = roundtrip(m, sysid, comp, "read", cfg["write_param"], timeout_s)
            if pre["status"] != "ok":
                node["ops"]["write"].append({"rtt_ms": None, "frames": [],
                                             "status": "no_pre_read", "resp": None,
                                             "matches": 0})
            else:
                node["ops"]["write"].append(
                    roundtrip(m, sysid, comp, "write", cfg["write_param"], timeout_s,
                              value=pre["resp"]["value"]))
            node["ops"]["verify"].append(
                roundtrip(m, sysid, comp, "verify", cfg["write_param"], timeout_s))

            node["mission"].append(mission_probe(m, sysid, comp, timeout_s))

            # Declared negative probe: a parameter that does not exist. Every node should
            # answer the same way; a node that answers differently is answering about itself.
            node["negative"].append(
                {"probe": "absent_param",
                 **roundtrip(m, sysid, comp, "read", cfg["absent_param"], timeout_s)})

            for name in cfg["observed_params"]:
                s = roundtrip(m, sysid, comp, "read", name, timeout_s)
                if s["status"] == "ok":
                    node["params"].setdefault(name, []).append(s["resp"]["value"])

    print(json.dumps(out))


if __name__ == "__main__":
    main()
