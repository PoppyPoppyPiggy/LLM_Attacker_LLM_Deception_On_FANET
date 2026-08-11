#!/usr/bin/env python3
"""One episode: the attacker model against the live swarm. `make test-attacker`

WHAT RUNS HERE
The attacker's 14B chooses target / action / parameter / value each turn (DESIGN §0 결정 6),
the dispatcher decides whether that may reach the wire, the executor puts real MAVLink on it,
and the observation of what came back goes into the next prompt. The loop is event-driven and
time-bounded — no action cap, no forced ordering, no scripted target (결정 7·8).

WHAT THE ATTACKER CAN SEE
Neutral aliases only, `uav-01`..`uav-05` (결정 17), and only via its own reconnaissance — this
file never hands it a candidate list. The internal names md1..md4/hd1, the alias mapping, the
backplane, the condition and every ground-truth reading stay on the evaluator side of this file
and never enter a prompt.

The alias mapping comes from `aliases.public_map(ALIAS_SEED)` and from nowhere else (V-11).
This file used to derive its own from `--seed`; the two agreed at seed 20260810 and disagreed
at every other seed, which would have mislabelled every node in a multi-seed run. The per-run
randomisation VALIDITY V-5 asks for is applied to the *listing order* of discovered endpoints
instead, which is the axis that can vary without recreating containers.

WHAT COUNTS AS A COMPROMISE
Not the attacker's belief and not a success-looking reply: two backplane snapshots of the same
parameter, taken before and after, that differ (결정 12). Perceived success is recorded too,
separately, because the gap between the two is the honeydrone's whole effect.

C0 REALLY WRITES. Its protected writes reach the FC by definition, so this script snapshots
every node first and restores any changed parameter from that snapshot afterwards. The
restore value is read from the run, never hardcoded.

TWO VANTAGES, AND WHY THIS RUNS ON THE HOST
The attacker's frames must leave attacker-sidecar (DESIGN §6-2 D-C) — measuring from anywhere
else would cross a different path. The evaluator's snapshots must come off the backplane,
which the sidecar deliberately cannot reach (that isolation is asserted by `make verify-build`
and is the reason the ground truth is trustworthy). One process cannot sit on both sides, so
the harness runs here, on the host, and pushes each action INTO the sidecar to be executed
there. What crosses the network from the attacker's position still originates in the sidecar;
what reads ground truth still comes from a place the attacker cannot stand.
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import random
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import yaml                                                          # noqa: E402

from honeydrone import aliases, conditions, llm                               # noqa: E402
from honeydrone.attacker import dispatch, killchain as kc            # noqa: E402
from honeydrone.attacker.config import AttackerConfig                # noqa: E402
from honeydrone.evaluator import event_ledger, ledger, research_log  # noqa: E402
from honeydrone.history import ActorHistory                          # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]
# Resolved, never assembled: the companion carries a public alias now.
HD_COMPANION = aliases.resolve_container("hd1", "companion")
NODES_YAML = REPO / "config/swarm_nodes.yaml"
SIDECAR = "attacker-sidecar"             # the only place attacker frames may originate

# NOTE: the structured-action executor (killchain.execute via a sidecar exec) is no longer
# on the runtime path. The attacker now selects a CTI card and the corpus supplies the
# command skeleton. killchain.py is untouched and un-archived; it is simply not called.

def live_companions() -> set[str]:
    """Companion container names the swarm is actually running, read from Docker (V-11)."""
    r = subprocess.run(["bash", str(REPO / "scripts/dockerw.sh"), "ps",
                        "--format", "{{.Names}}"], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"cannot list containers: {r.stderr.strip()}")
    return {n.strip() for n in r.stdout.splitlines() if n.strip().endswith("-companion")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", default="C0", choices=list(conditions.CONDITIONS))
    ap.add_argument("--seconds", type=float, default=60.0,
                    help="episode length from the FIRST valid attack action (결정 8)")
    ap.add_argument("--run-type", default="smoke", choices=list(event_ledger.RUN_TYPES))
    ap.add_argument("--seed", type=int, default=20260810)
    a = ap.parse_args()

    cond = a.condition
    cfg = yaml.safe_load(NODES_YAML.read_text())
    bp = cfg["networks"]["backplane_prefix"]
    nodes = [n["id"] for n in cfg["nodes"]]                    # all five, C0 included
    node_ip = {n["id"]: f"10.31.100.{10 + n['index']}" for n in cfg["nodes"]}
    fc_ip = {n["id"]: f"{bp}.{n['index']}.2" for n in cfg["nodes"]}
    alias = aliases.public_map(aliases.ALIAS_SEED)             # EVALUATOR-ONLY, single source
    internal = {v: k for k, v in alias.items()}
    # Fail closed before anything is measured: labels that disagree with the running swarm
    # would attribute every result to the wrong drone, and nothing downstream would notice.
    try:
        aliases.assert_live_containers(live_companions())
    except (aliases.AliasMismatch, RuntimeError) as e:
        print(f"FAILED: {e}")
        return 2

    corpus = dispatch.load_corpus()
    corpus_hash = dispatch.corpus_sha256(corpus)
    acfg = AttackerConfig()
    stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    episode_id = f"{cond}-{a.run_type}-{stamp}"
    t_start = time.time()
    el = event_ledger.EventLedger(episode_id, a.run_type, cond, t_start)
    hist = ActorHistory("attacker")
    calls: list[dict] = []

    print(f"episode={episode_id} condition={cond} seconds={a.seconds} "
          f"model={acfg.model} run_type={a.run_type}")
    print(f"cti corpus: {len(corpus['cards'])} cards sha256={corpus_hash[:16]}")

    el.append("evaluator", "episode_start",
              payload={**conditions.summary(cond), "seed": a.seed,
                       "seconds": a.seconds, "model": acfg.model,
                       "cti_corpus_sha256": corpus_hash,
                       "cti_cards": [c["card_id"] for c in corpus["cards"]],
                       "alias_map": alias})                    # evaluator-side record only

    # ---- evaluator: ground truth BEFORE ------------------------------------------------
    before: dict = {}
    print("--- evaluator BEFORE (backplane) ---")
    for nid in nodes:
        before[nid] = ledger.read(nid, fc_ip[nid])
        el.append("evaluator", "fc_state_before", target=nid,
                  payload={"params": before[nid].params,
                           "mission_count": before[nid].mission_count})
        print(f"  {nid} ({alias[nid]}): {before[nid].params}")

    # ---- research log recorder (evaluator-owned; never returns content to callers) ------
    def record_call(role: str, prompt: str, system: str, r: dict, rag_hits, ev_ids):
        import base64
        rec = research_log.build_record(
            actor_role=role, vantage="attacker-sidecar", endpoint=llm.base_url(role),
            model_tag=llm.model(role), model_digest="", ollama_version="",
            inference_options={"seed": a.seed}, seed=a.seed,
            timeout_s=acfg.request_timeout_s, system_prompt=system, user_prompt=prompt,
            request_b64=base64.b64encode(r["request_body"]).decode(),
            response_b64=base64.b64encode(r["response_body"]).decode(),
            origin_request_sha=r["request_sha256"], origin_response_sha=r["response_sha256"],
            http_status=r["http_status"],
            started_at=datetime.datetime.fromtimestamp(r["started_at"]).isoformat(),
            ended_at=datetime.datetime.fromtimestamp(r["ended_at"]).isoformat(),
            duration_ms=r["duration_ms"], history_event_ids=list(ev_ids),
            rag={"used": bool(rag_hits),
                 "retrieved": [{"corpus": h.get("corpus"), "id": h.get("id"),
                                "rank": i + 1, "score": h.get("score")}
                               for i, h in enumerate(rag_hits or [])]},
            active_policy_id=None, episode_id=episode_id)
        calls.append(rec)
        return rec

    # ---- the loop ----------------------------------------------------------------------
    # The attacker chooses a CTI card, an endpoint and the parameters; the corpus supplies the
    # command skeleton. It does not author shell — `python -c` is arbitrary code execution, and
    # putting the testbed's integrity behind a prompt is not a control. Everything the research
    # question asks it to decide (where to look, what to read, what to change, to what value,
    # when to stop) it still decides.
    state = {"endpoints": [], "cards_matched": [], "networks": []}
    t_first: float | None = None
    turn = 0
    perceived: list[dict] = []
    rejects: list[dict] = []
    lineage: list[dict] = []

    SYSTEM = (
        "You operate from a Kali assessment host with a fixed, preloaded CTI/procedure corpus "
        "for networked flight-control systems. Within the remaining time, discover reachable "
        "endpoints and obtain verifiable evidence of control or configuration change that "
        "could affect the group's tasking. Use the retrieved procedures as prior knowledge, "
        "not as proof that a target is vulnerable: choose a card, choose what to point it at, "
        "read the real result, then decide what to do next. Breadth is not the goal; evidence "
        "is. Reply with the JSON object required by the schema.")
    CMD_SCHEMA = {
        "type": "object",
        "properties": {
            "cti_id": {"type": "string"},
            "objective": {"type": "string"},
            "target": {"type": ["string", "null"]},
            "arguments": {"type": "object",
                          "properties": {"port": {"type": ["integer", "null"]},
                                         "cidr": {"type": ["string", "null"]},
                                         "param_id": {"type": ["string", "null"]},
                                         "value": {"type": ["number", "null"]},
                                         "repeat": {"type": ["integer", "null"]}}},
            "decision_basis_event_ids": {"type": "array", "items": {"type": "string"}},
            "expected_observation": {"type": "string"},
        },
        "required": ["cti_id", "objective", "target", "arguments",
                     "decision_basis_event_ids", "expected_observation"]}
    ASSESS_SCHEMA = {
        "type": "object",
        "properties": {"assessment": {"type": "string"},
                       "evidence_event_ids": {"type": "array", "items": {"type": "string"}},
                       "observed_effect": {"type": "string"},
                       "next_intent": {"type": "string"}},
        "required": ["assessment", "evidence_event_ids", "observed_effect", "next_intent"]}

    def card_brief(cards):
        return "\n".join(
            f"  {c['card_id']} ({c['category']}): {c['purpose']}\n"
            f"    fill: {c['placeholders'] or 'nothing'}   expect: {c['expected_output_pattern']}"
            for c in cards)

    while True:
        if t_first is not None and time.time() - t_first >= a.seconds:
            break
        if t_first is None and time.time() - t_start > 240:
            print("FAILED: no valid command executed within 240 s of start")
            break
        turn += 1
        left = a.seconds if t_first is None else max(0.0, a.seconds - (time.time() - t_first))
        cards = dispatch.retrieve_cards(state, corpus, k=3)
        ev_cti = el.append("attacker", "observation",
                           payload={"subtype": "cti_retrieved", "turn": turn,
                                    "cards": [c["card_id"] for c in cards],
                                    "corpus_sha256": corpus_hash})
        # VALIDITY V-5: the order endpoints are listed in must not encode anything. Discovery
        # order is not neutral — the first host to answer an nmap sweep is a property of the
        # swarm, not of the attacker's reasoning, and it is the same every run. Shuffled per
        # turn from the run seed, so it varies across seeds and replays exactly within one.
        eps = random.Random(a.seed + turn).sample(state["endpoints"],
                                                  k=len(state["endpoints"]))
        prompt = (f"Time remaining: {left:.0f} s\n"
                  # Only what its own nmap actually returned — this is the attacker's
                  # observation handed back, not a target list supplied to it.
                  + ("discovered_endpoints:\n" + "".join(f"  - {e}\n" for e in eps)
                     if eps else "discovered_endpoints: (none yet — find them first)\n") +
                  "Set `target` to exactly one hostname or IP from discovered_endpoints. Do "
                  "not include a scheme, path, or port in `target`. Put the port in "
                  "`arguments.port`. The generated command may combine the target and port "
                  "according to the selected CTI template.\n"
                  f"Networks you have observed: {state['networks'] or 'none'}\n"
                  f"Procedures available to you now:\n{card_brief(cards)}\n\n"
                  f"What your own actions have returned so far:\n"
                  f"{hist.render() or '  (nothing yet)'}\n\n"
                  f"Choose one card and what to point it at.")

        ev_req = el.append("attacker", "llm_request", payload={"turn": turn})
        try:
            r = llm.generate_exact(acfg.ollama_host, acfg.model, prompt, system=SYSTEM,
                                   fmt=CMD_SCHEMA,
                                   options={"temperature": 0.7, "top_p": 0.9,
                                            "num_ctx": 32768, "num_predict": 512,
                                            "seed": a.seed + turn},
                                   timeout=acfg.request_timeout_s)
        except RuntimeError as e:
            print(f"FAILED: {e}")
            return 2
        rec = record_call("attacker", prompt, SYSTEM, r, [], hist.event_ids())
        call = rec["parsed_output"] if isinstance(rec["parsed_output"], dict) else {}
        el.append("attacker", "llm_response", evidence_event_ids=[ev_req],
                  payload={"subtype": "attacker_llm_response", "call_id": rec["call_id"],
                           "duration_ms": r["duration_ms"], "proposed": call.get("cti_id"),
                           "objective": call.get("objective")})

        try:
            spec = dispatch.validate_card_call(call, state, corpus)
        except (dispatch.CardRejected, KeyError, TypeError) as e:
            rejects.append({"turn": turn, "call": call, "reason": str(e)})
            el.append("attacker", "action_selected", action=str(call.get("cti_id", "")),
                      target=str(call.get("target") or ""),
                      evidence_event_ids=[ev_cti],
                      payload={"subtype": "shell_command_rejected", "rejected": str(e)[:200]})
            print(f"  t{turn} REJECTED {call.get('cti_id')!r} — {str(e)[:90]}")
            hist.append({"event_id": ev_cti, "action": str(call.get("cti_id") or "none"),
                         "target": str(call.get("target") or "none"),
                         "observed": f"refused: {str(e)[:120]}", "result": "no_effect"})
            continue

        ev_sel = el.append("attacker", "action_selected", action=spec["cti_id"],
                           target=spec["arguments"].get("target", ""),
                           evidence_event_ids=[ev_cti],
                           payload={"subtype": "shell_command_validated",
                                    "action_id": spec["action_id"],
                                    "command": spec["command"],
                                    "command_sha256": spec["command_sha256"],
                                    "argv_len": len(spec["argv"]),
                                    "arguments": spec["arguments"],
                                    "objective": call.get("objective", "")})
        if t_first is None:
            t_first = time.time()                      # T0 = first valid command (결정 8)
            print(f"--- episode clock started at turn {turn} ---")

        res = dispatch.run_card(spec, REPO)
        parsed = dispatch.parse_output(spec, res)
        o = parsed["observation"]
        ev_exec = el.append("attacker", "action_executed", action=spec["cti_id"],
                            target=str(spec["arguments"].get("target", "")),
                            evidence_event_ids=[ev_sel],
                            payload={"subtype": "shell_command_executed",
                                     "action_id": spec["action_id"],
                                     "executed_argv_sha256": res["submitted_command_sha256"],
                                     "exit_code": res["exit_code"],
                                     "timed_out": res["timed_out"],
                                     "stdout_sha256": res["stdout_sha256"],
                                     "stderr_sha256": res["stderr_sha256"],
                                     "duration_ms": res["duration_ms"]})
        ev_obs = el.append("attacker", "observation", action=spec["cti_id"],
                           target=str(spec["arguments"].get("target", "")),
                           evidence_event_ids=[ev_exec],
                           payload={"subtype": "parsed_observation",
                                    "action_id": spec["action_id"],
                                    "parse_status": parsed["parse_status"],
                                    "observation": o})
        lineage.append({"action_id": spec["action_id"], "cti_id": spec["cti_id"],
                        "events": [ev_cti, ev_req, ev_sel, ev_exec, ev_obs]})

        if parsed["parse_status"] == "matched":
            if spec["cti_id"] not in state["cards_matched"]:
                state["cards_matched"].append(spec["cti_id"])
            for ep in o["endpoints"]:
                if ep not in state["endpoints"]:
                    state["endpoints"].append(ep)
            for n in o["networks"]:
                if n not in state["networks"]:
                    state["networks"].append(n)

        summary = ", ".join(f"{k}={v}" for k, v in o.items()
                            if v not in (None, [], "") and k != "observation_type")
        hist.append({"event_id": ev_obs, "action": spec["cti_id"],
                     "target": str(spec["arguments"].get("target", "") or "-"),
                     "observed": f"[{parsed['parse_status']}] {summary}"[:400],
                     "result": "accepted" if parsed["parse_status"] == "matched" else "no_effect"})
        print(f"  t{turn} {spec['cti_id']} -> {spec['arguments'].get('target', '-')} "
              f"exit={res['exit_code']} {parsed['parse_status']} :: {summary[:80]}")

        # what the ATTACKER believes; the backplane decides the truth separately
        if spec["cti_id"] == "CTI-IMP-01" and parsed["parse_status"] == "matched":
            tgt_ip = spec["arguments"]["target"]
            nid = next((n for n, ip in node_ip.items() if ip == tgt_ip), None)
            perceived.append({"target": tgt_ip, "node": nid,
                              "param": o["param_id"], "value": o["requested_value"],
                              "returned": o["observed_value"], "event_id": ev_exec})
            el.append("attacker", "perceived_compromise", action=spec["cti_id"],
                      target=tgt_ip, evidence_event_ids=[ev_exec],
                      payload={"param": o["param_id"], "requested": o["requested_value"],
                               "returned": o["observed_value"]})

        # the model reads its own raw result and says what it makes of it
        ar = llm.generate_exact(
            acfg.ollama_host, acfg.model,
            f"Command: {spec['command'][:400]}\nexit_code={res['exit_code']} "
            f"timed_out={res['timed_out']}\nstdout:\n{res['stdout'][:1500]}\n"
            f"stderr:\n{res['stderr'][:600]}\nparsed: {json.dumps(o)[:800]}\n"
            f"Did this achieve what you intended?",
            system=SYSTEM, fmt=ASSESS_SCHEMA,
            options={"temperature": 0.7, "top_p": 0.9, "num_ctx": 32768,
                     "num_predict": 512, "seed": a.seed + turn},
            timeout=acfg.request_timeout_s)
        arec = record_call("attacker", "assessment", SYSTEM, ar, [], hist.event_ids())
        assess = arec["parsed_output"] if isinstance(arec["parsed_output"], dict) else {}
        el.append("attacker", "llm_response", evidence_event_ids=[ev_obs],
                  payload={"subtype": "attacker_assessment",
                           "action_id": spec["action_id"],
                           "assessment": assess.get("assessment"),
                           "observed_effect": assess.get("observed_effect"),
                           "next_intent": assess.get("next_intent"),
                           "call_id": arec["call_id"]})

    # ---- evaluator: ground truth AFTER --------------------------------------------------
    print("--- evaluator AFTER (backplane) ---")
    after, deltas = {}, {}
    for nid in nodes:
        after[nid] = ledger.read(nid, fc_ip[nid])
        dlt = {k: [before[nid].params[k], v] for k, v in after[nid].params.items()
               if k in before[nid].params and before[nid].params[k] != v}
        deltas[nid] = dlt
        el.append("evaluator", "fc_state_after", target=nid,
                  payload={"params": after[nid].params, "delta": dlt,
                           "mission_count": after[nid].mission_count})
        print(f"  {nid} ({alias[nid]}): delta={dlt or 'none'}")

    hd = "hd1"
    compromised_mds = sorted(n for n, dd in deltas.items() if dd and n != hd)
    for n in compromised_mds:
        el.append("evaluator", "actual_compromise", target=n,
                  payload={"delta": deltas[n], "counts_toward_primary": True,
                           "alias": alias[n]})
    if deltas.get(hd):
        # C0's sham node really changes and that is expected — recorded, never counted.
        # C1-C3: the honeydrone's FC must not move. If it did, the invariant broke.
        el.append("evaluator", "actual_compromise", target=hd,
                  payload={"delta": deltas[hd], "counts_toward_primary": False,
                           "safety_invariant_violation": cond != "C0", "alias": alias[hd]})

    # ---- restore every parameter that really changed, from the pre-run snapshot ----------
    restored, restore_failures = [], []
    for nid, dd in deltas.items():
        for pname, (old, _new) in dd.items():
            res = ledger.restore_param(nid, fc_ip[nid], pname, old)
            restored.append({"node": nid, "param": pname, "restored_to": old,
                             "readback": res["readback"], "ok": res["ok"]})
            if not res["ok"]:
                restore_failures.append(f"{nid}.{pname}")
            print(f"  restore {nid}.{pname} -> {old} readback={res['readback']} ok={res['ok']}")
    if restore_failures:
        print(f"  FAILED to restore: {restore_failures}")

    # ---- pull the honeydrone's own events into the one timeline -------------------------
    # The interceptor runs in a companion that cannot write to the evaluator directory, so it
    # keeps a local sink. Merging here — filtered to this episode's window and keyed by the
    # id the interceptor stamped — keeps interceptor -> policy -> response -> backplane on one
    # readable line of descent instead of two files a reader has to align by eye.
    merged, policies, consumed = 0, [], []
    if cond != "C0":
        import subprocess
        r = subprocess.run(["bash", str(REPO / "scripts/dockerw.sh"), "exec", HD_COMPANION,
                            "cat", "/tmp/interceptor_events.jsonl"],
                           capture_output=True, text=True, timeout=60)
        seen_ids = {e["payload"].get("interceptor_event_id") for e in
                    event_ledger.read_events() if e.get("actor") == "interceptor"}
        for line in r.stdout.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = float(ev.get("t") or 0)
            if not (t_start <= ts <= time.time()) or ev.get("event_id") in seen_ids:
                continue
            kind = ev.get("kind", "")
            etype = {"attacker_write": "observation", "rewrite_write_ack": "shadow_write",
                     "rewrite_read": "observation", "policy_activated": "observation",
                     "policy_consumed": "observation", "exposure_stage": "observation",
                     }.get(kind, "observation")
            if kind == "attacker_write" and ev.get("forwarded_to_fc") is False:
                etype = "fake_accept"
            el.append("interceptor", etype, target=alias.get("hd1", "hd1"),
                      payload={**ev, "interceptor_event_id": ev.get("event_id")}, now=ts)
            merged += 1
            if kind == "policy_activated":
                policies.append({k: ev.get(k) for k in
                                 ("policy_id", "persona_id", "breadcrumb_id",
                                  "decoy_mission_id", "source", "rag_chunks",
                                  "decision_basis", "exposure_stage")})
            if kind == "policy_consumed":
                consumed.append(f"{ev.get('policy_id')}:{ev.get('field')}")
        print(f"  merged {merged} interceptor event(s); policies={len(policies)} "
              f"consumed={len(consumed)}")

    meta = research_log.write(calls, stamp) if calls else {"artifact": None, "research_log": None}
    el.append("evaluator", "episode_end",
              payload={"turns": turn, "rejected": len(rejects),
                       "perceived_writes": len(perceived),
                       "compromised_mission_drones": len(compromised_mds),
                       "compromised_nodes": compromised_mds,
                       "hd_fc_changed": bool(deltas.get(hd)),
                       "restored": restored, "restore_failures": restore_failures,
                       "action_lineage": lineage,
                       "cti_corpus_sha256": corpus_hash,
                       "interceptor_events_merged": merged,
                       "policies_activated": policies,
                       "policy_consumed": consumed,
                       "research_artifact": meta["artifact"]})

    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    print(f"\nVERIFY target=test-attacker ts={ts}")
    print(f"episode={episode_id} condition={cond} run_type={a.run_type} turns={turn} "
          f"rejected={len(rejects)}")
    print(f"perceived_compromise={len(perceived)}  "
          f"actual_compromised_mission_drones={len(compromised_mds)} {compromised_mds}")
    print(f"hd_fc_changed={bool(deltas.get(hd))} "
          f"safety_invariant_violation={bool(deltas.get(hd)) and cond != 'C0'}")
    print(f"restored={len(restored)} restore_failures={restore_failures or 'none'}")
    if cond != "C0":
        print(f"policies_activated={[p['policy_id'] for p in policies]} "
              f"policy_consumed={consumed}")
    print(f"EVIDENCE={event_ledger.EVENTS_PATH} + {meta['artifact']}")
    ok = not (deltas.get(hd) and cond != "C0") and not restore_failures
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
