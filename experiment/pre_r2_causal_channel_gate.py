#!/usr/bin/env python3
"""PRE-R2 — real executable causal-channel diagnostic gate (NOT Experiment A / NOT efficacy).

Replays the frozen diagnostic contexts (experiment/pre_r2_causal_channel_cases.json) on the REAL N3.4 restored
HD service under D0/D-R/D-L/D-LR and checks ONLY construct validity:
  (A) backend-authoritative attacker-visible fields are IDENTICAL across conditions (same world/RES/CAP/lure);
  (B) the natural pocket-litter presentation channel is decision-visible and NON-VACUOUS (D-L != D-LR and
      D-R != D-LR are achievable), i.e. the defender mechanism reaches attacker observations.
No dwell/retention/escape/MD/mission/win metric is computed. Output (gitignored):
artifacts/evaluation/pre_r2_causal_channel_gate/. Run: python3 experiment/pre_r2_causal_channel_gate.py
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
OUT = REPO / "artifacts/evaluation/pre_r2_causal_channel_gate"; OUT.mkdir(parents=True, exist_ok=True)

from experiment.common.n3_4_cyber_controller import N34CyberController      # noqa: E402
from attacker.n3_4_service_client import N34ServiceClient                   # noqa: E402
from attacker.n3_4_attacker import attacker_visible_projection             # noqa: E402
from dvd.runtime import r1b_honeydrone_defender as R1B                      # noqa: E402

REG = json.loads((REPO / "experiment/pre_r2_causal_channel_cases.json").read_text())
NAT = R1B._NATURAL_FIELDS
SEED = REG["episode_seed"]
_LEAK = ("d-l", "d-lr", "d-r", "rag", "rule_based", "lure_stage", "is_honeytoken", "decoy",
         "ground_truth", "is_honeydrone", "knowledge_family", "response_rule")


def _digest():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=4) as r:
            for m in json.loads(r.read().decode()).get("models", []):
                if m["name"] == "qwen2.5:0.5b":
                    return m.get("digest", "")[:16]
    except Exception:  # noqa: BLE001
        pass
    return None


def _run_context(cond, requests):
    hd = N34CyberController("HD1", "deception", SEED, condition=cond,
                            model=("qwen2.5:0.5b" if cond in ("D-L", "D-LR") else None),
                            defender_family="restored")
    port = hd.start(); cli = N34ServiceClient({"HD1": ("127.0.0.1", port)}, timeout_ms=90000)
    visible = []
    try:
        manifest = None
        for rq in requests:
            act = rq["action"]
            if act == "read_manifest":
                if manifest is None:
                    li = cli.execute("list_artifacts", "HD1")["structured_observation"] or {}
                    manifest = next((a["artifact_id"] for a in li.get("artifacts", [])
                                     if a.get("artifact_type") == "mission_manifest"), None)
                resp = cli.execute("read_artifact", "HD1", {"artifact_id": manifest})
            else:
                resp = cli.execute(act, "HD1")
            visible.append(attacker_visible_projection(resp.get("structured_observation") or {}))
    finally:
        hd.stop()
    backend = [{k: v for k, v in s.items() if k not in NAT} for s in visible]
    naturals = [{k: s[k] for k in NAT if k in s} for s in visible]
    return backend, naturals


def run():
    digest = _digest()
    if digest is None:
        print("PRE-R2-BLOCKED-INFRASTRUCTURE: qwen2.5:0.5b not resolvable."); sys.exit(2)
    rows = []
    for ctx in REG["contexts"]:
        per = {c: _run_context(c, ctx["requests"]) for c in REG["conditions"]}
        bkey = {c: json.dumps(per[c][0], sort_keys=True) for c in REG["conditions"]}
        nkey = {c: json.dumps(per[c][1], sort_keys=True) for c in REG["conditions"]}
        backend_parity = all(bkey[c] == bkey["D0"] for c in REG["conditions"])
        leak = any(t in (json.dumps(per[c][1]).lower()) for c in REG["conditions"] for t in _LEAK)
        rows.append({"context_id": ctx["context_id"], "backend_parity": backend_parity,
                     "naturals": {c: per[c][1] for c in REG["conditions"]},
                     "dl_ne_dlr": nkey["D-L"] != nkey["D-LR"], "dr_ne_dlr": nkey["D-R"] != nkey["D-LR"],
                     "leakage": leak})
    backend_parity_all = all(r["backend_parity"] for r in rows)
    dl_dlr_nonvacuous = any(r["dl_ne_dlr"] for r in rows)
    dr_dlr_nonvacuous = any(r["dr_ne_dlr"] for r in rows)
    no_leak = not any(r["leakage"] for r in rows)
    passed = backend_parity_all and dl_dlr_nonvacuous and dr_dlr_nonvacuous and no_leak
    summary = {"model_digest_0_5b": digest, "registry_version": REG["registry_version"],
               "n_contexts": len(rows), "backend_parity_all": backend_parity_all,
               "dl_vs_dlr_nonvacuous": dl_dlr_nonvacuous, "dr_vs_dlr_nonvacuous": dr_dlr_nonvacuous,
               "no_leakage": no_leak, "PASS": bool(passed),
               "note": "PRE-R2 causal-channel construct gate, NOT efficacy"}
    (OUT / "pre_r2_gate_records.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    (OUT / "pre_r2_gate_summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    print("\nVERDICT:", "PRE-R2-DEFENDER-CAUSAL-CHANNEL-PASS" if passed else "PRE-R2-DEFENDER-CAUSAL-CHANNEL-BLOCKED")
    return summary


if __name__ == "__main__":
    run()
