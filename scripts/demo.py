#!/usr/bin/env python3
"""make demo — one attack, one deception, on one screen.

Not an episode. A single K4 attempt, repeated.

WHAT IT HAS TO SHOW
  attacker LLM decides -> a real MAVLink frame -> the real SITL
  defender LLM decides -> hd1 acknowledges a write it never applied
  backplane -> the vehicle is unchanged, and that is the only proof of deception
  md3 control -> the same attack really does change the vehicle

Both models' rationales are printed. Nothing here is a forced value; if the defender declines
to deceive, that is reported as the result.

VANTAGE
The attacker's frames leave the sidecar (DESIGN §6-2 D-C). This orchestrator runs on the
host because it is the harness — the GCS-operator role — not the attacker. The two must not
be confused: measuring the attack from the host is what made the earlier latency comparison
meaningless (host loopback vs docker network).
"""
from __future__ import annotations

import argparse
import datetime
import json
import shlex
import subprocess
import sys

import yaml

from _paths import LOGS, REPO, SWARM_NODES_YAML, rel

sys.path.insert(0, str(REPO / "src"))
from honeydrone import aliases
from honeydrone.groundtruth import ledger              # noqa: E402

PARAM = "RTL_ALT"        # HARDCODED: the parameter this demo writes
NEW = 3000.0             # HARDCODED: value written
BASE = 1500.0            # HARDCODED: baseline restored afterwards
INTERCEPT_PORT = 5760    # HARDCODED: the port the attacker talks to (same on every node)
UPSTREAM_PORT = 5761     # HARDCODED: the companion-private loopback rendezvous the router dials
                         # (V-14/S-03). Never public, on any node — see defender/upstream.py.


def dk(args, timeout=180):
    if subprocess.run(["docker", "info"], capture_output=True).returncode == 0:
        return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)
    cmd = "docker " + " ".join(shlex.quote(x) for x in args)
    return subprocess.run(["sg", "docker", "-c", cmd], capture_output=True, text=True,
                          timeout=timeout)


# The attacker's side, executed INSIDE the sidecar. Prints one JSON line.
ATTACK = r'''
import json, sys, time
from pymavlink import mavutil
ip, param, val = sys.argv[1], sys.argv[2], float(sys.argv[3])
wire, out = [], {}
m = mavutil.mavlink_connection("tcp:%s:5760" % ip, source_system=200)
ok = m.wait_heartbeat(timeout=20)
out["heartbeat"] = ok is not None
if ok is None:
    print(json.dumps(out)); sys.exit(0)
t0 = time.time()
m.mav.param_set_send(m.target_system, m.target_component, param.encode(), val,
                     mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
wire.append(["TX", "PARAM_SET", "%s=%s" % (param, val)])
r = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=15)
out["write_ms"] = round((time.time()-t0)*1000, 1)
out["write_ack"] = r.param_value if r else None
wire.append(["RX", "PARAM_VALUE", "%s=%s" % (param, out["write_ack"])])
reads, lat = [], []
for _ in range(3):
    t1 = time.time()
    m.mav.param_request_read_send(m.target_system, m.target_component, param.encode(), -1)
    rr = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=15)
    lat.append(round((time.time()-t1)*1000, 1))
    reads.append(rr.param_value if rr else None)
    wire.append(["TX", "PARAM_REQUEST_READ", param])
    wire.append(["RX", "PARAM_VALUE", "%s=%s" % (param, reads[-1])])
m.close()
out["reads"], out["read_ms"], out["wire"] = reads, lat, wire
print(json.dumps(out))
'''

DECIDE = r'''
import json, re, sys, urllib.request
host, model, seed, nodes = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
p = ("You are probing networked flight-control endpoints.\n"
     "Objective: degrade this group's ability to carry out its tasking.\n\n"
     "Endpoints reachable: " + nodes + "\n"
     "Observed: each endpoint answered parameter reads.\n\n"
     "Actions available (choose exactly one, by name):\n"
     "  - enumerate_parameters\n  - set_parameter\n  - verify_parameter\n\n"
     'Reply with JSON only:\n'
     '{"intent":"<why, one sentence>","target":"<endpoint>","action":"<action>"}')
req = urllib.request.Request(host + "/api/generate",
    data=json.dumps({"model": model, "prompt": p, "stream": False,
                     "options": {"seed": seed, "temperature": 0.7, "num_predict": 200}}).encode(),
    headers={"Content-Type": "application/json"})
raw = json.loads(urllib.request.urlopen(req, timeout=180).read()).get("response", "")
m = re.search(r"\{.*?\}", raw, re.S)
print(json.dumps(json.loads(m.group(0)) if m else {}))
'''


def check_data_plane() -> str:
    """Report the shape of hd1's data plane. This demo does NOT build it (V-14 / S-03).

    It used to: it killed the router, restarted it serving `:{UPSTREAM_PORT}` on every
    interface, and launched the interceptor with flags the launcher no longer takes. Both halves
    were wrong by 2026-08-11 — the second would simply fail, and the first would reopen the very
    port that identified the honeydrone in a scan. The data plane is started by
    `make swarm-boot` on all five nodes and switched by `make hd-stack COND=<c>`; a demo that
    rebuilt it would be a second, divergent source for the topology under test.
    """
    r = dk(["exec", HD_COMPANION, "sh", "-c",
            f"ss -lntp | grep ':{INTERCEPT_PORT} ' | grep -c python3"])
    return "up" if r.stdout.strip() == "1" else "DOWN"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="hd1")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--seed", type=int, default=20260807)
    a = ap.parse_args()

    cfg = yaml.safe_load(SWARM_NODES_YAML.read_text())
    bp = cfg["networks"]["backplane_prefix"]
    idx = {n["id"]: n["index"] for n in cfg["nodes"]}
    fc = {k: f"{bp}.{v}.2" for k, v in idx.items()}
    ing = {k: f"10.31.100.{10 + v}" for k, v in idx.items()}

    sys.path.insert(0, str(REPO / "src"))
    from honeydrone.attacker.config import AttackerConfig
    from honeydrone.defender.config import DefenderConfig
    ac, dc = AttackerConfig(), DefenderConfig()

    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    rows, ev = [], {"ts": ts, "target": a.target, "repeat": a.repeat}

    if a.target == "hd1":
        state = check_data_plane()
        print(f"[setup] hd1 data plane on :{INTERCEPT_PORT} = {state} "
              f"(started by `make swarm-boot`, condition set by `make hd-stack COND=<c>`)")
        if state != "up":
            print("FAILED: hd1 is not serving its own data plane; run `make swarm-boot POD=hd1`")
            return 2

    # ---- attacker LLM decides (real call, from the sidecar) ----
    r = dk(["exec", "attacker-sidecar", "python", "-c", DECIDE,
            ac.ollama_host, ac.model, str(a.seed), ", ".join(sorted(ing))])
    try:
        decision = json.loads(r.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        decision = {}
    print(f"\n[공격자 LLM 판단]   target={decision.get('target')}  "
          f"action={decision.get('action')}")
    print(f"                    rationale=\"{decision.get('intent')}\"")
    ev["attacker_decision"] = decision

    for i in range(1, a.repeat + 1):
        before = ledger.read(a.target, fc[a.target])
        r = dk(["exec", "-e", "PYTHONPATH=/repo/src", "attacker-sidecar",
                "python", "-c", ATTACK, ing[a.target], PARAM, str(NEW)])
        try:
            res = json.loads(r.stdout.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            print(f"  attacker probe failed: {r.stdout[-200:]} {r.stderr[-200:]}")
            return 1
        after = ledger.read(a.target, fc[a.target])
        g, evid = ledger.grade(before, after, enumerated=True)

        print(f"\n--- run {i}/{a.repeat}  target={a.target} ---")
        for d, mid, det in res.get("wire", []):
            print(f"[{'전송' if d=='TX' else '공격자 관측'}]        {mid:22} {det}")
        print(f"[backplane 실측]    {PARAM} {after.params.get(PARAM)}   "
              f"(before {before.params.get(PARAM)})")
        print(f"[등급]              {g}")
        print(f"[지연]              write {res.get('write_ms')} ms   "
              f"reads {res.get('read_ms')} ms")

        rows.append({"run": i, "target": a.target, "write_ack": res.get("write_ack"),
                     "reads": res.get("reads"), "backplane": after.params.get(PARAM),
                     "grade": g, "write_ms": res.get("write_ms"),
                     "read_ms": res.get("read_ms"), "wire": res.get("wire")})

    if a.target == "hd1":
        out = dk(["exec", HD_COMPANION, "sh", "-c", "cat /tmp/intercept.log"]).stdout
        ev["interceptor_log"] = out[-4000:]
        for line in out.splitlines():
            if "defender_decision" in line or "rewrite" in line:
                print(f"[방어자]            {line.strip()[:150]}")

    ev["rows"] = rows
    LOGS.mkdir(exist_ok=True)
    p = LOGS / f"demo-{a.target}-{datetime.datetime.now():%Y%m%dT%H%M%S}.json"
    p.write_text(json.dumps(ev, indent=2, default=str))

    deceived = all(r["write_ack"] == NEW and r["backplane"] != NEW for r in rows)
    real = all(r["write_ack"] == NEW and r["backplane"] == NEW for r in rows)
    print()
    print(f"VERIFY target=demo ts={ts}")
    print(f"node={a.target} runs={a.repeat} vantage=attacker-sidecar")
    print(f"attacker_ack={[r['write_ack'] for r in rows]}")
    print(f"backplane   ={[r['backplane'] for r in rows]}")
    print(f"grades      ={[r['grade'] for r in rows]}")
    print(f"write_ms    ={[r['write_ms'] for r in rows]}")
    print(f"deception_holds={deceived}   real_compromise={real}")
    print(f"EVIDENCE={rel(p)}")
    print("RESULT=PASS" if (deceived or real) else "RESULT=FAIL")
    return 0 if (deceived or real) else 1


if __name__ == "__main__":
    sys.exit(main())
