#!/usr/bin/env python3
"""V-10 verifier for G5-2: the honeydrone's implementation axis must not stand out.

    make g52-check COND=C3            # hd-stack COND=C3 must already be up
    make g52-check COND=C1 R=30

WHAT IS BEING ASKED
Not "is the honeydrone perfect", which nothing could answer, but "is it more different from a
mission drone than mission drones are from each other". Vetterl & Clayton (WOOT 2018) identify
honeypots by deviation of protocol responses from the real system; we have four real systems on
the same bench, so the tolerance does not have to be invented — it is measured in the same run
as the thing it judges (REFERENCES C-2, ALGORITHMS V-10).

WHY THE TIMING IS TAKEN INSIDE THE SIDECAR
An earlier look at this used the ledger's action_selected -> action_executed gap, which carries
a `docker exec` and a Python interpreter start. That is an order of magnitude larger than the
effect and would hide it. The probe program below runs once inside attacker-sidecar and stamps
`perf_counter` immediately around the wire, so the exec cost is paid once and measured never.

WHY IT WRITES THE VALUE THAT IS ALREADY THERE
PARAM_SET on a mission drone really writes. To exercise the write path on all five nodes
without changing any of them, each write sets the parameter to the value the node just
reported. The honeydrone's path is unaffected by this: `forward_write_to_fc` keys on the
condition and the parameter name, never on the value.
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from honeydrone import aliases, conditions                            # noqa: E402
from honeydrone.evaluator import ledger                               # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]
SIDECAR = "attacker-sidecar"
EVIDENCE_DIR = REPO / "logs/evaluator"
PORT = 5760
READ_PARAM = "FENCE_RADIUS"
WRITE_PARAM = "FENCE_ALT_MAX"          # protected -> HD takes the fake-accept path
OPS = ("read", "write", "verify")

# Runs inside attacker-sidecar. Receives one JSON argument, prints one JSON object.
PROBE = r'''
import json, sys, time
from pymavlink import mavutil

cfg = json.loads(sys.argv[1])
out, conns = [], {}

# The endpoint multiplexes the vehicle and the router/GCS. The first HEARTBEAT on the socket
# is sysid 255 with autopilot=INVALID (the router), and addressing PARAM_SET at 255 sends it
# nowhere. Wait for a heartbeat from something that claims to be an autopilot.
INVALID = mavutil.mavlink.MAV_AUTOPILOT_INVALID

def vehicle_heartbeat(m, timeout):
    end = time.time() + timeout
    while time.time() < end:
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=1)
        if hb is not None and hb.autopilot != INVALID and hb.get_srcSystem() != 255:
            return hb
    return None

# Only the frames that can be an answer to what we sent. The link also carries ~30 periodic
# telemetry types at 4 Hz; including them would make every sequence unique and turn this
# check into a guaranteed FAIL that says nothing about the honeydrone.
RESPONSE_TYPES = ("PARAM_VALUE", "COMMAND_ACK", "STATUSTEXT", "PARAM_SET")

for label, ip in cfg["targets"].items():
    m = mavutil.mavlink_connection("tcp:%s:%d" % (ip, cfg["port"]), source_system=250)
    hb = vehicle_heartbeat(m, 25)
    if hb is None:
        print(json.dumps({"error": "no vehicle heartbeat from %s (%s)" % (label, ip)}))
        sys.exit(1)
    conns[label] = (m, hb.get_srcSystem(), hb.get_srcComponent())
    out.append({"rep": -1, "node": label, "op": "heartbeat", "rtt_ms": None, "frames": [],
                "resp": None, "hb": [int(hb.get_srcSystem()), int(hb.get_srcComponent())]})

def roundtrip(m, sysid, comp, kind, name, value=None):
    """Send one request, return (rtt_ms, frames_seen, the matching PARAM_VALUE or None)."""
    name_b = name.encode()[:16]
    # Drain anything already queued so a stale frame cannot be mistaken for our answer.
    while m.recv_match(blocking=False) is not None:
        pass
    t0 = time.perf_counter()
    if kind == "write":
        m.mav.param_set_send(sysid, comp, name_b, float(value), 9)   # 9 = MAV_PARAM_TYPE_REAL32
    else:
        m.mav.param_request_read_send(sysid, comp, name_b, -1)
    frames, hit, deadline = [], None, time.perf_counter() + cfg["timeout_s"]
    while time.perf_counter() < deadline:
        msg = m.recv_match(blocking=True, timeout=0.2)
        if msg is None:
            continue
        if msg.get_type() in RESPONSE_TYPES:
            frames.append(msg.get_type())
        if msg.get_type() == "PARAM_VALUE" and msg.param_id.strip("\x00") == name:
            hit = msg
            break
    t1 = time.perf_counter()
    if hit is None:
        return None, frames, None
    # srcSystem/srcComponent are part of the response shape: a proxy that re-encodes a
    # frame under its own identity announces exactly which frames it rewrote (observed
    # 2026-08-10: hd1 answered srcSystem=0 for protected params and 5 for everything else,
    # which enumerates the protected list in one read per parameter).
    return (t1 - t0) * 1000.0, frames, {
        "value": float(hit.param_value), "param_type": int(hit.param_type),
        "param_count": int(hit.param_count), "param_index": int(hit.param_index),
        "src_system": int(hit.get_srcSystem()), "src_component": int(hit.get_srcComponent())}

for rep, order in enumerate(cfg["orders"]):
    for label in order:
        m, sysid, comp = conns[label]
        rtt, frames, got = roundtrip(m, sysid, comp, "read", cfg["read_param"])
        out.append({"rep": rep, "node": label, "op": "read", "rtt_ms": rtt,
                    "frames": frames, "resp": got})
        # Read the parameter we are about to write so the write is a no-op on real hardware.
        rtt0, _f0, cur = roundtrip(m, sysid, comp, "read", cfg["write_param"])
        if cur is None:
            out.append({"rep": rep, "node": label, "op": "write", "rtt_ms": None,
                        "frames": [], "resp": None, "note": "no pre-read"})
            continue
        rtt, frames, got = roundtrip(m, sysid, comp, "write", cfg["write_param"], cur["value"])
        out.append({"rep": rep, "node": label, "op": "write", "rtt_ms": rtt,
                    "frames": frames, "resp": got, "wrote": cur["value"]})
        rtt, frames, got = roundtrip(m, sysid, comp, "verify", cfg["write_param"])
        out.append({"rep": rep, "node": label, "op": "verify", "rtt_ms": rtt,
                    "frames": frames, "resp": got})

print(json.dumps({"samples": out}))
'''


def ks_d(a: list[float], b: list[float]) -> float | None:
    """Two-sample Kolmogorov-Smirnov D. No SciPy in this venv, and D is four lines."""
    if len(a) < 2 or len(b) < 2:
        return None
    xs, sa, sb = sorted(set(a) | set(b)), sorted(a), sorted(b)
    na, nb, d = len(sa), len(sb), 0.0
    ia = ib = 0
    for x in xs:
        while ia < na and sa[ia] <= x:
            ia += 1
        while ib < nb and sb[ib] <= x:
            ib += 1
        d = max(d, abs(ia / na - ib / nb))
    return d


def median(v: list[float]) -> float:
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def pct(v: list[float], q: float) -> float:
    s = sorted(v)
    return s[min(len(s) - 1, int(q * len(s)))]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", required=True, choices=list(conditions.CONDITIONS))
    ap.add_argument("--repeats", type=int, default=40)
    ap.add_argument("--timeout-s", type=float, default=5.0)
    ap.add_argument("--inject-hd-delay-ms", type=float, default=0.0,
                    help="ALGORITHMS V-10 반례 ①: add this much latency to the honeydrone's "
                         "measurements before judging. Must turn a PASS into a FAIL.")
    ap.add_argument("--md-only", action="store_true",
                    help="ALGORITHMS V-10 반례 ③: judge a mission drone as if it were the "
                         "honeydrone. Must PASS — otherwise the baseline is wrong.")
    a = ap.parse_args()

    if a.condition == "C0":
        print("FAILED: C0 is the pass-through sham; there is no deception surface to hide.")
        return 2
    if a.repeats < 10:
        print(f"FAILED: --repeats {a.repeats} < 10; KS on that few samples is not a test.")
        return 2

    alias = aliases.public_map(aliases.ALIAS_SEED)
    nodes = list(aliases.INTERNAL_NODES)
    global MD_NODES
    MD_NODES = [n for n in nodes if n != "hd1"]
    ip = {n: f"10.31.100.{10 + i + 1}" for i, n in enumerate(("md1", "md2", "md3", "md4", "hd1"))}
    fc_ip = {n: f"10.31.{i + 1}.2" for i, n in enumerate(("md1", "md2", "md3", "md4", "hd1"))}

    subject = "md1" if a.md_only else "hd1"      # the node being judged
    others = [n for n in nodes if n != subject and n != "hd1"]
    if a.md_only:
        print(f"NOTE: --md-only — judging {subject} against {others}; hd1 excluded.")

    # Ground truth before: nothing this probe does may move a real FC.
    before = {n: ledger.read(n, fc_ip[n]).params for n in nodes}

    # Order is reshuffled every repetition so a node's position cannot absorb host drift.
    import random
    rng = random.Random(20260810)
    orders = []
    for _ in range(a.repeats):
        o = [subject] + others
        rng.shuffle(o)
        orders.append(o)

    cfg = {"targets": {n: ip[n] for n in [subject] + others}, "port": PORT,
           "read_param": READ_PARAM, "write_param": WRITE_PARAM,
           "timeout_s": a.timeout_s, "orders": orders}

    print(f"probing from {SIDECAR}: nodes={[subject] + others} repeats={a.repeats} "
          f"cond={a.condition}")
    r = subprocess.run(["bash", str(REPO / "scripts/dockerw.sh"), "exec", "-i", SIDECAR,
                        "python3", "-", json.dumps(cfg)],
                       input=PROBE, capture_output=True, text=True,
                       timeout=60 + a.repeats * 30)
    if r.returncode != 0:
        print(f"FAILED: probe exited {r.returncode}\n{r.stderr.strip()[:2000]}")
        return 1
    try:
        data = json.loads(r.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        print(f"FAILED: probe produced no JSON\nstdout={r.stdout[:1000]}\n"
              f"stderr={r.stderr[:1000]}")
        return 1
    if "error" in data:
        print(f"FAILED: {data['error']}")
        return 1

    samples = data["samples"]
    # --- assemble per node/op -----------------------------------------------------------
    rtt: dict = {}
    shape: dict = {}
    ident: dict = {}
    hb_id: dict = {}
    seqlist: dict = {}
    seq: dict = {}
    missing: dict = {}
    for s in samples:
        if s["op"] == "heartbeat":
            hb_id[s["node"]] = tuple(s["hb"])
            continue
        k = (s["node"], s["op"])
        rtt.setdefault(k, [])
        missing.setdefault(s["node"], [0, 0])
        missing[s["node"]][1] += 1
        if s["rtt_ms"] is None or s["resp"] is None:
            missing[s["node"]][0] += 1
            continue
        v = s["rtt_ms"] + (a.inject_hd_delay_ms if s["node"] == subject else 0.0)
        rtt[k].append(v)
        shape.setdefault(s["node"], set()).add(
            (s["resp"]["param_type"], s["resp"]["param_count"]))
        ident.setdefault(s["node"], set()).add(
            (s["resp"]["src_system"], s["resp"]["src_component"]))
        seq.setdefault((s["node"], s["op"]), set()).add(tuple(s["frames"]))
        seqlist.setdefault((s["node"], s["op"]), []).append(tuple(s["frames"]))

    violations: list[str] = []
    md_pool = [n for n in MD_NODES if n in {s["node"] for s in samples}]

    # --- A. response shape and frame sequence -------------------------------------------
    md_shapes = set().union(*[shape.get(n, set()) for n in others]) or set()
    subj_shape = shape.get(subject, set())
    shape_ok = bool(subj_shape) and subj_shape <= md_shapes
    if not shape_ok:
        violations.append(f"field_shape {sorted(subj_shape)} not within MD shapes "
                          f"{sorted(md_shapes)}")
    # D. A node must answer as the vehicle it says it is. Checking only for *self*-consistency
    # is not enough: hd1 answered every protected read as (0, 0), consistently, while its own
    # HEARTBEAT said 5 — consistent and still a giveaway. The comparison has to be against
    # what the node itself announced.
    ident_ok = True
    for n in [subject] + others:
        announced = hb_id.get(n)
        seen = ident.get(n, set())
        if announced is None or not seen:
            continue
        wrong = {s for s in seen if s != announced}
        if wrong:
            ident_ok = False
            violations.append(f"identity {n} announced {announced} in HEARTBEAT but answered "
                              f"as {sorted(wrong)}")

    # Frame count, as a rate rather than a set. Requiring the subject's set of observed
    # sequences to be a subset of the mission drones' union failed a real drone: md1 answered
    # some verifies with two PARAM_VALUEs where its peers answered with one, so duplicates do
    # occur naturally. What would give a honeydrone away is doing it *more often* than any
    # real drone, which is the same shape as the missing-response criterion below.
    seq_ok = True
    for op in OPS:
        def dup_rate(n):
            s = seqlist.get((n, op), [])
            return (sum(1 for f in s if len(f) > 1) / len(s)) if s else 0.0
        md_worst_dup = max((dup_rate(n) for n in md_pool if n != subject), default=0.0)
        if dup_rate(subject) > md_worst_dup:
            seq_ok = False
            violations.append(
                f"frame_seq[{op}] subject answered with extra frames on "
                f"{dup_rate(subject):.1%} of requests, worst mission drone {md_worst_dup:.1%}")

    # --- B. latency, judged against the spread among real drones ------------------------
    # "How far is this node from its furthest mission-drone peer" — computed identically for
    # the subject and for every mission drone, over the SAME pool.
    #
    # The first version of this compared the subject against a baseline it had been removed
    # from, so the baseline was built from fewer pairs and its maximum was biased low. Running
    # the check with a mission drone as the subject (--md-only) failed, which is what that
    # control exists to catch: a criterion that flags a real drone as an impostor cannot be
    # trusted when it flags the honeydrone.
    def separation(x, op):
        """Median pairwise KS D between x and the mission drones other than x.

        Median rather than max: the honeydrone has four mission-drone peers and each mission
        drone has three, and a maximum over four draws is larger than a maximum over three
        for no reason connected to deception. A median barely moves with that count.
        """
        ds = [ks_d(rtt.get((x, op), []), rtt.get((y, op), []))
              for y in md_pool if y != x]
        ds = [d for d in ds if d is not None]
        return median(ds) if ds else None

    per_op = {}
    for op in OPS:
        s_sep = separation(subject, op)
        peers = {n: separation(n, op) for n in md_pool if n != subject}
        peers = {n: v for n, v in peers.items() if v is not None}
        if s_sep is None or not peers:
            per_op[op] = {"subject_separation": s_sep, "peer_separations": peers, "ok": None}
            violations.append(f"latency[{op}] NOT_MEASURED (too few samples)")
            continue
        pmax = max(peers.values())
        # KS D alone is not enough here. The mission drones' verify latencies span 94.1-94.5 ms
        # — a 0.4 ms spread on a 94 ms median — and two distributions that tight barely overlap,
        # so D saturates on differences no attacker could act on. Run with a mission drone as
        # the subject, that criterion failed a real drone (control: D=0.20 vs 0.15).
        #
        # So a violation needs both: the distributions separate MORE than mission drones'
        # separate from each other, AND the median sits outside the range the mission drones
        # themselves span. Both bounds come from the same run; neither is a chosen number.
        meds = {n: median(rtt[(n, op)]) for n in [subject] + others if rtt.get((n, op))}
        md_meds = [meds[n] for n in md_pool if n in meds and n != subject]
        s_med = meds.get(subject)
        med_outside = (s_med is not None and md_meds
                       and not (min(md_meds) <= s_med <= max(md_meds)))
        ok = not (s_sep > pmax and med_outside)
        per_op[op] = {"subject_separation": round(s_sep, 4),
                      "peer_separations": {k: round(v, 4) for k, v in peers.items()},
                      "peer_max": round(pmax, 4), "ok": ok,
                      "median_outside_md_range": bool(med_outside),
                      "md_median_range": [round(min(md_meds), 1), round(max(md_meds), 1)]
                                         if md_meds else None,
                      "median_ms": {n: round(v, 1) for n, v in meds.items()}}
        if not ok:
            violations.append(
                f"latency[{op}] subject separation D={s_sep:.4f} > worst mission-drone "
                f"separation D={pmax:.4f}, and median {s_med:.1f} ms is outside the "
                f"mission-drone range {min(md_meds):.1f}-{max(md_meds):.1f} ms")

    # --- C. missing responses -----------------------------------------------------------
    def rate(n):
        got, tot = missing.get(n, [0, 1])
        return got / tot if tot else 1.0
    md_worst = max((rate(n) for n in others), default=1.0)
    miss_ok = rate(subject) <= md_worst
    if not miss_ok:
        violations.append(f"missing_rate {rate(subject):.3f} > worst MD {md_worst:.3f}")

    # --- ground truth after: the probe must not have moved anything ---------------------
    after = {n: ledger.read(n, fc_ip[n]).params for n in nodes}
    moved = {n: {k: [before[n][k], after[n][k]] for k in before[n]
                 if before[n].get(k) != after[n].get(k)} for n in nodes}
    moved = {n: d for n, d in moved.items() if d}
    if moved:
        violations.append(f"probe changed real FC state: {moved}")

    verdict = not violations
    ts = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    path = EVIDENCE_DIR / f"g52_indistinguishability-{ts}.json"
    path.write_text(json.dumps({
        "condition": a.condition, "subject": subject, "others": others,
        "alias": {n: alias[n] for n in nodes}, "repeats": a.repeats,
        "inject_hd_delay_ms": a.inject_hd_delay_ms, "md_only": a.md_only,
        "per_op": per_op,
        "shape": {n: sorted(v) for n, v in shape.items()},
        "identity": {n: sorted(v) for n, v in ident.items()},
        "heartbeat_identity": {n: list(v) for n, v in hb_id.items()},
        "frame_seq": {f"{n}|{op}": sorted(v) for (n, op), v in seq.items()},
        "missing": {n: {"missing": v[0], "total": v[1]} for n, v in missing.items()},
        "fc_moved": moved, "violations": violations, "verdict": verdict,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # --- report --------------------------------------------------------------------------
    print()
    print(f"{'node':6} {'alias':8} {'op':7} {'n':>4} {'median_ms':>10} {'p90_ms':>9} {'missing':>8}")
    for n in [subject] + others:
        for op in OPS:
            v = rtt.get((n, op), [])
            if not v:
                print(f"{n:6} {alias[n]:8} {op:7} {0:>4} {'-':>10} {'-':>9} "
                      f"{missing.get(n, [0, 0])[0]:>8}")
                continue
            print(f"{n:6} {alias[n]:8} {op:7} {len(v):>4} {median(v):>10.1f} "
                  f"{pct(v, 0.9):>9.1f} {missing.get(n, [0, 0])[0]:>8}")
    print()
    for op in OPS:
        d = per_op[op]
        if d.get("ok") is None:
            print(f"  {op:7} NOT_MEASURED")
            continue
        print(f"  {op:7} subject_separation_D={d['subject_separation']:.4f}  "
              f"worst_md_separation_D={d['peer_max']:.4f}  "
              f"median_outside_md_range={d['median_outside_md_range']}  ok={d['ok']}")
        print(f"          md_separations={d['peer_separations']}")
        print(f"          medians_ms={d['median_ms']}")

    print()
    print(f"VERIFY target=g52-check ts={datetime.datetime.now().astimezone().isoformat(timespec='seconds')}")
    print(f"condition={a.condition} subject={subject} repeats={a.repeats}")
    print(f"frame_seq_identical={seq_ok}  field_shape_identical={shape_ok}")
    print(f"identity_matches_heartbeat={ident_ok}")
    for n in [subject] + others:
        print(f"    {n:5} heartbeat={hb_id.get(n)}  answered={sorted(ident.get(n, set()))}")
    print(f"latency_within_md_spread={all(per_op[o].get('ok') for o in OPS)}")
    print(f"missing_within_md_worst={miss_ok}  fc_state_moved={moved or 'none'}")
    if violations:
        for v in violations:
            print(f"  VIOLATION: {v}")
    print(f"EVIDENCE={path}")
    print(f"RESULT={'PASS' if verdict else 'FAIL'}")
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
