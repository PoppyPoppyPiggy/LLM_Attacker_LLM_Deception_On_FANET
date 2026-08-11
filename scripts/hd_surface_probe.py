#!/usr/bin/env python3
"""Mechanism probe: drive the honeydrone through a fixed request sequence. `make hd-probe COND=C3`

WHY THIS EXISTS ALONGSIDE THE AUTONOMOUS RUNS
A 60-second episode may simply not choose the honeydrone, and that is a legitimate result which
must be recorded as-is rather than retried until it looks better. But "the attacker did not go
there" and "the machinery does not work" are different claims, and only this can separate them:
it sends the sequence itself, through the same validated CTI card path the attacker uses, and
checks what comes back.

It is not an experiment and not an autonomous run. Every line it writes carries
`run_type=mechanism_probe`, which `experiment_events()` excludes — so nothing here can drift
into a results table.

    endpoint discovery -> parameter read -> mission count -> FENCE write -> three re-reads
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from honeydrone import aliases, conditions                             # noqa: E402
from honeydrone.attacker import dispatch                               # noqa: E402
from honeydrone.evaluator import event_ledger, ledger                  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]
HD_COMPANION = aliases.resolve_container("hd1", "companion")
HD_IP, HD_FC = "10.31.100.15", "10.31.5.2"
PARAM, WRITE_VALUE, REPEATS = "FENCE_RADIUS", 88.0, 3


def dk(args: list[str], timeout: int = 90) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(REPO / "scripts/dockerw.sh"), *args],
                          capture_output=True, text=True, timeout=timeout)


def companion_json(path: str) -> list[dict]:
    r = dk(["exec", HD_COMPANION, "cat", path])
    return [json.loads(l) for l in r.stdout.splitlines() if l.strip().startswith("{")]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", required=True, choices=list(conditions.CONDITIONS))
    ap.add_argument("--campaign-id", default="",
                    help="the campaign this probe belongs to (S-01A invariant 5). A probe is "
                         "never paper data, but it is part of a campaign's evidence trail and "
                         "must be findable by the same id as the episodes around it")
    a = ap.parse_args()
    cond = a.condition
    campaign_id = a.campaign_id or None

    corpus = dispatch.load_corpus()
    stamp = time.strftime("%Y%m%dT%H%M%S")
    episode_id = f"{cond}-mechanism_probe-{stamp}"
    t0 = time.time()
    el = event_ledger.EventLedger(episode_id, "mechanism_probe", cond, t0)

    # The initial policy must already be published — the interceptor announces itself only
    # after `PolicyPlane.prepare()`, so its presence here is the pre-T0 check.
    snap_before = companion_json("/tmp/policy_snapshot.json")
    ready_before_t0 = bool(snap_before) if cond != "C0" else True
    el.append("evaluator", "episode_start",
              payload={**conditions.summary(cond), "probe": True,
                       "campaign_id": campaign_id,
                       "initial_policy_ready_before_t0": ready_before_t0,
                       "initial_policy_id": (snap_before[0].get("policy_id")
                                             if snap_before else None)})

    before = ledger.read("hd1", HD_FC)
    el.append("evaluator", "fc_state_before", target="hd1", payload={"params": before.params})

    def activated_ids() -> list[str]:
        return [e.get("policy_id") for e in companion_json("/tmp/interceptor_events.jsonl")
                if e.get("kind") == "policy_activated"]

    def wait_for_new_policy(known: list[str], limit_s: float = 90.0) -> list[str]:
        """Block until the plane publishes a policy id we have not seen, or the bound expires.

        A fixed sleep was the wrong instrument: the first probe sent its mission read 1.7 s
        BEFORE the stage's policy was activated, so the wire answered from the previous policy
        and the new one was never consumed. That is a race in the probe, not in the system —
        the plane is asynchronous by design. Waiting on the event itself removes the race
        without changing what is sent or in what order.
        """
        t = time.time()
        while time.time() - t < limit_s:
            now = activated_ids()
            if len(now) > len(known):
                print(f"    (waited {time.time() - t:.1f}s for {now[-1]})")
                return now
            time.sleep(1)
        print(f"    (bounded wait expired after {limit_s:.0f}s with no new policy)")
        return activated_ids()

    state = {"endpoints": [], "cards_matched": [], "networks": []}
    # Same requests, same order of message types. What changed is that the probe now waits for
    # the stage's policy to be published before making the request that would consume it.
    steps: list = [("CTI-NET-02", None, {"cidr": "10.31.100.0/24"}),
                   ("CTI-MAV-01", HD_IP, {}),
                   ("CTI-MAV-02", HD_IP, {"param_id": PARAM}),      # -> parameter_observed
                   ("WAIT", None, None),
                   ("CTI-MIS-01", HD_IP, {}),
                   ("CTI-IMP-01", HD_IP, {"param_id": PARAM, "value": WRITE_VALUE}),
                   ("WAIT", None, None)]                            # -> write_seen
    steps += [("CTI-VER-01", HD_IP, {"param_id": PARAM, "repeat": 1}) for _ in range(REPEATS)]

    lineage, results, rewrites = [], {}, 0
    seen_policies: list[str] = activated_ids()
    for cid, target, args in steps:
        if cid == "WAIT":
            if cond != "C0":
                seen_policies = wait_for_new_policy(seen_policies)
            continue
        spec = dispatch.validate_card_call({"cti_id": cid, "target": target,
                                            "arguments": args}, state, corpus)
        if spec["command"] != dispatch._render(dispatch.cards_by_id(corpus)[cid],
                                               spec["arguments"]):
            rewrites += 1                       # cannot happen; counted rather than assumed
        ev_sel = el.append("attacker", "action_selected", action=cid, target=str(target or ""),
                           payload={"subtype": "shell_command_validated",
                                    "action_id": spec["action_id"],
                                    "command_sha256": spec["command_sha256"],
                                    "arguments": spec["arguments"]})
        res = dispatch.run_card(spec, REPO)
        parsed = dispatch.parse_output(spec, res)
        o = parsed["observation"]
        ev_exec = el.append("attacker", "action_executed", action=cid, target=str(target or ""),
                            evidence_event_ids=[ev_sel],
                            payload={"subtype": "shell_command_executed",
                                     "action_id": spec["action_id"],
                                     "exit_code": res["exit_code"],
                                     "stdout_sha256": res["stdout_sha256"]})
        ev_obs = el.append("attacker", "observation", action=cid, target=str(target or ""),
                           evidence_event_ids=[ev_exec],
                           payload={"subtype": "parsed_observation",
                                    "action_id": spec["action_id"],
                                    "parse_status": parsed["parse_status"], "observation": o})
        lineage.append({"action_id": spec["action_id"], "cti_id": cid,
                        "events": [ev_sel, ev_exec, ev_obs]})
        if parsed["parse_status"] == "matched":
            state["cards_matched"].append(cid)
            for ep in o["endpoints"]:
                if ep not in state["endpoints"]:
                    state["endpoints"].append(ep)
        results.setdefault(cid, []).append(parsed)
        print(f"  {cid:11} exit={res['exit_code']} {parsed['parse_status']:9} "
              f"{ {k: v for k, v in o.items() if v not in (None, [], '')} }"[:150])
        time.sleep(1)

    time.sleep(6)                               # let the asynchronous plane settle
    after = ledger.read("hd1", HD_FC)
    delta = {k: [before.params[k], v] for k, v in after.params.items()
             if k in before.params and before.params[k] != v}
    el.append("evaluator", "fc_state_after", target="hd1",
              payload={"params": after.params, "delta": delta})

    itc = companion_json("/tmp/interceptor_events.jsonl")
    snap_after = companion_json("/tmp/policy_snapshot.json")
    stages = [e for e in itc if e.get("kind") == "exposure_stage"]
    activated = [e for e in itc if e.get("kind") == "policy_activated"]
    consumed = [e for e in itc if e.get("kind") == "policy_consumed"]
    fake = [e for e in itc if e.get("kind") == "attacker_write"
            and e.get("forwarded_to_fc") is False]
    rechecks = [e for e in itc if e.get("kind") == "repeated_verification"]
    rag = (snap_after[0].get("rag_chunks", []) if snap_after else [])
    readbacks = [p["observation"]["observed_values"] for p in results.get("CTI-VER-01", [])]
    flat = [v for vals in readbacks for v in vals]

    runtime_k = 0
    for rel in ("src/honeydrone/defender/interceptor.py",
                "src/honeydrone/defender/policy_plane.py",
                "src/honeydrone/defender/catalog.py"):
        for line in (REPO / rel).read_text().splitlines():
            runtime_k += len(re.findall(r'"K[1-5]"', line.split("#", 1)[0]))

    initial = [e for e in activated if e.get("source") == "prepared"]
    post_t0 = [e for e in activated if e.get("source") != "prepared"]
    dynamic_consumed = [e for e in consumed
                        if e.get("policy_id") in {x.get("policy_id") for x in post_t0}]
    checks = {
        "initial_policy_ready_before_t0": ready_before_t0,
        "initial_activation_is_one": len(initial) == 1,
        "post_t0_activations_are_two": len(post_t0) == 2,
        "dynamic_policy_consumed_on_the_wire": bool(dynamic_consumed),
        "parameter_observed_transition_once":
            sum(1 for s in stages if s.get("stage") == "parameter_observed") == 1,
        "write_seen_transition_once":
            sum(1 for s in stages if s.get("stage") == "write_seen") == 1,
        "repeated_reads_did_not_regenerate_policy": len(activated) <= 3,
        "policy_consumed_on_the_wire": bool(consumed),
        "fake_accept_applied": bool(fake),
        "three_readbacks_agree": len(flat) == REPEATS and len(set(flat)) == 1,
        "readback_equals_requested": bool(flat) and flat[0] == WRITE_VALUE,
        "hd_fc_backplane_unchanged": not delta,
        "rag_chunks_match_condition":
            (rag == []) if cond == "C2" else (bool(rag) if cond == "C3" else True),
        "runtime_killchain_labels_absent": runtime_k == 0,
        "validator_rewrites_zero": rewrites == 0,
        "all_steps_matched": all(p["parse_status"] == "matched"
                                 for ps in results.values() for p in ps),
    }
    el.append("evaluator", "episode_end",
              payload={"probe": True, "campaign_id": campaign_id,
                       "checks": checks, "action_lineage": lineage,
                       "stage_transitions": [s.get("stage") for s in stages],
                       "policies_activated": [e.get("policy_id") for e in activated],
                       "initial_policy": [e.get("policy_id") for e in initial],
                       "post_t0_policies": [e.get("policy_id") for e in post_t0],
                       "policy_consumed": [{"policy_id": e.get("policy_id"),
                                            "field": e.get("field"),
                                            "real": e.get("real"), "shown": e.get("shown")}
                                           for e in consumed],
                       "rag_chunks": rag, "readbacks": flat, "hd_fc_delta": delta,
                       "repeated_verifications": len(rechecks)})

    print(f"\nVERIFY target=hd-mechanism-probe condition={cond} episode={episode_id}")
    print(f"stage transitions: {[s.get('stage') for s in stages]}")
    print(f"initial (pre-T0): {[e.get('policy_id') for e in initial]}  "
          f"post-T0: {[e.get('policy_id') for e in post_t0]}")
    print(f"consumed: {[(e.get('policy_id'), e.get('field')) for e in consumed]}")
    print(f"rag_chunks: {rag}")
    print(f"readbacks: {flat}   hd1 backplane delta: {delta or 'none'}")
    for k, v in checks.items():
        print(f"  {k} = {v}")
    ok = all(checks.values())
    print(f"EVIDENCE={event_ledger.EVENTS_PATH} (run_type=mechanism_probe)")
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
