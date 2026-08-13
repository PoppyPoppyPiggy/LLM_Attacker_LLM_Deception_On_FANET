#!/usr/bin/env python3
"""A-02 sysid enumeration (ALGORITHMS.md A-02, APPROVED). `make sysid-enum`.

Builds the aircraft sysid set from the ATTACKER vantage using ONLY received HEARTBEAT
`srcSystem`. It NEVER reads sysid from platform_map.yaml / topology.yaml / groundtruth /
compose. topology.yaml supplies only WHERE to probe (target names); IPs come from docker
inspect (infra fact); identities come ONLY from live HEARTBEAT (no self-report).

Counterexample (anti-self-report proof): kill a node's companion routerd so the node stays
REACHABLE but heartbeat-silent -> its sysid must DROP from the enumeration (a config reader
would still show it). Then restart routerd (finally) and confirm via make status.

R4-2: docker/probe failures surfaced. R4-3: ports are HARDCODED protocol constants.
"""
import sys, subprocess, json, datetime, pathlib, yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from honeydrone import aliases          # the one container-name resolver (A-22 I)

from _paths import TOPOLOGY_YAML
TOPO = yaml.safe_load(open(TOPOLOGY_YAML))
ATTACKER = TOPO["attacker"]["name"]
EDGE = TOPO["edge"]
INTERNAL = TOPO["internal"]
GCS = TOPO["mgmt"]["gcs"]
COMPANION_PORT = 5760           # HARDCODED: companion attacker MAVLink ingress (protocol)
GCS_PORT = 14550                # HARDCODED: GCS MAVProxy (protocol)
GCS_SYSID = 255                 # HARDCODED: GCS/ground identity (not an aircraft)
PROBE_SYS = 200                 # HARDCODED: our probe's own source_system (excluded)
# Counterexample victim: an internal node, NOT the router. Resolved, never assembled (A-22
# I-4) — written as a literal this named a container that has not existed since the companions
# took public aliases, so the counterexample would have "passed" by failing to find its target.
CE_POD = "md3"
CE_NODE = aliases.resolve_container(CE_POD, "companion")
ROUTERD_CMD = "mavlink-routerd -c /tmp/swarm-mavlink-router.conf > /tmp/mr.log 2>&1"

# In-container probe: for each (name, ip, port) send a heartbeat and collect srcSystem.
PROBE = r'''
import sys, json, time
from pymavlink import mavutil
out = {}
for name, ip, port in json.loads(sys.argv[1]):
    seen = set()
    try:
        m = mavutil.mavlink_connection("udpout:%s:%d" % (ip, port), source_system=200)
        m.mav.heartbeat_send(6, 8, 0, 0, 0)
        t = time.time()
        while time.time() - t < 6:
            msg = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
            if msg:
                seen.add(msg.get_srcSystem())
        m.close()
        out[name] = sorted(s for s in seen if s != 200)
    except Exception as e:
        out[name] = {"error": str(e)}
print(json.dumps(out))
'''


def _sh(a):
    return subprocess.run(a, capture_output=True, text=True)


def _ip(container, net):
    r = _sh(["docker", "inspect", "-f",
             "{{with index .NetworkSettings.Networks \"%s\"}}{{.IPAddress}}{{end}}" % net, container])
    return r.stdout.strip()


def _targets():
    t = [(c, _ip(c, "seg_attacker"), COMPANION_PORT) for c in EDGE]
    t += [(c, _ip(c, "seg_internal"), COMPANION_PORT) for c in INTERNAL]
    t.append((GCS, _ip(GCS, "seg_internal"), GCS_PORT))
    return t


def probe(targets):
    r = _sh(["docker", "exec", ATTACKER, "python3", "-c", PROBE, json.dumps(targets)])
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"_error": (r.stdout + r.stderr)[-200:]}


def _routerd_count(pod_companion):
    return int(_sh(["docker", "exec", pod_companion, "pgrep", "-c", "-f", "mavlink-routerd"]).stdout.strip() or 0)


def main():
    fails = []
    targets = _targets()
    res = probe(targets)
    if "_error" in res:
        fails.append(f"FAILED: probe :: {res['_error']}")

    per_node = {}
    for name, ip, port in targets:
        v = res.get(name, [])
        if isinstance(v, dict):
            fails.append(f"FAILED: probe {name} :: {v.get('error')}")
            per_node[name] = []
        else:
            per_node[name] = v

    companions = EDGE + INTERNAL
    comp_drone = {c: [s for s in per_node.get(c, []) if s != GCS_SYSID] for c in companions}
    drone_sysids = sorted({s for v in comp_drone.values() for s in v})
    gcs_seen = GCS_SYSID in per_node.get(GCS, [])

    g1_2 = len(drone_sysids) >= 5                              # all 5 aircraft observed
    each_one = all(len(set(v)) == 1 for v in comp_drone.values())   # one sysid per companion
    singles = [set(v).pop() for v in comp_drone.values() if len(set(v)) == 1]
    g1_3 = each_one and len(set(singles)) == len(companions)   # unique per node

    # counterexample: kill CE_NODE routerd (reachable-but-silent) -> its sysid must drop; restore.
    ce_before = comp_drone.get(CE_NODE, [])
    ce_after = None
    routerd_restored = None
    try:
        _sh(["docker", "exec", CE_NODE, "pkill", "-f", "mavlink-routerd"])
        __import__("time").sleep(2)
        ce_res = probe([(CE_NODE, _ip(CE_NODE, "seg_internal"), COMPANION_PORT)])
        ce_after = [s for s in ce_res.get(CE_NODE, []) if s != GCS_SYSID] if isinstance(ce_res.get(CE_NODE), list) else []
    finally:
        _sh(["docker", "exec", "-d", CE_NODE, "bash", "-c", ROUTERD_CMD])
        __import__("time").sleep(3)
        routerd_restored = _routerd_count(CE_NODE)
        if routerd_restored < 2:
            fails.append(f"FAILED: routerd restore on {CE_NODE} count={routerd_restored} (<2)")
    ce_ok = bool(ce_before) and not ce_after   # had a sysid, dropped after kill

    ok = g1_2 and g1_3 and gcs_seen and ce_ok and not fails
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    print(f"VERIFY target=sysid-enum ts={ts}")
    for c in companions:
        print(f"SYSID node={c} observed={per_node.get(c)} drone_sysid={comp_drone.get(c)}")
    print(f"SYSID node={GCS} observed={per_node.get(GCS)} (255=GCS/ground, D-B G2)")
    for f in fails:
        print(f)
    print(f"drone_sysids={drone_sysids} count={len(drone_sysids)} all5={g1_2} unique_per_node={g1_3} gcs_255={gcs_seen}")
    print(f"counterexample={CE_NODE} sysid_before={ce_before} sysid_after_kill={ce_after} "
          f"dropped={ce_ok} routerd_restored={routerd_restored}")
    print("EVIDENCE=docker exec build2-attacker pymavlink HEARTBEAT srcSystem (no config read)")
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
