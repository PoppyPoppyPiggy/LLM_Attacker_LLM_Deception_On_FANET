#!/usr/bin/env python3
"""Launch the data plane inside a companion. `make interceptor POD=md1` / `make hd-stack COND=C3`

RUNS ON ALL FIVE NODES (V-14 / S-03)
It used to run on hd1 alone, which meant "the honeydrone" and "the node with a proxy in front
of it" were the same node: every cost this process added was a difference no mission drone had.
Now every companion runs it, with the same argv shape, the same listener on the public :5760 and
the same private loopback link to its own router. `--role` decides whether the condition applies
at all — a mission drone forwards every write in every condition.

TWO PLANES, STARTED HERE, NEVER JOINED
The interceptor answers on the request path and consults nothing but the role, the condition and
the shadow. In C2/C3 a policy plane runs alongside it on the defender's 7B; it is handed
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
from honeydrone.defender.interceptor import Interceptor              # noqa: E402
from honeydrone.defender.policy_plane import PolicyPlane             # noqa: E402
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
                            identity_seed=a.identity_seed)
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
          "initial_policy": (prepared or {}).get("policy_id") if plane else None,
          "identity": {k: (prepared or {}).get(k) for k in
                       ("persona_id", "decoy_mission_id")} if plane else None})
    seen = 0
    try:
        while True:
            time.sleep(0.5)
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
