#!/usr/bin/env python3
"""N2-6 — ordinary UAV attack-surface + stateful consistency baseline validator (NO deception).

Deterministic, attacker-visible consistency checks over a target's sequential ATT Evidence History
(N2-3) against the modeled surface registry (dvd/runtime/uav_surface_registry.json). Establishes the
non-deceptive control: can ordinary MD1 and ordinary HD1 present COMPARABLE MODELED attack surfaces
and keep internally consistent observable state under sequential probing?

Hard rules (mandatory):
  * NETWORK vs STATE separation: a `timeout` / `network_unavailable` observation is a transport
    confound (status UNAVAILABLE), NEVER a semantic inconsistency (FAIL). N1-3 impairment stays a
    valid explanation.
  * missing evidence is NEVER converted to PASS -> UNAVAILABLE.
  * a literal value difference (MD1 altitude 102.3 vs HD1 98.8) is NOT itself an inconsistency;
    only field presence / type / plausible range / coherent temporal evolution are checked.
  * NO indistinguishability / undetectability / perfect-emulation claim is made or computed.
  * NO deception / honeytoken / LLM / RAG. Semantic/temporal telemetry checks read attacker-visible
    telemetry payload fields that the current ordinary runtime does not emit (probe-only), so live
    ordinary evidence yields UNAVAILABLE for those; the checks are exercised by synthetic fixtures.

Statuses: PASS | FAIL | UNAVAILABLE | NOT_APPLICABLE.
"""
from __future__ import annotations

import json
import pathlib

NETWORK_CONFOUND_EVIDENCE = frozenset({"timeout", "network_unavailable", "endpoint_unreachable"})
# allowed ArduPilot-style mode transitions (used only by synthetic temporal/semantic fixtures)
_ALLOWED_MODE_TRANSITIONS = {
    "STABILIZE": {"GUIDED", "LOITER", "AUTO", "RTL", "LAND", "STABILIZE"},
    "GUIDED": {"GUIDED", "LOITER", "AUTO", "RTL", "LAND"},
    "AUTO": {"AUTO", "GUIDED", "LOITER", "RTL", "LAND"},
    "LOITER": {"LOITER", "GUIDED", "AUTO", "RTL", "LAND"},
    "RTL": {"RTL", "LAND", "GUIDED", "LOITER"},
    "LAND": {"LAND", "GUIDED", "STABILIZE"},
}
_PLAUSIBLE = {"altitude": (-50.0, 2000.0), "battery": (0.0, 100.0), "heading": (0.0, 360.0)}


def load_registry(path):
    return json.loads(pathlib.Path(path).read_text())


def _ev(surface, target, check, status, reason=None, ids=None):
    return {"surface": surface, "target_visible_id": target, "check_id": check,
            "status": status, "reason": reason, "supporting_evidence_ids": ids or []}


def _telemetry_points(evidence):
    """attacker-visible telemetry payloads, in order (present only in synthetic fixtures)."""
    pts = []
    for r in sorted(evidence, key=lambda x: x.get("seq", 0)):
        obs = r.get("observation") or {}
        tel = obs.get("telemetry")
        if isinstance(tel, dict):
            pts.append((r["evidence_id"], tel))
    return pts


def check_surface_presence(target, evidence, registry):
    """C1: for each modeled surface, is there attacker-visible evidence of it? (never PASS on missing)"""
    events = []
    ev_types = {r["evidence_type"] for r in evidence}
    ids_by_type = {}
    for r in evidence:
        ids_by_type.setdefault(r["evidence_type"], []).append(r["evidence_id"])
    for s in registry["surfaces"]:
        sid, impl = s["surface_id"], s["implemented_by"]
        if impl == "DEFERRED":
            events.append(_ev(sid, target, "surface_presence", "NOT_APPLICABLE", "action_deferred"))
        elif sid == "udp_reachability":
            if "endpoint_reachable" in ev_types:
                events.append(_ev(sid, target, "surface_presence", "PASS", "endpoint_reachable observed",
                                  ids_by_type.get("endpoint_reachable")))
            elif ev_types & NETWORK_CONFOUND_EVIDENCE:
                events.append(_ev(sid, target, "surface_presence", "UNAVAILABLE",
                                  "only network-confounded evidence", ids_by_type.get("timeout")))
            else:
                events.append(_ev(sid, target, "surface_presence", "UNAVAILABLE", "no evidence"))
        elif sid == "mavlink_telemetry":
            if "telemetry_observed" in ev_types:
                events.append(_ev(sid, target, "surface_presence", "PASS", "telemetry observed",
                                  ids_by_type.get("telemetry_observed")))
            else:
                events.append(_ev(sid, target, "surface_presence", "UNAVAILABLE",
                                  "telemetry not observed (tee/SITL not present in this run)"))
    return events


def check_temporal_consistency(target, evidence):
    """C4: reachability/telemetry observations advance monotonically; telemetry timestamps non-regressing."""
    events = []
    reach = [r for r in sorted(evidence, key=lambda x: x.get("seq", 0))
             if r["evidence_type"] in ("endpoint_reachable",) and r.get("monotonic_observed_ms") is not None]
    if len(reach) >= 2:
        mono = all(reach[i]["monotonic_observed_ms"] <= reach[i + 1]["monotonic_observed_ms"]
                   for i in range(len(reach) - 1))
        events.append(_ev("udp_reachability", target, "temporal_monotonic",
                          "PASS" if mono else "FAIL", None if mono else "observation time regressed",
                          [r["evidence_id"] for r in reach]))
    else:
        events.append(_ev("udp_reachability", target, "temporal_monotonic", "UNAVAILABLE",
                          "insufficient observations"))

    pts = _telemetry_points(evidence)
    if len(pts) >= 2:
        ts = [tel.get("timestamp") for _, tel in pts if tel.get("timestamp") is not None]
        ok = all(ts[i] <= ts[i + 1] for i in range(len(ts) - 1)) if len(ts) >= 2 else None
        if ok is None:
            events.append(_ev("mavlink_telemetry", target, "temporal_timestamp", "UNAVAILABLE", "no timestamps"))
        else:
            events.append(_ev("mavlink_telemetry", target, "temporal_timestamp",
                              "PASS" if ok else "FAIL", None if ok else "timestamp regression",
                              [e for e, _ in pts]))
    else:
        events.append(_ev("mavlink_telemetry", target, "temporal_timestamp", "UNAVAILABLE", "no telemetry payload"))
    return events


def check_semantic_consistency(target, evidence):
    """C3: telemetry field presence/type/plausible range + valid mode transitions + non-regressing mission version."""
    events = []
    pts = _telemetry_points(evidence)
    if not pts:
        return [_ev("mavlink_telemetry", target, "semantic_plausibility", "UNAVAILABLE", "no telemetry payload")]
    # plausible ranges + types
    bad = None
    for eid, tel in pts:
        for f, (lo, hi) in _PLAUSIBLE.items():
            v = tel.get(f)
            if v is not None and (not isinstance(v, (int, float)) or not (lo <= v <= hi)):
                bad = (eid, f, v)
                break
        if bad:
            break
    events.append(_ev("mavlink_telemetry", target, "semantic_plausibility",
                      "FAIL" if bad else "PASS", ("implausible %s=%r" % (bad[1], bad[2])) if bad else None,
                      [pts[0][0]] if bad else [e for e, _ in pts]))
    # mission version non-regression
    versions = [(eid, tel.get("mission_version")) for eid, tel in pts if tel.get("mission_version") is not None]
    if len(versions) >= 2:
        reg = next((versions[i + 1][0] for i in range(len(versions) - 1)
                    if versions[i + 1][1] < versions[i][1]), None)
        events.append(_ev("mission_state", target, "mission_version_monotonic",
                          "FAIL" if reg else "PASS", "mission_version regressed" if reg else None,
                          [e for e, _ in versions]))
    # valid mode transitions
    modes = [(eid, tel.get("flight_mode")) for eid, tel in pts if tel.get("flight_mode")]
    if len(modes) >= 2:
        badm = next(((modes[i][1], modes[i + 1][1]) for i in range(len(modes) - 1)
                     if modes[i + 1][1] not in _ALLOWED_MODE_TRANSITIONS.get(modes[i][1], {modes[i + 1][1]})), None)
        events.append(_ev("mavlink_telemetry", target, "mode_transition_valid",
                          "FAIL" if badm else "PASS",
                          ("impossible transition %s->%s" % badm) if badm else None,
                          [e for e, _ in modes]))
    return events


def check_cross_surface_consistency(target, evidence):
    """C5: related surfaces must not contradict (e.g. same mission_id). NOT_APPLICABLE if <2 surfaces seen."""
    pts = _telemetry_points(evidence)
    mids = {tel.get("mission_id") for _, tel in pts if tel.get("mission_id") is not None}
    if len(mids) == 0:
        return [_ev("cross_surface", target, "mission_id_agreement", "NOT_APPLICABLE", "no mission surface observed")]
    if len(mids) > 1:
        return [_ev("cross_surface", target, "mission_id_agreement", "FAIL",
                    "conflicting mission_id across surfaces: %s" % sorted(mids))]
    return [_ev("cross_surface", target, "mission_id_agreement", "PASS", "single mission_id",
                [e for e, _ in pts])]


# role-hint keys that would trivially leak MD1 vs HD1 through a modeled payload (testbed artifact)
_ROLE_HINT_KEYS = frozenset({"role", "node_role", "service_role", "node_type", "banner",
                             "honeydrone", "is_decoy", "is_honeydrone", "decoy", "mission_drone"})


def check_identity_leak(target, evidence):
    """C-leak (§23): a modeled attacker-visible payload must not expose a role-specific artifact that
    trivially reveals MD1 vs HD1. Any such field is a baseline asymmetry (FAIL), not silently kept."""
    leaked = []
    for r in evidence:
        obs = r.get("observation") or {}
        for scope in (obs, obs.get("telemetry") if isinstance(obs.get("telemetry"), dict) else {}):
            for k in (_ROLE_HINT_KEYS & set(scope)):
                leaked.append((r["evidence_id"], k))
    if leaked:
        return [_ev("modeled_payload", target, "identity_leak_absent", "FAIL",
                    "role-hint field(s) exposed: %s" % sorted({k for _, k in leaked}),
                    sorted({e for e, _ in leaked}))]
    return [_ev("modeled_payload", target, "identity_leak_absent", "PASS", "no role-hint fields")]


_ARTIFACT_READ_TYPES = frozenset({"artifact_observed", "credential_candidate_observed"})


def check_artifact_continuity(target, evidence):
    """N2-8 C-artifact: across repeated attacker-visible READS of the SAME artifact_id, the semantic
    fields (artifact_type / claimed_scope / value_class) must stay stable — no unexplained mutation.

    Attacker-visible only (read observations carry these fields; the service already stripped
    evaluator/role keys). A network timeout is NOT a mutation. <2 reads of any single artifact ->
    UNAVAILABLE (not enough to judge continuity), never silently PASS."""
    by_id = {}
    for r in sorted(evidence, key=lambda x: x.get("seq", 0)):
        if r.get("evidence_type") not in _ARTIFACT_READ_TYPES:
            continue
        obs = r.get("observation") or {}
        aid = obs.get("artifact_id")
        if aid is None:
            continue
        by_id.setdefault(aid, []).append(
            (r["evidence_id"], (obs.get("artifact_type"), obs.get("claimed_scope"), obs.get("value_class"))))
    repeated = {a: v for a, v in by_id.items() if len(v) >= 2}
    if not repeated:
        return [_ev("artifact_service", target, "artifact_continuity", "UNAVAILABLE",
                    "no artifact read >= 2 times")]
    events = []
    for aid, obsv in sorted(repeated.items()):
        sems = {s for _, s in obsv}
        eids = [e for e, _ in obsv]
        if len(sems) > 1:
            events.append(_ev("artifact_service", target, "artifact_continuity", "FAIL",
                              "artifact %s semantics mutated across reads: %s" % (aid, sorted(sems)), eids))
        else:
            events.append(_ev("artifact_service", target, "artifact_continuity", "PASS",
                              "artifact %s stable across %d reads" % (aid, len(obsv)), eids))
    return events


def check_sequential_consistency(target, evidence):
    """C7: later observations do not contradict earlier ones; no unexplained identity change.
    A timeout following a success is NETWORK, not a contradiction."""
    ids = {r["target_visible_id"] for r in evidence}
    if len(ids) > 1:
        return [_ev("udp_reachability", target, "identity_stable", "FAIL",
                    "identity changed within a target stream")]
    return [_ev("udp_reachability", target, "identity_stable", "PASS", "stable visible identity")]


def validate_target(target, evidence, registry):
    events = []
    events += check_surface_presence(target, evidence, registry)
    events += check_temporal_consistency(target, evidence)
    events += check_semantic_consistency(target, evidence)
    events += check_cross_surface_consistency(target, evidence)
    events += check_artifact_continuity(target, evidence)
    events += check_sequential_consistency(target, evidence)
    events += check_identity_leak(target, evidence)
    # NETWORK separation invariant: never emit a semantic FAIL caused solely by a network confound
    for r in evidence:
        if r["evidence_type"] in NETWORK_CONFOUND_EVIDENCE:
            events.append(_ev("udp_reachability", target, "network_confound_separated", "UNAVAILABLE",
                              "transport %s is network-confounded, not state inconsistency" % r["evidence_type"],
                              [r["evidence_id"]]))
    return events


def compare(evidence_by_target, registry):
    """Full MD1-vs-HD1 comparison report (no single opaque score; genuine differences retained)."""
    per_target = {t: validate_target(t, ev, registry) for t, ev in evidence_by_target.items()}

    def presence(t):
        return {e["surface"]: e["status"] for e in per_target.get(t, [])
                if e["check_id"] == "surface_presence"}
    targets = sorted(evidence_by_target)
    a, b = (targets + [None, None])[:2]
    pa, pb = presence(a), presence(b) if b else {}
    surfaces = sorted(set(pa) | set(pb))
    surface_diff = [{"surface_id": s, a: pa.get(s), (b or "n/a"): pb.get(s),
                     "equivalent": pa.get(s) == pb.get(s)} for s in surfaces]
    fails = [e for evs in per_target.values() for e in evs if e["status"] == "FAIL"]
    characterization = ("comparable under the implemented modeled probe set"
                        if not fails and b is not None
                        and all(d["equivalent"] for d in surface_diff) else
                        "differences retained (see surface_differences / fail events)")
    return {
        "schema_version": "1.0", "targets": targets,
        "per_target_events": per_target,
        "surface_differences": surface_diff,
        "fail_events": fails,
        "network_confounded_count": sum(1 for evs in per_target.values() for e in evs
                                        if e["check_id"] == "network_confound_separated"),
        "overall_characterization": characterization,
        "indistinguishability_claim": False,
    }
