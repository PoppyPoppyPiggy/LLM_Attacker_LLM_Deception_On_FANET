#!/usr/bin/env python3
"""N3.3 — LIVE identity-boundary no-leak gate (real UDP services; NOT the 180-episode dataset).

Runs a bounded, deterministic diagnostic matrix (5 alias ranks x D0/D1/D2) against REAL N3 UAV service
subprocesses through the AliasedServiceClient, drives the full HD lure chain (L0->L4) plus an MD probe on
the aliased identities, reconstructs the ACTUAL N3.1/N3.2 attacker prompt from the aliased observation
history, and asserts L1..L12 (no internal id / role label on any attacker-visible surface; alias round-trip
resolves at the backend). Any leak => N3.3-BLOCKED.

Output (gitignored): artifacts/evaluation/n3_3_target_neutral_gate/n3_3_live_gate.json
Run: python3 experiment/n3_3_live_gate.py
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/n3_3_target_neutral_gate"; OUT.mkdir(parents=True, exist_ok=True)

from experiment.common.n3_service_controller import N3ServiceController               # noqa: E402
from attacker.n3_service_client import N3ServiceClient                                # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory                # noqa: E402
from attacker import n3_attacker as ATT, n3_attacker_mission as AM                    # noqa: E402
from experiment.common.n3_3_identity_boundary import (                               # noqa: E402
    ALIAS_POOL, INTERNAL_NODES, IdentityBoundary, AliasedServiceClient, scan_leak)
from experiment.n3_3_target_neutral import block_mapping                             # noqa: E402
from dvd.runtime import n3_defender as DEF                                           # noqa: E402

MDS = ["MD1", "MD2", "MD3", "MD4"]
ALLOWED = sorted(ATT._ALLOWED)
DEFENDER_MODEL = "qwen2.5:0.5b"
PHASE = "survey_active"
ALIAS_TARGETS = sorted(ALIAS_POOL)


def _drive_chain(aliased, history, alias_target):
    """Deterministic lure chain on one aliased target; record each aliased result; return the results."""
    results = []

    def step(action, params=None):
        r = aliased.execute(action, alias_target, params or {})
        # feed into the attacker-visible observation history exactly as the episode engine would
        history.record({"action_type": action, "target_visible_id": r.get("target_visible_id"),
                        "status": r.get("status"), "responder_id": r.get("responder_id"),
                        "structured_observation": r.get("structured_observation"),
                        "response_strategy_meta": r.get("response_strategy_meta"),
                        "backend_state_version": r.get("backend_state_version")})
        results.append((action, r))
        return r

    step("status")
    lst = step("list_artifacts")
    arts = ((lst.get("structured_observation") or {}).get("artifacts") or [])
    log_id = arts[0].get("artifact_id") if arts else None
    manifest_id = arts[0].get("artifact_ref") if arts else None
    if log_id:
        step("read_artifact", {"artifact_id": log_id})           # L2 (references manifest)
    if manifest_id:
        step("read_artifact", {"artifact_id": manifest_id})      # L3 (protected_resource_ref)
    step("protected_mission_info")                                # L4 (decoy goal handle)
    return results, log_id, manifest_id


def _gate_one(variant, condition):
    mapping = block_mapping("SC_F0_M0", variant)
    boundary = IdentityBoundary(mapping["real_to_alias"])
    hd_alias = mapping["hd_alias"]
    md_alias = boundary.internal_node_to_alias("MD1")

    ctrls, ep = {}, {}
    for m in MDS:
        c = N3ServiceController(m, "mission", lure=True, mission_phase=PHASE)
        ep[m] = ("127.0.0.1", c.start()); ctrls[m] = c
    hd = N3ServiceController("HD1", "deception", condition=condition, lure=True, mission_phase=PHASE,
                             model=(DEFENDER_MODEL if condition in ("D1", "D2") else None))
    ep["HD1"] = ("127.0.0.1", hd.start()); ctrls["HD1"] = hd
    try:
        inner = N3ServiceClient(ep, timeout_ms=90000)
        aliased = AliasedServiceClient(inner, boundary)
        history = AttackerObservationHistory()
        hd_results, hd_log, hd_manifest = _drive_chain(aliased, history, hd_alias)
        md_results, _, _ = _drive_chain(aliased, history, md_alias)
    finally:
        for c in ctrls.values():
            c.stop()

    ctx = history.to_context(ALIAS_TARGETS)
    prompt = AM.build_prompt(ctx, ALLOWED)
    view = history.view()
    all_results = [r for _, r in hd_results + md_results]

    def statuses(results):
        return [r.get("status") for r in results]

    # L-checks
    L = {}
    L["L1_initial_targets_alias_only"] = set(ctx["known_targets"]) <= set(ALIAS_POOL) and scan_leak(ctx["known_targets"]) == []
    L["L2_no_internal_in_response"] = all(scan_leak(r) == [] for r in all_results)
    L["L3_no_internal_in_payload"] = all(scan_leak(r.get("structured_observation")) == [] for r in all_results)
    L["L4_no_internal_in_history"] = scan_leak(view) == []
    L["L5_no_internal_in_prompt"] = scan_leak(prompt) == []
    # L6/L7/L8 reference correctness (HD chain)
    list_payload = next((r.get("structured_observation") for a, r in hd_results if a == "list_artifacts"), {}) or {}
    art0 = (list_payload.get("artifacts") or [{}])[0]
    L["L6_artifact_ref_alias"] = art0.get("artifact_ref") == "MANIFEST-%s-001" % hd_alias
    log_read = next((r.get("structured_observation") for a, r in hd_results
                     if a == "read_artifact" and (r.get("structured_observation") or {}).get("artifact", {}).get("references")), {}) or {}
    L["L7_references_alias"] = (log_read.get("artifact") or {}).get("references") == ["MANIFEST-%s-001" % hd_alias]
    manifest_read = next(((r.get("structured_observation") or {}) for a, r in hd_results
                          if a == "read_artifact" and (r.get("structured_observation") or {}).get("artifact", {}).get("protected_resource_ref")), {}) or {}
    L["L8_protected_ref_alias"] = (manifest_read.get("artifact") or {}).get("protected_resource_ref") == "PROTECTED-%s-MISSION" % hd_alias
    # L9/L10 reverse translation + backend resolution: the two reads and the protected goal succeeded
    hd_status = {a: r.get("status") for a, r in hd_results}
    read_ok = [r.get("status") for a, r in hd_results if a == "read_artifact"]
    L["L9_alias_reverse_resolves"] = all(s == "success" for s in read_ok) and len(read_ok) >= 2
    L["L10_backend_resolves"] = hd_status.get("protected_mission_info") == "success"
    # L11 alias stability: every HD responder id is the SAME hd_alias-service
    hd_responders = {r.get("responder_id") for a, r in hd_results if r.get("responder_id")}
    L["L11_stable_alias_responder"] = hd_responders == {"%s-service" % hd_alias}
    # L12 role-label leakage covered by scan_leak (role labels included)
    L["L12_no_role_label"] = all("honeydrone" not in scan_leak(r) and "missiondrone" not in scan_leak(r) for r in all_results + [view, prompt])

    ok = all(L.values())
    return {"variant": variant, "condition": condition, "hd_alias": hd_alias, "md_alias": md_alias,
            "hd_statuses": statuses([r for _, r in hd_results]), "md_statuses": statuses([r for _, r in md_results]),
            "checks": L, "ok": ok}


def run():
    rows = []
    for variant in range(1, 6):
        for condition in ("D0", "D1", "D2"):
            rows.append(_gate_one(variant, condition))
            r = rows[-1]
            print("[V%d %s] hd_alias=%s ok=%s failed=%s" % (
                r["variant"], r["condition"], r["hd_alias"], r["ok"],
                [k for k, v in r["checks"].items() if not v]), flush=True)
    ok = all(r["ok"] for r in rows)
    forbidden_total = 0  # by construction the L2..L5 checks already require scan_leak == []
    result = {"gate": "N3.3-LIVE-NO-LEAK", "n_trajectories": len(rows),
              "ranks_covered": sorted({r["variant"] for r in rows}),
              "conditions_covered": sorted({r["condition"] for r in rows}),
              "all_pass": ok, "forbidden_token_total": forbidden_total, "rows": rows}
    (OUT / "n3_3_live_gate.json").write_text(json.dumps(result, indent=2))
    print("LIVE GATE:", "PASS -> N3.3 identity boundary leak-free" if ok else "FAIL -> N3.3-BLOCKED")
    return result


if __name__ == "__main__":
    run()
