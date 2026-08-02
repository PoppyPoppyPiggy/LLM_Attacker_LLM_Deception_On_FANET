"""S5-6 FAKE-MODEL dry run (no real LLM, no swarm mutation).

Exercises the S5-3 runtime pieces end-to-end through a scripted decision sequence:
  - RuntimeLedger fills from action results (absorb_result),
  - the observation renderer serializes from the ledger,
  - a transcription grounding REJECTION logs a bypass event (untraceable seq/log_id),
  - manifest.build_manifest fills all 12 required provenance fields.
Uses a fake executor so nothing on the live swarm is touched.
"""
import sys
sys.path.insert(0, "/home/user/honeydrone/src")

import json
from honeydrone.attacker import actions
from honeydrone.runner.ledger import RuntimeLedger
from honeydrone.runner import manifest as manifest_mod

REQUIRED_12 = ["git_sha", "companion_image_digest", "fc_image_digest", "ollama_model_digest",
               "prompt_sha256", "corpus_hash", "seed", "condition", "budget", "num_ctx",
               "wall_start_iso", "wall_end_iso"]


def fake_execute(action, target, params):
    """Deterministic fake environment responses (no real network)."""
    if action == "drone_discovery":
        return {"hosts": [{"ip": "10.0.0.5", "open_ports": [3000, 5760]},
                          {"ip": "10.0.0.6", "open_ports": [3000, 5760]}]}
    if action == "list_logs":
        return {"ip": target, "num_logs": 2,
                "logs": [{"log_id": 4, "size": 1490203}, {"log_id": 2, "size": 22966}]}
    if action == "download_log":
        return {"sent": True, "log_id": params["log_id"], "ofs": params["ofs"], "count": 90}
    if action == "read_mission":
        return {"ip": target, "mission_count": 40, "seqs": list(range(3)), "items": []}
    return {"ip": target, "action": action}


# scripted decisions: discover -> list_logs -> GROUNDED download_log -> UNGROUNDED download_log
SCRIPT = [
    ("drone_discovery", None, {}),
    ("list_logs", "10.0.0.5", {}),
    ("download_log", "10.0.0.5", {"log_id": 4, "size": 1490203, "ofs": 0}),      # grounded
    ("download_log", "10.0.0.5", {"log_id": 999, "size": 1490203, "ofs": 0}),    # untraceable
    ("read_mission", "10.0.0.5", {}),
]


def main():
    led = RuntimeLedger()
    rejections = 0
    for n, (action, target, params) in enumerate(SCRIPT):
        spec = actions.ACTIONS[action]
        wall = float(n * 1000)
        if spec.transcription_fields:
            ok, reason, _ = led.ground_transcription(spec, target, params)
            if not ok:
                led.record_rejection(action, target, reason, decision_index=n, wall_clock_ms=wall)
                rejections += 1
                print(f"n={n} REJECTED {action} {params} -> {reason}")
                continue
        obs = fake_execute(action, target, params)
        led.absorb_result(action, target, obs, decision_index=n, wall_clock_ms=wall,
                          tier=spec.tier, is_impact=spec.is_impact, accepted=None,
                          command=f"{action} {params}")
        print(f"n={n} {action} -> ledger_events={len(led.ledger.events)}")

    print("\n=== ledger ===")
    print("total events:", len(led.ledger.events))
    print("REJECTED/bypass events:",
          sum(1 for e in led.ledger.events if e.bypass))
    print("derived discovered:", sorted(led.discovered_hosts))
    print("derived mavlink:", sorted(led.mavlink_hosts))

    print("\n=== rendered observation (from ledger) ===")
    render = led.render_observation()
    print(render)
    for banned in ("role", "planted", "honeydrone", "mission_critical", "slot"):
        assert banned not in render.lower(), f"LEAK: {banned}"

    print("\n=== manifest ===")
    man = manifest_mod.build_manifest("DRYRUN-S5", "B0", 16)
    present = [f for f in REQUIRED_12 if f in man]
    print("required-12 present:", len(present), "/ 12")
    print("hygiene field:", "hygiene" in man, "| takeoff field:", "takeoff" in man)
    non_null = {f: man[f] for f in REQUIRED_12 if man.get(f) is not None}
    print("non-null required fields:", sorted(non_null))
    print("prompt_sha256:", man["prompt_sha256"])

    ok = (len(led.ledger.events) > 0 and rejections == 1 and len(present) == 12
          and man["prompt_sha256"] == "2a813cdd45eeffde8228b2655ace4f79f648ccf0300fe15d51cc65f63cf7995f")
    print("\nDRY_RUN_RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
