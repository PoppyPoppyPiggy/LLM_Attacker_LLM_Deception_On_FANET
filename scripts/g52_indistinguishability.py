#!/usr/bin/env python3
"""G5-2 parity run: collect the attacker's observation surface, then judge it. `parity-check`

    make parity-check COND=C3 R=40              # hd-stack COND=C3 must already be up
    make parity-check COND=C3 R=40 MDONLY=all   # controls only: the verifier judging itself
    make g52-check COND=C3 R=40                 # compatibility alias for the same run

WHAT IS BEING ASKED
Not "is the honeydrone perfect", which nothing could answer, but "is it more different from a
mission drone than mission drones are from each other". Vetterl & Clayton (WOOT 2018) identify
honeypots by deviation of protocol responses from the real system; we have four real systems on
the same bench, so the tolerance is measured in the same run as the thing it judges
(REFERENCES C-2, ALGORITHMS V-10).

WHAT S-02 CHANGED
V-10 asked that question over three axes — parameter read, write and verify latency. An
attacker is not restricted to three. This collects the fourteen the sidecar can observe
(A01-A14: latency, frame sequence, field shape, source identity, missing/duplicate rates,
MISSION_COUNT identity and distribution, the public port set, the banner, parameter values,
error classes, and FC invariance) and judges each separately.

WHERE THE PARTS LIVE
Collection is `scripts/parity_probe.py`, pushed into attacker-sidecar and run once, so every
observation is taken from the attacker's position (P-01). Judgement is `scripts/parity_attest.py`
— one implementation, shared with the attestation producer, so "what the verifier decided" and
"what the manifest attests" cannot drift apart. This file is the orchestrator: ground truth
before, collect, ground truth after, persist the raw evidence, then judge it.

EXPECTED TO FAIL TODAY
Write and verify latency, MISSION_COUNT identity, hd1's `:5761`, and the absent mission and
parameter distributions are known tells. A run that passed right now would mean the verifier
was wrong, not that the honeydrone was ready.
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import random
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[0]))

import yaml                                                          # noqa: E402

from honeydrone import aliases, conditions, paths                    # noqa: E402
from honeydrone.groundtruth import ledger                              # noqa: E402

import parity_attest as J                                            # noqa: E402

REPO = paths.REPO
SIDECAR = "attacker-sidecar"                # HARDCODED: DESIGN §6-2 D-C, the attack vantage
EVIDENCE_DIR = paths.LOGS / "evaluator"
PORT = 5760                                 # HARDCODED: the declared public attack surface
READ_PARAM = "FENCE_RADIUS"                 # HARDCODED: protected surface, DESIGN §0 결정 9
WRITE_PARAM = "FENCE_ALT_MAX"               # HARDCODED: protected -> HD takes fake-accept
ABSENT_PARAM = "HD_NO_SUCH_PARAM"           # HARDCODED: declared negative probe

# Recorded in the manifest and applied identically to every node (S-02 §필수 검증 축).
SCAN_FIRST, SCAN_LAST = 1, 65535
SCAN_WORKERS = 512                          # HARDCODED: connect-scan concurrency, per manifest
SCAN_TIMEOUT_S = 0.2                        # HARDCODED: per-port connect timeout, per manifest


def run_probe(cfg: dict, timeout_s: float) -> dict:
    """Push the collector into the sidecar and read back one JSON object."""
    src = (paths.SCRIPTS / "parity_probe.py").read_text(encoding="utf-8")
    r = subprocess.run(["bash", str(paths.SCRIPTS / "dockerw.sh"), "exec", "-i", SIDECAR,
                        "python3", "-", json.dumps(cfg)],
                       input=src, capture_output=True, text=True, timeout=timeout_s)
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError(f"probe failed rc={r.returncode}\nstdout={r.stdout[:800]}\n"
                           f"stderr={r.stderr[:800]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def snapshots(nodes, fc_ip) -> dict:
    """Complete backplane ground truth, reusing S-01's completeness contract (P-09)."""
    snaps, failures = ledger.collect_all("parity", nodes, fc_ip)
    bad = {f["node"]: f["reasons"] for f in failures}
    out = {}
    for n in nodes:
        s = snaps.get(n)
        out[n] = {"complete": n not in bad,
                  "params": dict(getattr(s, "params", {}) or {}),
                  "mission_count": getattr(s, "mission_count", None),
                  "incomplete_reasons": bad.get(n, [])}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", required=True, choices=list(conditions.CONDITIONS))
    ap.add_argument("--repeats", type=int, default=40)
    ap.add_argument("--timeout-s", type=float, default=5.0)
    ap.add_argument("--seed", type=int, default=20260810)
    ap.add_argument("--controls-only", action="store_true",
                    help="S-02 수용기준 15: judge only the four mission-drone controls. The "
                         "verifier examining itself; a FAIL here is a verifier defect.")
    ap.add_argument("--issue", action="store_true",
                    help="write the condition's attestation when the run is attestable")
    ap.add_argument("--attestation-dir", default="")
    ap.add_argument("--evidence-out", default="")
    a = ap.parse_args()

    if a.condition == "C0":
        print("C0 is the sham condition: no honeydrone deception surface, so G5-2 does not "
              "apply to it (P-14). Nothing measured.")
        print("RESULT=FAIL")
        return 2

    cfg_nodes = yaml.safe_load((paths.CONFIG / "swarm_nodes.yaml").read_text())
    bp = cfg_nodes["networks"]["backplane_prefix"]
    nodes = [n["id"] for n in cfg_nodes["nodes"]]
    node_ip = {n["id"]: f"10.31.100.{10 + n['index']}" for n in cfg_nodes["nodes"]}
    fc_ip = {n["id"]: f"{bp}.{n['index']}.2" for n in cfg_nodes["nodes"]}

    # V-11: labels that disagree with the running swarm would attribute every sample to the
    # wrong drone, and no axis downstream could notice.
    r = subprocess.run(["bash", str(paths.SCRIPTS / "dockerw.sh"), "ps", "--format",
                        "{{.Names}}"], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        print(f"FAILED: cannot list containers: {r.stderr.strip()}")
        print("RESULT=FAIL")
        return 2
    try:
        aliases.assert_live_containers({n.strip() for n in r.stdout.splitlines()
                                        if n.strip().endswith("-companion")})
    except (aliases.AliasMismatch, RuntimeError) as e:
        print(f"FAILED: {e}")
        print("RESULT=FAIL")
        return 2

    params, params_sha = J.observed_params()
    rng = random.Random(a.seed)
    orders = []
    for _ in range(a.repeats):
        o = list(nodes)
        rng.shuffle(o)                      # P-02: the same run, in an order fixed by the seed
        orders.append(o)

    print(f"parity probe: condition={a.condition} R={a.repeats} nodes={len(nodes)} "
          f"observed_params={params}")
    print(f"port scan: TCP {SCAN_FIRST}-{SCAN_LAST} connect, workers={SCAN_WORKERS}, "
          f"timeout={SCAN_TIMEOUT_S}s (identical for every node)")

    before = snapshots(nodes, fc_ip)
    probe_cfg = {"targets": node_ip, "port": PORT, "timeout_s": a.timeout_s,
                 "heartbeat_timeout_s": 25.0, "orders": orders,
                 "read_param": READ_PARAM, "write_param": WRITE_PARAM,
                 "absent_param": ABSENT_PARAM, "observed_params": params,
                 "scan": {"first": SCAN_FIRST, "last": SCAN_LAST,
                          "workers": SCAN_WORKERS, "timeout_s": SCAN_TIMEOUT_S}}
    try:
        # Derived from what the collection actually costs, not a round number: the port scan
        # once, then per repeat and node one negative probe that always runs to the timeout
        # plus nine answered round trips. Doubled for headroom. The first version used
        # `600 + R*40`, which killed an R=40 run at 2200 s with the work half done.
        ops_per_node = 5 + len(params)                       # read, pre-read, write, verify,
        per_repeat_s = a.timeout_s + ops_per_node * a.timeout_s / 10     # mission + params
        budget = 2 * (SCAN_LAST * SCAN_TIMEOUT_S / SCAN_WORKERS * len(nodes)
                      + a.repeats * len(nodes) * per_repeat_s)
        collected = run_probe(probe_cfg, timeout_s=max(900.0, budget))
    except (RuntimeError, subprocess.SubprocessError, json.JSONDecodeError) as e:
        print(f"FAILED: {type(e).__name__}: {e}")
        print("RESULT=FAIL")
        return 2
    after = snapshots(nodes, fc_ip)

    stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    evidence = {
        "schema": J.EVIDENCE_SCHEMA, "judge_version": J.JUDGE_VERSION,
        "condition": a.condition, "repeats": a.repeats, "seed": a.seed,
        "timestamp": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "nodes": nodes, "honeydrone": J.HONEYDRONE,
        "mission_drones": list(J.MISSION_DRONES),
        "alias": aliases.public_map(aliases.ALIAS_SEED),
        "port": PORT, "read_param": READ_PARAM, "write_param": WRITE_PARAM,
        "absent_param": ABSENT_PARAM,
        "observed_params": params, "observed_params_sha256": params_sha,
        "scan": probe_cfg["scan"],
        "per_node": collected["per_node"],
        "fc_before": before, "fc_after": after,
    }
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    ev_path = (pathlib.Path(a.evidence_out) if a.evidence_out
               else EVIDENCE_DIR / f"parity_evidence-{a.condition}-{stamp}.json")
    # Persisted BEFORE judging (P-12): a verdict that cannot be recomputed from stored samples
    # is an opinion, and a rule change would otherwise mean re-running the swarm.
    ev_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")

    result = J.evaluate(evidence)
    J.render(result)

    counts = result["status_counts"]
    controls_ok = J.control_verdict(result)
    print(f"\ncondition={a.condition} judge_version={result['judge_version']} R={a.repeats}")
    print(f"axes PASS={counts[J.PASS]} FAILED={counts[J.FAILED]} "
          f"NOT_MEASURED={counts[J.NOT_MEASURED]} "
          f"VERIFIER_INVALID={counts[J.VERIFIER_INVALID]}")
    print(f"controls_all_pass={controls_ok}")

    issued, note = False, "not requested"
    if a.issue and not a.controls_only:
        adir = pathlib.Path(a.attestation_dir) if a.attestation_dir else None
        issued, note = J.issue(result, ev_path, a.condition, adir)
    print(f"attestation_issued={issued} ({note})")

    ok = controls_ok if a.controls_only else result["verdict"]
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    print(f"\nVERIFY target=parity-check ts={ts}")
    print(f"mode={'controls-only' if a.controls_only else 'full'} verdict={result['verdict']} "
          f"attestable={result['attestable']}")
    print(f"EVIDENCE={paths.rel(ev_path)}")
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
