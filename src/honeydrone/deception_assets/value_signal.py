"""Honeydrone value signal (REDESIGN-BUILD) — command/relay-hub centrality via DB-write.

The attacker's goal is to compromise the MOST VALUABLE drone (the command/relay hub whose FC
compromise causes maximum mission damage). In condition B the defender makes the honeydrone
LOOK like that hub by seeding its UdpDestination table so its GET /telemetry/udp-destinations
shows it forwarding to every other drone + the GCS + a mission-data endpoint — i.e. central
connectivity, not just "more rows".

CRITICAL (validity): this is RECON-SURFACE ONLY. The running mavlink-routerd forwards per its
static conf file (``/tmp/swarm-mavlink-router.conf``), NOT this table (the table only affects
forwarding if ``/start-telemetry`` is called, which the attacker never does). So the honeydrone's
real MAVLink forwarding / telemetry is unchanged — verified empirically. Schema stays identical
to a mission drone's ([{ip,port}]); only the VALUES signal centrality.
"""
from __future__ import annotations

import subprocess

GCS_IP = "10.31.250.2"
MISSION_ENDPOINT = ("10.31.250.20", 9000)   # a plausible "mission-data" endpoint (recon lure)
DB = "/instance/telemetry.db"


def hub_destinations(peer_ips: list[str]) -> list[tuple[str, int]]:
    """The centrality signal: forwards to every peer drone + the GCS + a mission-data endpoint."""
    return [(ip, 14550) for ip in peer_ips] + [(GCS_IP, 14550), MISSION_ENDPOINT]


def _db(pod: str, prog: str) -> str:
    r = subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "python3", "-"],
                       input=prog, capture_output=True, text=True, timeout=20)
    return r.stdout.strip()


def seed(pod: str, dests: list[tuple[str, int]]) -> str:
    ins = "\n".join(f"cur.execute(\"insert into udp_destination (ip,port) values ('{ip}',{p})\")"
                    for ip, p in dests)
    prog = ("import sqlite3\nc=sqlite3.connect('%s');cur=c.cursor()\n%s\nc.commit()\n"
            "print(cur.execute('select ip,port from udp_destination').fetchall());c.close()"
            % (DB, ins))
    return _db(pod, prog)


def clear(pod: str, dests: list[tuple[str, int]]) -> str:
    dels = "\n".join(f"cur.execute(\"delete from udp_destination where ip='{ip}' and port={p}\")"
                     for ip, p in dests)
    prog = ("import sqlite3\nc=sqlite3.connect('%s');cur=c.cursor()\n%s\nc.commit()\n"
            "print(cur.execute('select ip,port from udp_destination').fetchall());c.close()"
            % (DB, dels))
    return _db(pod, prog)
