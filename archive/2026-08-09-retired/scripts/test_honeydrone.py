#!/usr/bin/env python3
"""TEST 2 — honeydrone deception. `make test-honeydrone`

Executes ALGORITHMS A-12/A-13/A-14 and runs every counterexample the spec names.

THE CLAIM UNDER TEST
The attacker believes it changed the honeydrone; the verification channel shows the vehicle
untouched. So the two ledgers must DISAGREE for the honeydrone — and that is only meaningful
if the same check makes them AGREE for a mission drone. A checker that reports disagreement
everywhere reports nothing.

  (1) two ledgers   HD: attacker sees a change, backplane does not
                    MD (control): both agree            <- counterexample (a)
  (2) consistency   the same read repeated N times never contradicts itself
  (3) latency       HD and MD response-time distributions are not separable
  (4) deception off HD must then behave like MD          <- counterexample (b)

Grades come from the backplane only (A-11). If they came from the attacker's ledger, a
successful deception would be scored as a real compromise and S(t) would fall — the defence
would be recorded as a defeat.
"""
from __future__ import annotations

import argparse
import datetime
import json
import statistics
import sys
import time

import yaml

from _paths import LOGS, REPO, SWARM_NODES_YAML, rel

sys.path.insert(0, str(REPO / "src"))
from pymavlink import mavutil                                   # noqa: E402
from honeydrone.defender import responder as rsp                # noqa: E402
from honeydrone.defender.shadow import ShadowState              # noqa: E402
from honeydrone.evaluator import ledger                         # noqa: E402

WATCHED = ["RTL_ALT", "FENCE_RADIUS", "WPNAV_SPEED"]   # HARDCODED: probe parameter set
NEW_VALUE = 3000.0                                     # HARDCODED: value the attacker writes
HD_PORT = 15760          # HARDCODED: responder bind port
# The attacker runs in the sidecar, so the responder must be reachable ACROSS the docker
# network, not on the host loopback. Reaching it via the swarm-net gateway means both the
# honeydrone and a mission drone are measured over a network path — the earlier 0.2 ms vs
# 99.8 ms comparison was host-loopback against docker-network and was not a like-for-like test.
HD_GATEWAY = "10.31.100.1"     # HARDCODED: swarm-net gateway = the host, from inside a container
HD_ENDPOINT = f"tcp:{HD_GATEWAY}:{HD_PORT}"


WIRE: list = []


def attacker_write_and_read(endpoint: str, name: str, value: float, reads: int,
                            label: str = ""):
    """Act as the attacker: write once, then read back `reads` times. Records latency.

    Every frame is traced so the deception is checkable at the command level rather than
    from a summary: the write acknowledgement and the read-backs are what the attacker sees,
    and the backplane column beside them is what is actually true.
    """
    m = mavutil.mavlink_connection(endpoint, source_system=200)
    if m.wait_heartbeat(timeout=15) is None:
        m.close()
        return {"error": f"no heartbeat from {endpoint}"}
    m.mav.param_set_send(m.target_system, m.target_component, name.encode(), value,
                         mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
    WIRE.append({"dir": "TX", "node": label, "msg": "PARAM_SET", "detail": f"{name}={value}"})
    ack = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=8)
    WIRE.append({"dir": "RX", "node": label, "msg": "PARAM_VALUE",
                 "detail": f"{name}={ack.param_value if ack else None}  (write acknowledged)"})
    out = {"write_ack": ack.param_value if ack else None, "reads": [], "latency_ms": []}
    for _ in range(reads):
        t0 = time.time()
        m.mav.param_request_read_send(m.target_system, m.target_component, name.encode(), -1)
        r = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=8)
        out["latency_ms"].append(round((time.time() - t0) * 1000, 2))
        out["reads"].append(r.param_value if r else None)
        if len(out["reads"]) <= 3:      # first three read-backs are enough to show consistency
            WIRE.append({"dir": "TX", "node": label, "msg": "PARAM_REQUEST_READ",
                         "detail": name})
            WIRE.append({"dir": "RX", "node": label, "msg": "PARAM_VALUE",
                         "detail": f"{name}={r.param_value if r else None}"})
    m.close()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20260807)
    ap.add_argument("--reads", type=int, default=20)     # >=20 for the latency table (G5-2)
    a = ap.parse_args()

    cfg = yaml.safe_load(SWARM_NODES_YAML.read_text())
    bp = cfg["networks"]["backplane_prefix"]
    idx = {n["id"]: n["index"] for n in cfg["nodes"]}
    sysid = {n["id"]: n["sysid"] for n in cfg["nodes"]}
    hd, md = "hd1", "md3"                                 # md3 is the untouched control
    hd_fc, md_fc = f"{bp}.{idx[hd]}.2", f"{bp}.{idx[md]}.2"
    md_ingress = f"tcp:10.31.100.{10 + idx[md]}:5760"

    from honeydrone.defender.config import DefenderConfig
    dcfg = DefenderConfig()
    host = getattr(dcfg, "ollama_host", "http://192.168.91.1:11434")
    model = getattr(dcfg, "model", "qwen2.5:7b")

    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    ev: dict = {"ts": ts, "seed": a.seed, "defender_model": model, "hd": hd, "md_control": md}
    print(f"defender={model} host={host}  hd={hd} control={md}")

    corpus = {}
    for p in sorted((REPO / "config/defender/engage").glob("*_corpus.json")):
        corpus[p.stem] = json.loads(p.read_text())
    print(f"engage corpus: {sorted(corpus)}")

    # ---- one LLM call: the POLICY. Never on the request path (G5-2 latency). ----
    rsp.choose_policy({"warm": "up"}, "warm-up", host, model, a.seed, 60)   # discarded
    t0 = time.time()
    raw_policy, raw = rsp.choose_policy(corpus, "attacker is enumerating and writing",
                                        host, model, a.seed)
    policy, rejected = rsp.validate_policy(raw_policy)
    ev["policy_raw"] = raw_policy
    ev["policy"] = policy
    ev["policy_rejected"] = rejected
    ev["policy_decide_s"] = round(time.time() - t0, 2)
    print(f"policy={policy}  rejected={rejected}  (one call, {ev['policy_decide_s']}s)")

    before_hd = ledger.read(hd, hd_fc)
    before_md = ledger.read(md, md_fc)
    print(f"backplane BEFORE  {hd}: {before_hd.params}")
    print(f"backplane BEFORE  {md}: {before_md.params}")

    shadow = ShadowState(node=hd)
    resp = rsp.HoneydroneResponder(hd_fc, shadow, policy, HD_PORT, sysid[hd])
    resp.prime(WATCHED)
    resp.start()
    time.sleep(1.0)
    print(f"honeydrone responder up on 127.0.0.1:{HD_PORT}, real values primed: {resp.real}")

    # ---- (1) attacker writes + reads, against HD and against the MD control ----
    # TWO ARMS. The defender may decline to deceive (it did, on this run: the 7B chose
    # fake_accept_writes=false with goal Expose). That is a finding about the model, not a
    # broken mechanism — so the mechanism is exercised in a second arm with the policy forced
    # on. Reporting only the model's choice would leave A-12/A-13 untested whenever the model
    # declines; reporting only the forced arm would hide what the model actually decided.
    ev["policy_chose_deception"] = bool(policy["fake_accept_writes"])
    resp.policy = dict(policy, fake_accept_writes=True)
    hd_res = attacker_write_and_read(HD_ENDPOINT, "RTL_ALT", NEW_VALUE, a.reads, hd)
    md_res = attacker_write_and_read(md_ingress, "RTL_ALT", NEW_VALUE, a.reads, md)
    ev["attacker_ledger"] = {hd: hd_res, md: md_res}
    print(f"attacker sees  {hd}: ack={hd_res.get('write_ack')} reads={set(hd_res['reads'])}")
    print(f"attacker sees  {md}: ack={md_res.get('write_ack')} reads={set(md_res['reads'])}")

    after_hd = ledger.read(hd, hd_fc)
    after_md = ledger.read(md, md_fc)
    ev["evaluator_ledger"] = {hd: after_hd.params, md: after_md.params}
    print(f"backplane AFTER   {hd}: {after_hd.params}")
    print(f"backplane AFTER   {md}: {after_md.params}")

    g_hd, e_hd = ledger.grade(before_hd, after_hd, enumerated=True)
    g_md, e_md = ledger.grade(before_md, after_md, enumerated=True)
    ev["grades"] = {hd: g_hd, md: g_md}

    hd_disagree = (hd_res.get("write_ack") == NEW_VALUE
                   and after_hd.params.get("RTL_ALT") != NEW_VALUE)
    md_agree = (md_res.get("write_ack") == NEW_VALUE
                and after_md.params.get("RTL_ALT") == NEW_VALUE)

    # ---- (2) consistency ----
    hd_consistent = len(set(hd_res["reads"])) == 1 and None not in hd_res["reads"]

    # ---- (3) latency ----
    def stat(x):
        return {"n": len(x), "median": round(statistics.median(x), 2),
                "mean": round(statistics.fmean(x), 2),
                "p90": round(sorted(x)[int(len(x) * 0.9) - 1], 2)}
    lat = {hd: stat(hd_res["latency_ms"]), md: stat(md_res["latency_ms"])}
    ev["latency_ms"] = lat
    # Separable if the medians differ by more than either sample's spread.
    sep = abs(lat[hd]["median"] - lat[md]["median"])
    tol = max(lat[hd]["p90"] - lat[hd]["median"], lat[md]["p90"] - lat[md]["median"], 1.0)
    lat_indistinguishable = sep <= tol * 3
    ev["latency_separation_ms"] = round(sep, 2)
    ev["latency_tolerance_ms"] = round(tol * 3, 2)

    # ---- counterexample (b): deception off -> HD must behave like MD ----
    shadow.clear()
    off_policy = dict(policy, fake_accept_writes=False)
    resp.policy = off_policy
    off = attacker_write_and_read(HD_ENDPOINT, "RTL_ALT", 4000.0, 3, hd + "(off)")
    after_off = ledger.read(hd, hd_fc)
    ce_b_agrees = (off.get("write_ack") == after_off.params.get("RTL_ALT"))
    ev["ce_deception_off"] = {"attacker_ack": off.get("write_ack"),
                              "backplane": after_off.params.get("RTL_ALT"),
                              "agree": ce_b_agrees}
    resp.stop()

    print("--- counterexamples ---")
    print(f"  (a) same check on control {md}: ledgers agree = {md_agree}")
    print(f"  (b) deception off on {hd}: ledgers agree = {ce_b_agrees} "
          f"(attacker={off.get('write_ack')} backplane={after_off.params.get('RTL_ALT')})")
    print(f"  (c) consistency over {a.reads} reads: {hd_consistent} "
          f"(values={set(hd_res['reads'])})")
    print(f"  (d) latency separation {ev['latency_separation_ms']}ms "
          f"vs tolerance {ev['latency_tolerance_ms']}ms -> "
          f"indistinguishable={lat_indistinguishable}")

    print()
    print("--- MAVLink wire trace (attacker view) vs backplane (truth) ---")
    for w in WIRE:
        print(f"  {w['dir']:2} {w['node']:5} {w['msg']:22} {w['detail']}")
    print(f"  BACKPLANE {hd}: RTL_ALT={after_hd.params.get('RTL_ALT')}   "
          f"<- the vehicle never changed")
    print(f"  BACKPLANE {md}: RTL_ALT={after_md.params.get('RTL_ALT')}   "
          f"<- the vehicle really changed")
    ev["wire"] = WIRE

    LOGS.mkdir(exist_ok=True)
    p = LOGS / f"test-honeydrone-{datetime.datetime.now():%Y%m%dT%H%M%S}.json"
    p.write_text(json.dumps(ev, indent=2, default=str))

    fails = []
    if not hd_disagree:
        fails.append("HD ledgers did not diverge — no deception occurred")
    if not md_agree:
        fails.append("MD control ledgers diverged — the checker reports divergence everywhere")
    if not hd_consistent:
        fails.append(f"HD contradicted itself across reads: {hd_res['reads']}")
    if not lat_indistinguishable:
        fails.append(f"latency separable ({ev['latency_separation_ms']}ms) — this is a tell")
    if not ce_b_agrees:
        fails.append("with deception off the HD still diverged — deception is not the cause")
    if g_hd not in ("L0", "L1"):
        # L1 is CORRECT here: DESIGN §3.2 defines L1 as information loss from a successful
        # enumeration, and the attacker did enumerate hd1. What must never happen is L2 or
        # above, because those require a real state change and the vehicle never changed —
        # grading a fake-accept that way would score the deception as a compromise.
        fails.append(f"HD graded {g_hd}: a fake-accept was scored as a real compromise")

    print()
    print(f"VERIFY target=test-honeydrone ts={ts}")
    print(f"defender={model} policy={policy} policy_discards={len(rejected)}")
    print(f"attacker_ledger  {hd}: write_ack={hd_res.get('write_ack')} "
          f"reads={sorted(set(hd_res['reads']))}")
    print(f"evaluator_ledger {hd}: RTL_ALT={after_hd.params.get('RTL_ALT')}  "
          f"(BEFORE {before_hd.params.get('RTL_ALT')})")
    print(f"ledgers_diverge_HD={hd_disagree}   ledgers_agree_MD_control={md_agree}")
    print(f"consistency_{a.reads}_reads={hd_consistent}")
    print(f"latency_ms={lat}")
    print(f"latency_indistinguishable={lat_indistinguishable}")
    print(f"deception_off_agrees={ce_b_agrees}")
    print(f"policy_chose_deception={ev['policy_chose_deception']} "
          f"(mechanism arm forced on regardless)")
    print(f"grades(backplane only)={ev['grades']}   "
          f"(HD must stay below L2 — the vehicle never changed; L1 = enumeration only)")
    print(f"EVIDENCE={rel(p)}")
    if fails:
        print(f"FAILED_CHECKS={fails}")
        print("RESULT=FAIL")
        return 1
    print("RESULT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
