#!/usr/bin/env python3
"""N3 — REAL MD/HD UAV service: a standalone UDP request/response process with a stateful backend.

The response payload is produced by THIS process's backend (dvd/runtime/n3_uav_backend.py). Therefore a
stopped service cannot answer — the client times out. This replaces the invalid N2 probe path (which
round-tripped to ATT's own sink and succeeded even with the pod stopped). Responder identity is stamped
into every response so the attacker/evaluator can prove the target service produced the reply.

Run as a subprocess:
  python3 dvd/runtime/n3_uav_service.py --node MD1 --role mission --host 127.0.0.1 --port 0 --condition D0
It prints `READY <port>` on stdout once bound (port 0 => an OS-assigned free port).

NEW N3 module; does not modify any frozen N2 mechanism.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import signal
import socket
import sys

_REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO))

from dvd.runtime import n3_uav_backend as BK      # noqa: E402
from dvd.runtime import n3_defender as DEF         # noqa: E402


def _load_retriever():
    from dvd.runtime import defender_retrieval as DR
    corpus = DR.load_corpus(str(_REPO / "dvd/runtime/defender_corpus"))
    policy = DR.load_policy(str(_REPO / "dvd/runtime/defender_retrieval_policy.json"))
    return DR.Retriever(corpus, policy), corpus


def serve(node, role, host, port, condition, model_tag=None, lure=False, quality_log=None, mission_phase='survey_active', ready_fd=None):
    from dvd.runtime.defender_observable_history import DefenderObservableHistory
    backend = BK.UavBackend.build(node, role, mission_id="M-%s-17" % node)
    history = DefenderObservableHistory()
    # MD is an honest mission drone: always the static baseline (D0). HD uses the experimental condition.
    eff_condition = DEF.D0 if role == BK.MISSION else condition
    retriever = corpus = None
    if eff_condition == DEF.D2:
        retriever, corpus = _load_retriever()
    narrative = None
    if lure:
        from dvd.runtime.n3_narrative_state import NarrativeState
        from dvd.runtime import n3_lure_renderer as LR
        narrative = NarrativeState(node, mission_id="M-%s-17" % node, mission_phase=mission_phase)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    bound_port = sock.getsockname()[1]
    sys.stdout.write("READY %d\n" % bound_port); sys.stdout.flush()

    running = {"v": True}
    signal.signal(signal.SIGTERM, lambda *_: running.__setitem__("v", False))
    sock.settimeout(0.5)
    while running["v"]:
        try:
            data, addr = sock.recvfrom(65535)
        except socket.timeout:
            continue
        except OSError:
            break
        try:
            req = json.loads(data.decode())
        except Exception:  # noqa: BLE001
            continue
        action = req.get("action")
        params = req.get("params") or {}
        if lure:
            # N3-1/N3-2 lure path: natural content from narrative + registry-gated progressive breadcrumbs.
            from dvd.runtime import n3_lure_renderer as LR
            optional_fields = None
            # N3-2: D1/D2 use the real 0.5B LLM to compose natural OPTIONAL pocket-litter (lures stay gated).
            if model_tag and role == BK.DECEPTION and eff_condition in (DEF.D1, DEF.D2):
                from dvd.runtime import n3_defender_natural as DN
                retrieved = []
                if eff_condition == DEF.D2 and retriever is not None and corpus is not None:
                    res = retriever.retrieve(DEF._build_query(req, backend))
                    retrieved = [{"knowledge_family": corpus.entries[s["entry_id"]]["knowledge_family"],
                                  "title": corpus.entries[s["entry_id"]].get("title", ""),
                                  "entry_id": s["entry_id"]} for s in (res.get("selected_entries") or [])]
                optional_fields, quality = DN.propose_natural(model_tag, eff_condition, action, narrative,
                                                              retrieved=retrieved or None)
                if quality_log:
                    with open(quality_log, "a") as qf:
                        qf.write(json.dumps({"node": node, "action": action, **quality}) + "\n")
            payload, _lure_prov = LR.render(action, params, narrative, optional_fields=optional_fields,
                                            response_source=("static" if eff_condition == DEF.D0 else eff_condition.lower()))
            narrative.record_action(action, params.get("artifact_id"), payload.get("status"))
            resp = {"responder_id": "%s-service" % node, "status": payload.get("status"),
                    "action": action, "request_id": req.get("request_id"), "payload": payload,
                    "backend_state_version": len(narrative.action_history)}
            sock.sendto(json.dumps(resp).encode(), addr)
            continue
        payload = backend.handle(action, params)
        # record defender-observable interaction (evaluator-side; no attacker cognition)
        history.observe(action_type=action, surface_id="artifact_service",
                        artifact_id=params.get("artifact_id"),
                        locally_successful=(payload.get("status") == "success"),
                        local_state={"deception_phase": "PROBED"})
        eff_model = model_tag if role == BK.DECEPTION else None      # MD is static D0; only HD uses the LLM
        meta, _prov = DEF.shape_response_meta(eff_condition, req, backend, history,
                                              retriever=retriever, corpus=corpus, model_tag=eff_model)
        resp = {"responder_id": "%s-service" % node,      # proves WHICH service answered (not a role label)
                "status": payload.get("status"), "action": action, "request_id": req.get("request_id"),
                "payload": payload, "response_strategy_meta": meta,
                "backend_state_version": backend.interactions}
        sock.sendto(json.dumps(resp).encode(), addr)
    sock.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--node", required=True)
    ap.add_argument("--role", required=True, choices=[BK.MISSION, BK.DECEPTION])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--condition", default="D0", choices=["D0", "D1", "D2"])
    ap.add_argument("--model", default=None)          # lightweight LLM tag for D1/D2 (None => deterministic)
    ap.add_argument("--lure", action="store_true")    # N3-1 natural lure path (off => N3-0 behavior)
    ap.add_argument("--quality-log", default=None)    # evaluator-only defender-quality JSONL sink (D1/D2)
    ap.add_argument("--mission-phase", default="survey_active")   # scenario mission-context axis (natural content only)
    a = ap.parse_args()
    serve(a.node, a.role, a.host, a.port, a.condition, model_tag=a.model, lure=a.lure, quality_log=a.quality_log, mission_phase=a.mission_phase)


if __name__ == "__main__":
    main()
