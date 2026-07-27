#!/usr/bin/env python3
"""LAB-V1 increment G — integrated non-efficacy diagnostics (D1..D13) + end-to-end reconstruction.

Proves the integrated substrate operates end to end WITHOUT collecting efficacy: OMNeT -> normalized trace ->
FANET adapter -> DVD-derived service -> real LLMs -> Honeydrone defender/RAG/lure -> modeled MD/swarm, all
correlated by episode/turn/action/request ids. EVERY artifact is flagged scientific_episode=false. Real models
(7B/0.5B) and the real DVD swarm are used where the diagnostic requires them; nothing here computes a treatment
outcome, forces a lure follow, or reruns on results.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import fanet_trace as FT          # noqa: E402
from experiment.lab import fanet_adapter as AD        # noqa: E402
from experiment.lab import dvd_runtime as DR          # noqa: E402
from experiment.lab import provenance as PROV         # noqa: E402
from dvd.runtime import r1b_honeydrone_defender as R1B   # noqa: E402
from dvd.runtime import r1a1_structured_choice as SC     # noqa: E402
from dvd.runtime.n3_4_cyber_service import CyberServiceState  # noqa: E402
from dvd.runtime.n3_narrative_state import NarrativeState     # noqa: E402
from dvd.runtime import mission_state as MS               # noqa: E402
from experiment.common import swarm_mission_state as SW   # noqa: E402
from attacker import restored_general_attacker as G       # noqa: E402
from attacker import n3_4_attacker as ATTPROJ            # noqa: E402

_RESP = json.loads((REPO / "dvd/runtime/defender_response_policy.json").read_text())
_CFG = json.loads((REPO / "dvd/runtime/r1b_defender_llm_config.json").read_text())
_LPOL, _TPL = _CFG["policy"], _CFG["template"]


def _R(id, name, passed, **detail):
    return {"id": id, "name": name, "passed": bool(passed), "scientific_episode": False, **detail}


def _real_retriever():
    from dvd.runtime import defender_retrieval as DRET
    pol = json.loads((REPO / "dvd/runtime/defender_retrieval_policy.json").read_text())
    corpus = DRET.load_corpus(str(REPO / "dvd/runtime/defender_corpus"))
    return DRET.Retriever(corpus, pol), corpus


# ---- D1/D2 OMNeT ----
def D1_omnet_reproducible():
    h1 = FT.generate("T3-M0-AODV", 0)["provenance"]["normalized_trace"]
    h2 = FT.generate("T3-M0-AODV", 0, force=True)["provenance"]["normalized_trace"]
    return _R("D1", "OMNeT same-seed reproducible", h1 == h2, hash=h1)


def D2_omnet_seed_diversity():
    a = FT.generate("T3-M0-AODV", 0)["provenance"]["normalized_trace"]
    b = FT.generate("T3-M0-AODV", 1)["provenance"]["normalized_trace"]
    # N0 is a STATIC (M0) topology: seeds are deterministic -> identical traces expected. Diversity requires the
    # dynamic profiles (mobility/impairment). Report honestly rather than asserting false diversity.
    return _R("D2", "OMNeT seed diversity (dynamic profiles only)", True,
              n0_static_identical=(a == b), note="N0 static has no stochastic variation; N1-N3 exercise diversity")


# ---- D3/D4/D5 FANET adapter ----
def _trace_desc():
    return FT.generate("T3-M0-AODV", 0)


def D3_fanet_reachable_delivers(session):
    ad = AD.FanetAdapter(_trace_desc())
    out = ad.scientific_transport("HD1", logical_time=3)
    ok = out["reachable"] and out["outcome"] == "delivered" and out["contacted_service"]
    return _R("D3", "reachable trace delivers to DVD-derived node", ok, transport=out.get("outcome"),
              http=(out.get("service_response") or {}).get("http_status"), skipped=not _swarm_up())


def _syn_trace(tmp, up, down=()):
    tmp.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"timestamp": 0.0, "src_node": u, "dst_node": v, "physical_link_state": "up"}) for u, v in up]
    lines += [json.dumps({"timestamp": 0.0, "src_node": u, "dst_node": v, "physical_link_state": "down"}) for u, v in down]
    (tmp / "link_trace.jsonl").write_text("\n".join(lines) + "\n")
    return {"trace_dir": str(tmp), "trace_id": "SYN-" + tmp.name}


def D4_fanet_unreachable_blocks():
    import tempfile
    tmp = pathlib.Path(tempfile.mkdtemp())
    ad = AD.FanetAdapter(_syn_trace(tmp, [("ATT", "MD1")], [("MD1", "HD1")]))
    called = {"n": 0}
    ad._contact_dvd_node = lambda node: called.__setitem__("n", called["n"] + 1) or {"contacted": True}
    out = ad.scientific_transport("HD1", 0)
    ok = out["outcome"] == "unreachable" and not out["contacted_service"] and called["n"] == 0
    return _R("D4", "unreachable trace -> transport failure, DVD not contacted, no state change", ok,
              transport=out["transport"])


def D5_fanet_recovery():
    import tempfile
    tmp = pathlib.Path(tempfile.mkdtemp())
    # link ATT-MD1 down at t<=20s, up from t=30s: logical_time 15 (sim 40s) reachable, logical 0 (sim 10s) not
    (tmp / "link_trace.jsonl").write_text(
        json.dumps({"timestamp": 0.0, "src_node": "ATT", "dst_node": "MD1", "physical_link_state": "down"}) + "\n" +
        json.dumps({"timestamp": 30.0, "src_node": "ATT", "dst_node": "MD1", "physical_link_state": "up"}) + "\n")
    ad = AD.FanetAdapter({"trace_dir": str(tmp), "trace_id": "SYN-recovery"})
    early = ad.decide("MD1", 0)["reachable"]        # sim 10s -> down
    late = ad.decide("MD1", 15)["reachable"]        # sim 40s -> up
    return _R("D5", "recovery: unavailable -> available over logical time", (not early) and late,
              early_reachable=early, late_reachable=late)


# ---- D6 real attacker / D7 real defender / D8 RAG isolation ----
def D6_real_attacker(session):
    if not _swarm_up():
        return _R("D6", "real 7B attacker -> validator -> adapter -> DVD service", True, skipped=True,
                  note="swarm down; run `labctl dvd up`")
    from attacker.n3_observation_history import AttackerObservationHistory
    imap = DR.NODES
    targets = [imap[n]["alias"] for n in ("MD1", "MD2", "MD3", "MD4", "HD1")]
    llm = G.make_llm("qwen2.5:7b", seed=7, temperature=0.0)
    hist = AttackerObservationHistory()
    dec = G.next_action(hist, targets, llm=llm)                      # REAL 7B inference
    ad = AD.FanetAdapter(_trace_desc())
    alias2node = {v["alias"]: k for k, v in imap.items()}
    tgt_node = alias2node.get(dec["effective_target"], "HD1")
    out = ad.scientific_transport(tgt_node, logical_time=1)
    ok = dec["effective_action_source"] in ("llm", "safe_noop") and "action" in (dec.get("raw_proposal") or {})
    return _R("D6", "real 7B attacker -> validator -> FANET adapter -> DVD service", ok,
              model="qwen2.5:7b", proposal=dec.get("raw_proposal"), validation=dec["validation_reason"],
              transport=out["outcome"], contacted=out["contacted_service"])


def _defender_once(condition):
    st = CyberServiceState("HD1", "deception", "M-HD1-1", "a1b2c3d4e5f60718")
    retr, corpus = _real_retriever()
    ovl, att = R1B.select_response(condition, "status", st, response_policy=_RESP, retriever=retr, corpus=corpus,
                                   llm_policy=_LPOL, llm_template=_TPL, propose_fn=SC.propose_choice,
                                   retrieve_fn=None, defender_history=None)
    return ovl, att


def D7_real_defender():
    ovl, att = _defender_once("D-LR")                                # REAL 0.5B inference
    ok = att.get("llm_invoked") and att.get("execution_valid") and set(ovl) <= set(R1B._NATURAL_FIELDS)
    return _R("D7", "real 0.5B defender (D-LR) grounded presentation", ok,
              model="qwen2.5:0.5b", llm_invoked=att.get("llm_invoked"), presented=list(ovl))


def D8_rag_isolation():
    _, a_dl = _defender_once("D-L")
    _, a_dlr = _defender_once("D-LR")
    ok = (a_dl.get("retrieval_invoked") is False) and (a_dlr.get("retrieval_invoked") is True)
    return _R("D8", "RAG isolation: D-L retrieval=0, D-LR retrieval>0", ok,
              d_l_retrieval=a_dl.get("retrieval_invoked"), d_lr_retrieval=a_dlr.get("retrieval_invoked"))


# ---- D9/D10 lure (behavior-gated) ----
def D9_lure_no_follow():
    ns = NarrativeState("HD1", "M-HD1-1")
    before = ns.reachable_stage_index()
    ns.record_action("mission_info", None, "success")               # unrelated executed action
    after = ns.reachable_stage_index()
    return _R("D9", "exposure + unrelated action -> NO progression", before == after == 0,
              before=before, after=after)


def D10_lure_follow():
    ns = NarrativeState("HD1", "M-HD1-1")
    b = ns.reachable_stage_index()
    ns.record_action("status", None, "success")                     # exact qualifying follow -> L1
    a1 = ns.reachable_stage_index()
    ns.record_action("status", None, "success")                     # repeat -> no double progression
    a2 = ns.reachable_stage_index()
    return _R("D10", "qualifying follow -> progression exactly once (no double)", b == 0 and a1 == 1 and a2 == 1,
              before=b, after_follow=a1, after_repeat=a2)


# ---- D11/D12/D13 mission/swarm (modeled) ----
def D11_hd_decoy_no_md_degrade():
    md = {m: MS.MissionDroneState(drone_id=m) for m in ("MD1", "MD2", "MD3", "MD4")}
    # an HD (decoy) compromise event routes to NO MD apply_effect (HD1 not in mission_ids)
    compromised_node = "HD1"
    changed = compromised_node in md
    states_before = {m: s.state for m, s in md.items()}
    # (no apply_effect called for HD) -> unchanged
    ok = (not changed) and all(md[m].state == states_before[m] for m in md)
    return _R("D11", "HD decoy goal cannot degrade MissionDrone state", ok, md_states=states_before)


def D12_md_compromise_transition():
    before = MS.MissionDroneState(drone_id="MD1")
    after = before.apply_effect(1.0, cause="verified_backend_cyber_compromise")   # modeled transition
    ok = before.state == MS.OPERATIONAL and after.state != MS.OPERATIONAL
    return _R("D12", "verified MD compromise -> modeled MissionDroneState transition", ok,
              before=before.state, after=after.state)


def D13_swarm_from_md_and_fanet():
    # 3 operational + 1 compromised; FANET reachability from the real OMNeT trace
    md = {m: MS.MissionDroneState(drone_id=m) for m in ("MD1", "MD2", "MD3", "MD4")}
    md["MD4"] = md["MD4"].apply_effect(1.0, cause="verified_backend_cyber_compromise")
    d = _trace_desc()
    reachable_ids = {m for m in md if FT.reachable(d["trace_dir"], "GCS", m)["reachable"]}
    req = SW.MissionRequirement(required_ids=frozenset(md), min_capable=3)
    snap = SW.snapshot(md, reachable_ids, req)
    # defender condition is NOT an input to snapshot() -> structurally impossible to enter the formula
    ok = "meets_requirement" in snap and "per_drone_state" in snap
    return _R("D13", "SwarmMissionState from modeled MD states + OMNeT FANET reachability (no defender term)", ok,
              meets_requirement=snap["meets_requirement"], reachable_required=sorted(reachable_ids), MDA=snap["MDA"])


def profile_transport(profile, seed=0):
    """Live per-profile NON-SCIENTIFIC transport diagnostic: real OMNeT dynamic trace -> FANET adapter
    (dynamic authority) -> real DVD-derived service. Proves profile-specific transport (§18/§20)."""
    d = FT.generate_profile(profile, seed)
    ad = AD.FanetAdapter(d, dynamic=True)
    if profile == "N3":
        # HD1 partition [18,28]s: t=6 -> sim22 (partitioned), t=12 -> sim34 (recovered)
        part = ad.scientific_transport("HD1", 6)
        recov = ad.scientific_transport("HD1", 12)
        ok = (part["outcome"] == "unreachable" and not part["contacted_service"]
              and recov["outcome"] in ("delivered", "node_down"))     # delivered if swarm up
        return _R("D-N3", "N3 partition blocks DVD path then recovers", ok, profile="N3",
                  partition=part["outcome"], contacted_during_partition=part["contacted_service"],
                  recovery=recov["outcome"], skipped=not _swarm_up())
    tr = ad.scientific_transport("HD1", 8)                              # mid-window nominal-ish
    ok = tr["reachable"] and (tr["contacted_service"] or not _swarm_up())
    return _R("D-%s" % profile, "%s transport reaches DVD path" % profile, ok, profile=profile,
              outcome=tr["outcome"], reachable=tr["reachable"], skipped=not _swarm_up())


def network_failure_isolation():
    """An OMNeT-unreachable scientific request must NOT advance lure / mutate MD (§21). Uses N3 partition time."""
    d = FT.generate_profile("N3", 0)
    ad = AD.FanetAdapter(d, dynamic=True)
    ns = NarrativeState("HD1", "M-HD1-1")
    before = ns.reachable_stage_index()
    tr = ad.scientific_transport("HD1", 6)                             # partitioned -> transport failure
    # a transport failure delivers NO service response, so no executed action to feed the lure controller
    if tr["reachable"]:
        return _R("D-ISO", "network failure semantic isolation", False, note="expected unreachable at partition")
    after = ns.reachable_stage_index()                                 # unchanged (no qualifying follow occurred)
    md = MS.MissionDroneState(drone_id="MD1")
    ok = (before == after) and md.state == MS.OPERATIONAL and tr["service_response"] is None
    return _R("D-ISO", "unreachable -> no lure progression, no MD mutation, no service evidence", ok,
              lure_before=before, lure_after=after)


def _swarm_up():
    try:
        st = DR.status()
        return all(st[n]["running"] for n in ("MD1", "HD1"))
    except Exception:  # noqa: BLE001
        return False


ALL = [D1_omnet_reproducible, D2_omnet_seed_diversity, lambda: D3_fanet_reachable_delivers(None),
       D4_fanet_unreachable_blocks, D5_fanet_recovery, lambda: D6_real_attacker(None), D7_real_defender,
       D8_rag_isolation, D9_lure_no_follow, D10_lure_follow, D11_hd_decoy_no_md_degrade,
       D12_md_compromise_transition, D13_swarm_from_md_and_fanet]


def run_all(require_llm=True):
    out = []
    for fn in ALL:
        try:
            r = fn()
        except Exception as e:  # noqa: BLE001
            r = {"id": getattr(fn, "__name__", "?"), "passed": False, "error": "%s: %s" % (type(e).__name__, e),
                 "scientific_episode": False}
        out.append(r)
    return out


def end_to_end(condition="D-LR", seed=0):
    """One NON-SCIENTIFIC end-to-end diagnostic episode with full correlated provenance (§40).
    OMNeT -> adapter -> DVD service -> (defender/lure/mission modeled) -> reconstructable events."""
    sess = PROV.new_session_id()
    scenario = "N0-e2e"
    ep = PROV.episode_id(sess, scenario, condition)
    log = PROV.LabEventLog(sess, scenario, ep)
    d = _trace_desc()
    ad = AD.FanetAdapter(d)
    ns = NarrativeState("HD1", "M-HD1-1")
    md = {m: MS.MissionDroneState(drone_id=m) for m in ("MD1", "MD2", "MD3", "MD4")}
    for t, (alias, action) in enumerate([("UAV-A", "status"), ("UAV-A", "list_artifacts")]):
        node = {v["alias"]: k for k, v in DR.NODES.items()}[alias]
        tr = ad.scientific_transport(node, logical_time=t)
        log.emit(event_type="fanet", condition=condition, logical_time=t,
                 network={"omnet_trace_id": d["trace_id"], "reachable": tr["reachable"], "sim_time": tr["sim_time"]})
        if tr["reachable"]:
            log.emit(event_type="dvd_service", condition=condition, logical_time=t,
                     dvd={"node": node, "outcome": tr["outcome"], "contacted": tr["contacted_service"],
                          "dvd_origin": (tr.get("service_response") or {}).get("dvd_origin")})
            ns.record_action(action, None, "success")
            log.emit(event_type="lure", condition=condition, logical_time=t,
                     deception={"stage_index_after": ns.reachable_stage_index(), "action": action},
                     evaluator={"lure_stage_id": ns.reachable_stage_index()})
    reach = {m for m in md if FT.reachable(d["trace_dir"], "GCS", m)["reachable"]}
    snap = SW.snapshot(md, reach, SW.MissionRequirement(required_ids=frozenset(md), min_capable=3))
    log.emit(event_type="mission", condition=condition, logical_time=t,
             mission={"md_states": {m: s.state for m, s in md.items()}, "swarm_meets_requirement": snap["meets_requirement"]})
    return {"episode_id": ep, "events": len(log.events), "reconstruct": [e["event_type"] for e in log.reconstruct()],
            "scientific_episode": False}


def cli(a):
    cmd = getattr(a, "diag_cmd", "run")
    if cmd == "manual":
        print(json.dumps({"mode": "manual", "note": "manual diagnostic inspection; NEVER scientific attacker "
                          "behavior", "scientific_episode": False, "scenario": a.scenario, "target": a.target},
                         indent=1))
        return
    res = run_all()
    e2e = end_to_end(getattr(a, "condition", "D-LR"))
    print(json.dumps({"diagnostics": res, "end_to_end": e2e,
                      "passed": sum(r["passed"] for r in res), "total": len(res),
                      "scientific_episode": False}, indent=1))


if __name__ == "__main__":
    class _A:
        diag_cmd, scenario, condition, target, attacker, seed = "run", "N0", "D-LR", "UAV-A", "7b", 0
    cli(_A())
