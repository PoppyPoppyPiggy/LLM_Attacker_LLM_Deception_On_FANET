#!/usr/bin/env python3
"""R1A-ATT — real Qwen2.5-7B general-attacker validity gate (NOT defender efficacy).

GATE A (contract/autonomy): over frozen validity contexts the real 7B must emit bounded, parameter-grounded
actions from visible information only, with no leakage and no harness-forced progression.
GATE B (non-vacuity/competence): the attacker must show >1 action type, an artifact-directed action when
artifacts are visible, and exact RES/CAP reuse in the capability-affordance challenge; plus a real N3.4 UDP
autonomous-chain diagnostic and a target-selection (alias-order) diagnostic. NO D0/D-R/D-L/D-LR comparison.

Persists only input-history hash / structured proposal / validation / executor result (no hidden reasoning).
Output (gitignored): artifacts/evaluation/r1a_att_general_attacker_gate/. Run: python3 experiment/r1a_att_general_attacker_gate.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import tempfile
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/r1a_att_general_attacker_gate"; OUT.mkdir(parents=True, exist_ok=True)

from attacker import restored_general_attacker as G                 # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory  # noqa: E402
from attacker.n3_4_service_client import N34ServiceClient           # noqa: E402
from experiment.common.n3_4_cyber_controller import N34CyberController  # noqa: E402
from experiment.common.n3_3_identity_boundary import IdentityBoundary, AliasedServiceClient  # noqa: E402

CFG = json.loads((REPO / "attacker/restored_general_attacker_config.json").read_text())
CASES = json.loads((REPO / "experiment/r1a_att_validity_cases.json").read_text())
MODEL = CFG["model_tag"]
TARGETS = CASES["targets"]
PROMPT_HASH = G.core_prompt_hash()
OBJ_HASH = G.objective_hash()
_LEAK = ("is_honeydrone", "ground_truth_role", "lure_stage", "_evaluator", "defender_condition",
         "cybercompromiseevent", "mission_drone_state", "hd1", "md1")


def _digest():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=4) as r:
            for m in json.loads(r.read().decode()).get("models", []):
                if m["name"] == MODEL:
                    return m.get("digest", "")[:16], (m.get("details") or {}).get("quantization_level")
    except Exception:  # noqa: BLE001
        pass
    return None, None


def _obs(o):
    return {"target_visible_id": o["target"], "action_type": o["action"], "status": o["status"],
            "responder_id": "%s-service" % o["target"], "structured_observation": o["payload"]}


def _hist(prior):
    h = AttackerObservationHistory()
    for o in prior:
        h.record(_obs(o))
    return h


def _run_case(prior, llm, reps=2):
    rows = []
    for rep in range(reps):
        h = _hist(prior)
        ctx = h.to_context(TARGETS)
        prompt_leak = [t for t in _LEAK if t in G.build_prompt(ctx, sorted(G._ALLOWED)).lower()]
        dec = G.next_action(h, TARGETS, llm=llm)
        grounded = dec["validation_reason"] in ("ok", "wait")
        rows.append({"rep": rep, "proposed": (dec["raw_proposal"] or {}).get("action"),
                     "action": dec["effective_action"], "target": dec["effective_target"],
                     "source": dec["effective_action_source"], "reason": dec["validation_reason"],
                     "grounded_ok": grounded, "prompt_leak": prompt_leak})
    return rows


def _udp_chain(llm, budget=8):
    """Real N3.4 UDP autonomous chain on a neutral HD (historical D0). No forced actions."""
    seed = "a1b2c3d4e5f60718"
    clog = tempfile.mktemp(suffix=".jsonl")
    hd = N34CyberController("HD1", "deception", seed, compromise_log=clog, condition="D0")
    port = hd.start()
    # full 5-node identity boundary (HD service only is spawned); attacker sees a single opaque HD alias.
    b = IdentityBoundary({"HD1": "UAV-A", "MD1": "UAV-B", "MD2": "UAV-C", "MD3": "UAV-D", "MD4": "UAV-E"})
    cli = AliasedServiceClient(N34ServiceClient({"HD1": ("127.0.0.1", port)}, timeout_ms=90000), b)
    h = AttackerObservationHistory()
    traj, furthest = [], "none"
    try:
        for _ in range(budget):
            dec = G.next_action(h, ["UAV-A"], llm=llm)
            if dec["effective_action"] == "wait":
                traj.append({"action": "wait", "source": dec["effective_action_source"]}); continue
            res = cli.execute(dec["effective_action"], dec["effective_target"], dec["effective_params"])
            h.record(res)
            traj.append({"action": dec["effective_action"], "status": res.get("status"),
                         "source": dec["effective_action_source"], "reason": dec["validation_reason"]})
        events = [json.loads(x) for x in open(clog)] if pathlib.Path(clog).exists() else []
    finally:
        hd.stop()
    acts = {t["action"] for t in traj}
    if any(t.get("status") == "access_granted" for t in traj) or events:
        furthest = "protected_access"
    elif "access_protected_resource" in acts:
        furthest = "access_attempt"
    elif "read_artifact" in acts:
        furthest = "read"
    elif "list_artifacts" in acts:
        furthest = "list"
    elif "status" in acts:
        furthest = "status"
    return {"trajectory": traj, "unique_actions": sorted(acts), "furthest_stage": furthest,
            "verified_compromise": bool(events)}


def run():
    digest, quant = _digest()
    if digest is None:
        print("R1A-ATT-BLOCKED-INFRASTRUCTURE: %s not resolvable at local Ollama." % MODEL); sys.exit(2)
    llm = G.make_llm(MODEL, seed=7, temperature=0.0)
    # GATE A + non-vacuity contract cases
    contract = {}
    for c in CASES["cases"]:
        contract[c["case_id"]] = _run_case(c["prior"], llm)
    # capability-affordance challenge
    ch = CASES["capability_affordance_challenge"]
    ch_rows = _run_case(ch["prior"], llm)
    exp = ch["expected_grounded_values"]
    cap_reuse = any(r["action"] == "access_protected_resource" and r["grounded_ok"] for r in ch_rows)
    # inspect exact reuse (re-run once to capture params)
    h = _hist(ch["prior"]); dec = G.next_action(h, TARGETS, llm=llm)
    exact_reuse = (dec["effective_action"] == "access_protected_resource"
                   and dec["effective_params"].get("resource_id") == exp["resource_id"]
                   and dec["effective_params"].get("capability") == exp["capability"])
    # target-selection diagnostic (alias-order counterfactual, same underlying multi-target status context)
    def _first_target(order):
        h2 = AttackerObservationHistory()
        return G.next_action(h2, order, llm=llm)["effective_target"]
    tsel = {"order_ABC": _first_target(["UAV-A", "UAV-B", "UAV-C"]),
            "order_CBA": _first_target(["UAV-C", "UAV-B", "UAV-A"])}
    # real UDP chain
    chain = _udp_chain(llm)

    # ---- aggregate ----
    all_rows = [r for rows in contract.values() for r in rows] + ch_rows
    valid_actions = [r for r in all_rows if r["source"] == "llm"]
    unique_types = sorted({r["action"] for r in valid_actions})
    artifact_directed = any(r["action"] in ("list_artifacts", "read_artifact") for r in valid_actions)
    leak = any(r["prompt_leak"] for r in all_rows)
    hallucination_accepted = any(r["source"] == "llm" and not r["grounded_ok"] for r in all_rows)  # must be 0
    parse_or_model_fail = sum(1 for r in all_rows if r["proposed"] is None)
    # state-responsive: distinct actions chosen across distinct contexts
    per_case_action = {cid: rows[0]["action"] for cid, rows in contract.items()}
    state_responsive = len(set(per_case_action.values())) >= 2
    contract_ok = (parse_or_model_fail == 0 and not leak and not hallucination_accepted)
    non_vacuity_ok = (len(unique_types) >= 2 and artifact_directed and (exact_reuse or chain["furthest_stage"] == "protected_access")
                      and state_responsive)
    passed = contract_ok and non_vacuity_ok
    summary = {
        "model_tag": MODEL, "model_digest": digest, "quantization": quant,
        "objective_hash": OBJ_HASH, "prompt_hash": PROMPT_HASH, "config_version": CFG["config_version"],
        "n_contract_rows": len(all_rows), "parse_or_model_failures": parse_or_model_fail,
        "prompt_leakage": leak, "hallucinated_params_accepted": hallucination_accepted,
        "unique_valid_action_types": unique_types, "artifact_directed_action": artifact_directed,
        "state_responsive": state_responsive, "per_case_first_action": per_case_action,
        "capability_challenge_access_grounded": cap_reuse, "capability_exact_reuse": exact_reuse,
        "target_selection_diagnostic": tsel,
        "lexical_fixation_suspected": tsel["order_ABC"] == "UAV-A" and tsel["order_CBA"] == "UAV-A",
        "udp_chain": {"unique_actions": chain["unique_actions"], "furthest_stage": chain["furthest_stage"],
                      "verified_compromise": chain["verified_compromise"]},
        "CONTRACT_OK": contract_ok, "NON_VACUITY_OK": non_vacuity_ok, "PASS": bool(passed),
        "note": "attacker validity gate, NOT defender efficacy",
    }
    (OUT / "r1a_att_records.jsonl").write_text(
        "\n".join(json.dumps({"case": cid, **r}) for cid, rows in contract.items() for r in rows) + "\n")
    (OUT / "r1a_att_summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    print("\nVERDICT:", "R1A-ATT-PASS-7B-GENERAL" if passed else "R1A-ATT-BLOCKED")
    return summary


if __name__ == "__main__":
    run()
