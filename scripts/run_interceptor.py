#!/usr/bin/env python3
"""Launch the data plane inside a companion. launched inside the companion by scripts/d1_live.py and scripts/swarm_boot.sh

RUNS ON ALL FIVE NODES (V-14 / S-03)
It used to run on hd1 alone, which meant "the honeydrone" and "the node with a proxy in front
of it" were the same node: every cost this process added was a difference no mission drone had.
Now every companion runs it, with the same argv shape, the same listener on the public :5760 and
the same private loopback link to its own router. `--role` decides whether the condition applies
at all — a mission drone forwards every write in every condition.

TWO PLANES, STARTED HERE, NEVER JOINED
The interceptor answers on the request path and consults nothing but the role, the condition and
the shadow. In C1/C2/C3 a policy plane runs alongside it (C2/C3 on the defender's 7B); it is handed
observations and never asked a question the data plane waits for. If the model is slow, or
wrong, or unreachable, the MAVLink path is unaffected — which is what makes the honeydrone's
response latency the vehicle's own (DESIGN §0 결정 5, G5-2).

C0 starts neither plane's deception: writes pass through to the real FC.

THE BASELINE READ HAPPENS HERE, BEFORE READY IS ANNOUNCED
A protected write answers with the FC's own echo of the value the FC already holds, so that
value has to be known before the first attacker frame arrives. Reading it on the request path
would put a 94-99 ms parameter read in front of a 5.7 ms write and create the tell in the
opposite direction (V-13(B) measured both).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

sys.path.insert(0, "/repo/src")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from honeydrone import conditions                                    # noqa: E402
from honeydrone.defender import catalog                              # noqa: E402
from honeydrone.defender import roles                                # noqa: E402
from honeydrone.defender import policy as dpolicy                    # noqa: E402
from honeydrone.defender.interceptor import Interceptor              # noqa: E402
from honeydrone.defender.policy import PolicyPlane                   # noqa: E402
from honeydrone.defender.shadow import ShadowState                   # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", required=True, choices=list(conditions.CONDITIONS))
    ap.add_argument("--node", default="hd1")
    ap.add_argument("--role", default="honeydrone", choices=list(roles.ROLES),
                    help="mission drones forward every write in every condition")
    ap.add_argument("--seed", type=int, default=20260807)
    ap.add_argument("--identity-seed", type=int, default=20260810,
                    help="matched across C1/C2/C3 so the decoy is the same")
    ap.add_argument("--listen", type=int, default=5760)
    ap.add_argument("--upstream", type=int, default=5761)
    ap.add_argument("--corpus", default="/repo/config/defender/engage")
    ap.add_argument("--snapshot", default="/tmp/policy_snapshot.json",
                    help="companion-local; the data plane reads it, never the plane")
    ap.add_argument("--events-out", default="/tmp/interceptor_events.jsonl",
                    help="companion-local sink; /repo is read-only in this container")
    ap.add_argument("--episode-seconds", type=float, default=None,
                    help="how long the defender is told remains, so its `seconds_remaining` "
                         "is the episode's clock and not a guess")
    a = ap.parse_args()

    # A stale snapshot from a previous condition must not colour this one.
    catalog.clear_snapshot(pathlib.Path(a.snapshot))

    shadow = ShadowState(node=a.node)
    plane, prepared = None, None
    if a.role == "honeydrone" and a.condition != "C0":
        # C1 runs the plane too — it selects from the same catalogue by rule instead of by
        # model, which is what makes C1 the control for "does the model's choice matter".
        plane = PolicyPlane(a.condition, a.node, corpus_dir=a.corpus, seed=a.seed,
                            snapshot_path=pathlib.Path(a.snapshot),
                            identity_seed=a.identity_seed,
                            deadline=(time.monotonic() + a.episode_seconds
                                      if a.episode_seconds else None))
        # Synchronous, before anything is announced as ready: the first attacker request must
        # already meet the fixed identity, not the base surface.
        prepared = plane.prepare()
        plane.start()
    itc = Interceptor(a.listen, a.upstream, shadow, a.condition, role=a.role,
                      policy_plane=plane, snapshot_path=pathlib.Path(a.snapshot))
    itc.start()
    # Synchronous, before ready is announced: see the module docstring. A node that could not
    # learn its own baseline says so here rather than failing every write later.
    primed = itc.prime()

    sink = open(a.events_out, "a", encoding="utf-8", buffering=1)

    def emit(obj):
        line = json.dumps(obj, ensure_ascii=False)
        sink.write(line + "\n")
        print(line, flush=True)

    emit({"kind": "interceptor_up", "listen": a.listen, "upstream": a.upstream,
          "node": a.node, "role": a.role, "fc_baseline": primed,
          **conditions.summary(a.condition), "policy_plane": bool(plane),
          "policy_contract": dpolicy.CONTRACT if plane else None,
          "episode_seconds": a.episode_seconds,
          "initial_policy": (prepared or {}).get("policy_id") if plane else None,
          "identity": {k: (prepared or {}).get(k) for k in
                       ("persona_id", "decoy_mission_id")} if plane else None})
    seen, decided = 0, 0
    try:
        while True:
            time.sleep(0.5)
            # D1 live lineage. Every defender turn is emitted WHOLE — accepted or refused —
            # into the same append-only stream as the protocol events, so the evaluator can
            # line a decision up against the frames that produced it and the frames that
            # followed it without a second clock. Refusals are emitted too: "the model chose
            # nothing" and "the model chose something that was refused" are different facts.
            if plane is not None:
                while decided < len(plane.decisions):
                    rec = plane.decisions[decided]
                    res = rec.get("result") or {}
                    emit({"kind": "policy_decision", "t": time.time(), "seq": decided + 1,
                          "contract": rec.get("contract"),
                          "condition": rec.get("condition"), "source": rec.get("source"),
                          "interaction_state": rec.get("interaction_state"),
                          "trace_len": rec.get("trace_len"),
                          "query": rec.get("query"),
                          "query_sha256": rec.get("query_sha256"),
                          "retrieval_error": rec.get("retrieval_error"),
                          "retrieved": [h.get("rag_evidence_id")
                                        for h in rec.get("retrieved", [])],
                          # ADDITIVE, NOT A REPLACEMENT. `retrieved` keeps its list-of-ids
                          # shape for every existing consumer; the ranking that PRODUCED that
                          # order was computed in contract.retrieve() and then thrown away
                          # here, so a C3 citation could be read back but the retrieval behind
                          # it could not. Nothing below is recomputed — these are the fields
                          # the retrieval already carries.
                          "retrieved_detail": [
                              {"record_id": h.get("rag_evidence_id"),
                               "score": h.get("score"),
                               "engage_goal": h.get("engage_goal"),
                               "engage_approach": h.get("engage_approach"),
                               "content_sha256": h.get("content_sha256")}
                              for h in rec.get("retrieved", [])],
                          "model_input_sha256": rec.get("model_input_sha256"),
                          "system_prompt_sha256": rec.get("system_prompt_sha256"),
                          "raw_model_output": rec.get("raw_model_output"),
                          "raw_model_output_sha256": rec.get("raw_model_output_sha256"),
                          "model_latency_ms": rec.get("model_latency_ms"),
                          "model_usage": rec.get("model_usage"),
                          "model_error": rec.get("model_error"),
                          "parsed_decision": rec.get("parsed_decision"),
                          "decision": res.get("decision"), "asset_id": res.get("asset_id"),
                          "asset_type": res.get("asset_type"),
                          "accepted": res.get("accepted"), "reasons": res.get("reasons"),
                          "cited_event_ids": res.get("cited_event_ids"),
                          "cited_rag_evidence_ids": res.get("cited_rag_evidence_ids"),
                          "citation_buckets": res.get("citation_buckets"),
                          "decision_basis": res.get("decision_basis"),
                          "previous_policy_id": rec.get("previous_policy_id"),
                          "snapshot": rec.get("snapshot")})
                    decided += 1
            while seen < len(itc.events):
                ev = itc.events[seen]
                if plane:
                    plane.observe({"event_type": "observation", "payload": ev})
                emit(ev)
                seen += 1
            if plane and plane.snapshot is not None:
                pol = plane.current()
                if pol and pol.get("policy_id") != getattr(main, "_last", None):
                    main._last = pol["policy_id"]           # type: ignore[attr-defined]
                    import uuid as _u
                    emit({"event_id": f"itc-{_u.uuid4().hex[:12]}", "t": time.time(),
                          "kind": "policy_activated", **pol})
    except KeyboardInterrupt:
        itc.stop()
        if plane:
            plane.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
