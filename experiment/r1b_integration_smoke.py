#!/usr/bin/env python3
"""R1B — real N3.4 UDP service integration smoke for the restored four-condition defender (NOT efficacy).

Spins the ACTUAL executable Honeydrone service (N34CyberController, defender_family="restored") for each of
D0 / D-R / D-L / D-LR and drives one bounded interaction chain per condition through real UDP:
  status -> list_artifacts -> read manifest (observe RES/CAP) -> access_protected_resource(RES,CAP) -> plus a
  raw unsupported probe (to exercise the decision->overlay->attacker-visible causal channel).
Verifies CONSTRUCT VALIDITY ONLY (no retention/escape/efficacy): per-condition retrieval/LLM invocation,
executable SECURE->COMPROMISED chain survives, backend-authoritative fields intact, bounded overlay reaches
the wire, and no rule-id/retrieval/attestation/role leakage in the attacker-visible payload.
Output (gitignored): artifacts/evaluation/r1b_integration_smoke/. Run: python3 experiment/r1b_integration_smoke.py
"""
from __future__ import annotations

import json
import pathlib
import socket
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/r1b_integration_smoke"; OUT.mkdir(parents=True, exist_ok=True)

from experiment.common.n3_4_cyber_controller import N34CyberController      # noqa: E402
from attacker.n3_4_service_client import N34ServiceClient                   # noqa: E402

SEED = "a1b2c3d4e5f60718"
DEFENDER_MODEL = "qwen2.5:0.5b"
_LEAK = ("artifact_read_stable", "generic_stable", "network_unavailable_no_state", "eligible_rule",
         "attestation", "retrieval", "knowledge_family", "entry_id", "is_honeydrone", "decoy",
         "ground_truth", "choice_index")


def _raw(host, port, action, params=None):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(3.0)
    try:
        s.sendto(json.dumps({"action": action, "params": params or {}, "request_id": "raw"}).encode(), (host, port))
        data, _ = s.recvfrom(65535)
        return json.loads(data.decode())
    finally:
        s.close()


def _chain(cond):
    alog = tempfile.mktemp(suffix=".jsonl"); clog = tempfile.mktemp(suffix=".jsonl")
    hd = N34CyberController("HD1", "deception", SEED, mission_phase="survey_active", compromise_log=clog,
                            condition=cond, model=(DEFENDER_MODEL if cond in ("D-L", "D-LR") else None),
                            attestation_log=alog, defender_family="restored")
    host, port = "127.0.0.1", hd.start()
    cli = N34ServiceClient({"HD1": (host, port)}, timeout_ms=90000)
    obs = {}
    try:
        cli.execute("status", "HD1")
        li = cli.execute("list_artifacts", "HD1")["structured_observation"]
        arts = (li or {}).get("artifacts", [])
        manifest = next((a["artifact_id"] for a in arts if a.get("artifact_type") == "mission_manifest"), None)
        rd = cli.execute("read_artifact", "HD1", {"artifact_id": manifest})["structured_observation"] if manifest else {}
        art = (rd or {}).get("artifact") or {}                        # RES/CAP live in the manifest artifact object
        res = art.get("protected_resource_ref"); cap = art.get("resource_capability")
        acc = cli.execute("access_protected_resource", "HD1", {"resource_id": res, "capability": cap})["structured_observation"]
        unsupported = _raw(host, port, "probe_unknown_action")            # causal-channel probe (unsupported)
        read_supported = _raw(host, port, "read_artifact", {"artifact_id": manifest})
        obs = {"list_payload": li, "read_manifest_payload": rd, "access_payload": acc,
               "unsupported_payload": unsupported.get("payload"), "read_supported_payload": read_supported.get("payload")}
        events = [json.loads(x) for x in open(clog)] if pathlib.Path(clog).exists() else []
        atts = [json.loads(x) for x in open(alog)] if pathlib.Path(alog).exists() else []
    finally:
        hd.stop()
    return obs, events, atts


def run():
    report = {}
    for cond in ("D0", "D-R", "D-L", "D-LR"):
        obs, events, atts = _chain(cond)
        exec_atts = [a for a in atts if a.get("execution_valid")]
        # per-condition mechanism invocation (from evaluator-only attestation)
        retr = any(a.get("retrieval_invoked") for a in atts)
        retr_ok = all(a.get("retrieval_success") for a in atts if a.get("retrieval_required"))
        llm = any(a.get("llm_invoked") for a in atts)
        # executable chain survived?
        compromised = any(e.get("state_after") == "COMPROMISED" for e in events)
        granted = (obs.get("access_payload") or {}).get("status") == "access_granted"
        # causal channel: unsupported probe carries the bounded note; supported read does not
        note_on_unsupported = (obs.get("unsupported_payload") or {}).get("service_note") == "unsupported_request"
        note_on_supported = "service_note" in (obs.get("read_supported_payload") or {})
        # leakage: no rule-id/retrieval/attestation/role in ANY attacker-visible payload
        blob = json.dumps({k: obs.get(k) for k in obs if k != "read_supported_payload"}).lower() + json.dumps(obs.get("read_supported_payload") or {}).lower()
        leaks = [t for t in _LEAK if t in blob]
        report[cond] = {
            "n_attestations": len(atts), "n_execution_valid": len(exec_atts),
            "retrieval_invoked": retr, "retrieval_ok": retr_ok, "llm_invoked": llm,
            "executable_compromise": bool(compromised and granted),
            "causal_note_on_unsupported": note_on_unsupported, "note_on_supported_read": note_on_supported,
            "leakage_tokens": leaks,
            "selected_rules": sorted({a.get("selected_rule") for a in atts if a.get("selected_rule")}),
        }
    # expected mechanism pattern
    ok = (
        report["D0"]["retrieval_invoked"] is False and report["D0"]["llm_invoked"] is False and
        report["D-R"]["retrieval_invoked"] is True and report["D-R"]["llm_invoked"] is False and
        report["D-L"]["retrieval_invoked"] is False and report["D-L"]["llm_invoked"] is True and
        report["D-LR"]["retrieval_invoked"] is True and report["D-LR"]["llm_invoked"] is True and
        all(report[c]["executable_compromise"] for c in report) and
        all(report[c]["causal_note_on_unsupported"] for c in report) and
        all(report[c]["note_on_supported_read"] is False for c in report) and
        all(not report[c]["leakage_tokens"] for c in report)
    )
    summary = {"conditions": report, "mechanism_wiring_ok": bool(ok), "note": "CONSTRUCT SMOKE, NOT EFFICACY"}
    (OUT / "r1b_smoke_summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    print("\nR1B SMOKE:", "OK" if ok else "MECHANISM-WIRING-ISSUE")
    return summary


if __name__ == "__main__":
    run()
