#!/usr/bin/env python3
"""UNIT-2 CLI: derive the canonical event ledger + validation report for a System-A run dir.

READ-ONLY on the run's original artifacts. Writes only NEW files into the run dir:
  events.jsonl            (canonical ledger)
  episode_validity.json   (deterministic summary regenerated from events.jsonl)
  validation_report.json  (validator errors; empty list = clean)

Usage: python3 scripts/deception/build_event_ledger.py <run_dir>
Exit 0 if the ledger validates (0 errors), 1 otherwise. Never modifies interaction_events.jsonl,
transcript.jsonl, recovery.json, attacker_manifest.json, or any frozen result.
"""
from __future__ import annotations
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from fanet_honeydrone.deception import event_ledger as EL   # noqa: E402

_ORIGINALS = {"interaction_events.jsonl", "transcript.jsonl", "recovery.json",
              "attacker_manifest.json", "episode_summary.json", "mcr_series.json"}


def main(run_dir: str) -> int:
    d = Path(run_dir)
    events = EL.build_ledger(d)
    errors = EL.validate_ledger(events)
    summary = EL.regenerate_summary(events)

    # additive writes only — assert we never target an original ledger file
    for name, payload in [("events.jsonl", events),
                          ("episode_validity.json", summary),
                          ("validation_report.json", {"errors": errors,
                                                       "error_count": len(errors)})]:
        assert name not in _ORIGINALS, name
        p = d / name
        if name.endswith(".jsonl"):
            p.write_text("".join(json.dumps(e) + "\n" for e in payload))
        else:
            p.write_text(json.dumps(payload, indent=2) + "\n")

    print(json.dumps({"run_dir": str(d), "event_count": len(events),
                      "validator_errors": len(errors),
                      "episode_validity": summary["episode_validity"],
                      "verified_mission_effect_count": summary["verified_mission_effect_count"],
                      "recovery_verified": summary["recovery_verified"]}, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: build_event_ledger.py <run_dir>", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
