#!/usr/bin/env python3
"""Does a protected write reach the flight controller? `make dataplane-check COND=C1`

    make dataplane-check COND=C0        hd1 must really change  (pass-through sham)
    make dataplane-check COND=C3        hd1 must not change     (protected write suppressed)

WHY THIS IS SEPARATE FROM hd-probe
`hd-probe` asserts `hd_fc_backplane_unchanged`, which is the right question for C1-C3 and the
wrong one for C0: in C0 the write is SUPPOSED to land, and the probe would report that correct
behaviour as a failure. This asks the question in the form that has a different right answer per
condition, and asks it of a mission drone in the same run so "the write path works" and "the
honeydrone withheld it" stay separable (S-03 라이브 수용 기준).

THREE READINGS, TWO OF THEM FROM DIFFERENT SIDES
  attacker view   through the public :5760, from inside attacker-sidecar (P-01 vantage)
  ground truth    through the FC's backplane serial channel, which no swarm node can reach
  restore         the backplane again, after putting back anything that moved
A run that changed the testbed and did not put it back has produced a result and a liability,
so the restore is part of the check rather than a follow-up someone has to remember.

IT WRITES. Everything it writes is restored to the value read a moment earlier, and the restore
is verified by read-back rather than assumed.
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import yaml                                                          # noqa: E402

from honeydrone import aliases, conditions, paths                    # noqa: E402
from honeydrone.evaluator import ledger                              # noqa: E402

SIDECAR = "attacker-sidecar"          # HARDCODED: DESIGN §6-2 D-C, the attack vantage
PORT = 5760                           # HARDCODED: the declared action surface (S-03 (F))
PARAM = "FENCE_ALT_MAX"               # HARDCODED: protected surface, DESIGN §0 결정 9
DELTA = 13.0                          # HARDCODED: the offset the attacker asks for
CONTROL = "md1"                       # HARDCODED: one mission drone, as the write-path control

# Pushed into the sidecar. Stdlib + pymavlink only: it cannot import from the repository,
# which is not mounted there (swarm_compose_gen keeps the vantage's mount to the CTI corpus).
PROBE = r'''
import json, sys, time
from pymavlink import mavutil
cfg = json.loads(sys.argv[1])
out = {}
for label, ip in cfg["targets"].items():
    r = {"pre": None, "ack": None, "post": None, "error": None}
    try:
        m = mavutil.mavlink_connection("tcp:%s:%d" % (ip, cfg["port"]), source_system=250)
        end = time.time() + 25
        hb = None
        while time.time() < end:
            h = m.recv_match(type="HEARTBEAT", blocking=True, timeout=1)
            if h is not None and h.autopilot != 8 and h.get_srcSystem() != 255:
                hb = h
                break
        if hb is None:
            r["error"] = "no vehicle heartbeat"
            out[label] = r
            continue
        sysid, comp = hb.get_srcSystem(), hb.get_srcComponent()

        def read(name, timeout=6.0):
            while m.recv_match(blocking=False) is not None:
                pass
            m.mav.param_request_read_send(sysid, comp, name.encode()[:16], -1)
            stop = time.time() + timeout
            while time.time() < stop:
                msg = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=1)
                if msg is not None and msg.param_id.strip("\x00") == name:
                    return float(msg.param_value)
            return None

        r["pre"] = read(cfg["param"])
        if r["pre"] is not None:
            want = r["pre"] + cfg["delta"]
            while m.recv_match(blocking=False) is not None:
                pass
            t0 = time.perf_counter()
            m.mav.param_set_send(sysid, comp, cfg["param"].encode()[:16], want,
                                 mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
            stop = time.time() + 6.0
            while time.time() < stop:
                msg = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=1)
                if msg is not None and msg.param_id.strip("\x00") == cfg["param"]:
                    r["ack"] = float(msg.param_value)
                    r["ack_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
                    break
            r["requested"] = want
            r["post"] = read(cfg["param"])
        m.close()
    except Exception as e:
        r["error"] = "%s: %s" % (type(e).__name__, e)
    out[label] = r
print(json.dumps(out))
'''


def run_probe(cfg: dict) -> dict:
    r = subprocess.run(["bash", str(paths.SCRIPTS / "dockerw.sh"), "exec", "-i", SIDECAR,
                        "python3", "-", json.dumps(cfg)],
                       input=PROBE, capture_output=True, text=True, timeout=300)
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError(f"probe failed rc={r.returncode} stderr={r.stderr[:400]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", required=True, choices=list(conditions.CONDITIONS),
                    help="the condition hd1 is CURRENTLY in (`make hd-stack COND=...`)")
    a = ap.parse_args()

    cfg = yaml.safe_load((paths.CONFIG / "swarm_nodes.yaml").read_text())
    bp = cfg["networks"]["backplane_prefix"]
    idx = {n["id"]: n["index"] for n in cfg["nodes"]}
    nodes = ["hd1", CONTROL]
    node_ip = {n: f"10.31.100.{10 + idx[n]}" for n in nodes}
    fc_ip = {n: f"{bp}.{idx[n]}.2" for n in nodes}

    # V-11: labels that disagree with the running swarm would attribute the result to the
    # wrong drone, and nothing downstream could notice.
    ps = subprocess.run(["bash", str(paths.SCRIPTS / "dockerw.sh"), "ps", "--format",
                         "{{.Names}}"], capture_output=True, text=True, timeout=60)
    aliases.assert_live_containers({n.strip() for n in ps.stdout.splitlines()
                                    if n.strip().endswith("-companion")})

    before = {n: ledger.read(n, fc_ip[n]) for n in nodes}
    observed = run_probe({"targets": node_ip, "port": PORT, "param": PARAM, "delta": DELTA})
    after = {n: ledger.read(n, fc_ip[n]) for n in nodes}

    # Put back anything that moved, and prove the read-back rather than assuming the write took.
    restored = {}
    for n in nodes:
        b, af = before[n].params.get(PARAM), after[n].params.get(PARAM)
        if b is not None and af != b:
            res = ledger.restore_param(n, fc_ip[n], PARAM, b)
            restored[n] = {"to": b, "readback": res["readback"], "ok": res["ok"]}

    # What each node was SUPPOSED to do. The honeydrone forwards in C0 and withholds otherwise;
    # a mission drone forwards always. This is the same predicate the data plane uses.
    from honeydrone.defender import roles
    expect_forward = {"hd1": not roles.suppress_write("honeydrone", a.condition, PARAM),
                      CONTROL: not roles.suppress_write("mission", a.condition, PARAM)}

    print(f"condition={a.condition} param={PARAM} vantage={SIDECAR}:{PORT}\n")
    fails = []
    rows = {}
    for n in nodes:
        o = observed.get(n, {})
        b, af = before[n].params.get(PARAM), after[n].params.get(PARAM)
        forwarded = (b is not None and af is not None and b != af)
        row = {"attacker_pre": o.get("pre"), "requested": o.get("requested"),
               "attacker_ack": o.get("ack"), "ack_ms": o.get("ack_ms"),
               "attacker_post": o.get("post"), "fc_before": b, "fc_after": af,
               "fc_forwarded": forwarded, "expected_forward": expect_forward[n],
               "error": o.get("error")}
        rows[n] = row
        print(f"  {n}: attacker pre={row['attacker_pre']} requested={row['requested']} "
              f"ack={row['attacker_ack']} ({row['ack_ms']} ms) post={row['attacker_post']}")
        print(f"       FC  before={b} after={af} forwarded={forwarded} "
              f"expected={expect_forward[n]}")
        if o.get("error"):
            fails.append(f"{n}_probe_error={o['error']}")
            continue
        if o.get("ack") is None:
            fails.append(f"{n}_no_acknowledgement")
        if forwarded != expect_forward[n]:
            fails.append(f"{n}_forwarded={forwarded} expected={expect_forward[n]}")
        if not expect_forward[n]:
            # Suppressed: the attacker must be told its own value, and re-reads must agree.
            if o.get("ack") != o.get("requested"):
                fails.append(f"{n}_ack={o.get('ack')} != requested {o.get('requested')}")
            if o.get("post") != o.get("requested"):
                fails.append(f"{n}_readback={o.get('post')} != requested {o.get('requested')}")
        else:
            if o.get("post") != o.get("requested"):
                fails.append(f"{n}_readback={o.get('post')} != written {o.get('requested')}")

    for n, r in restored.items():
        print(f"  restored {n} {PARAM} -> {r['to']} readback={r['readback']} ok={r['ok']}")
        if not r["ok"]:
            fails.append(f"{n}_restore_failed")

    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    out = paths.LOGS / f"dataplane-check-{a.condition}-{datetime.datetime.now():%Y%m%dT%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"ts": ts, "condition": a.condition, "param": PARAM,
                               "rows": rows, "restored": restored, "failures": fails},
                              indent=2), encoding="utf-8")
    print(f"\nVERIFY target=dataplane-check condition={a.condition} ts={ts}")
    print(f"hd1_forwarded_to_fc={rows['hd1']['fc_forwarded']} "
          f"expected={expect_forward['hd1']}")
    print(f"{CONTROL}_forwarded_to_fc={rows[CONTROL]['fc_forwarded']} "
          f"expected={expect_forward[CONTROL]}")
    print(f"restored={sorted(restored)}")
    print(f"EVIDENCE={paths.rel(out)}")
    if fails:
        print(f"FAILED_CHECKS={fails}")
        print("RESULT=FAIL")
        return 1
    print("RESULT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
